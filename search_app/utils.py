import os
import re
import time
import smtplib
import requests
import threading
import uuid
from datetime import datetime
from dotenv import load_dotenv
from langchain.agents import AgentType, initialize_agent
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_openai import ChatOpenAI
from langchain.schema import SystemMessage
from langchain.tools import Tool
from email.mime.text import MIMEText
from email.header import Header
from concurrent.futures import ThreadPoolExecutor

# 加载环境变量
load_dotenv()

# 从环境变量获取邮件配置
MAIL_HOST = os.getenv("MAIL_HOST", "smtp.163.com")
MAIL_USER = os.getenv("MAIL_USER")
MAIL_PASS = os.getenv("MAIL_PASS")
MAIL_SENDER = os.getenv("MAIL_SENDER")
SENDER_NAME = os.getenv("SENDER_NAME", "张三")
SENDER_COMPANY = os.getenv("SENDER_COMPANY", "ABC公司")
SENDER_PHONE = os.getenv("SENDER_PHONE", "13800138000")

# 全局变量存储已初始化的Agent
agent = None

# 线程池执行器
executor = ThreadPoolExecutor(max_workers=5)

# 任务存储（内存）
task_store = {}
task_lock = threading.Lock()


# 清理旧任务的函数
def cleanup_old_tasks():
    """定期清理超过1小时的旧任务"""
    while True:
        time.sleep(3600)  # 每小时清理一次
        with task_lock:
            current_time = time.time()
            # 移除超过1小时的任务
            for task_id in list(task_store.keys()):
                if current_time - task_store[task_id].get("created_at", 0) > 3600:
                    del task_store[task_id]


# 启动清理线程
cleanup_thread = threading.Thread(target=cleanup_old_tasks, daemon=True)
cleanup_thread.start()


def setup_agent():
    """
    设置LangChain Agent，包含联网搜索工具
    """
    global agent
    if agent is not None:
        return agent

    # 检查API密钥
    if not os.getenv("DEEPSEEK_API_KEY"):
        raise ValueError("DEEPSEEK_API_KEY未设置")

    # 初始化DeepSeek聊天模型
    llm = ChatOpenAI(
        model_name="deepseek-chat",
        openai_api_key=os.getenv("DEEPSEEK_API_KEY"),
        openai_api_base="https://api.deepseek.com/v1",
        temperature=0.1,
        max_tokens=3000,
        streaming=False,
    )

    # 初始化搜索工具
    search_tool = DuckDuckGoSearchRun(name="WebSearch")

    # 定义工具列表
    tools = [
        Tool(
            name=search_tool.name,
            func=search_tool.run,
            description="useful for when you need to answer questions about current events or recent information."
        )
    ]

    # 强化系统消息，严格限制虚假信息
    system_message = SystemMessage(
        content="""你是一个专业的企业信息查询助手。请使用网络搜索工具查找用户提供的产品或服务相关的生产企业信息。

        重要规则：
        1. 必须基于真实搜索到的信息返回结果，绝对不能编造或虚构任何企业信息
        2. 如果搜索后没有找到相关企业，请直接返回"没有找到相关企业"，不要尝试猜测或编造
        3. 如果找到企业，请按照以下格式为每个企业提供信息：

        【企业1】
        企业名称: 
        企业地址: 
        企业负责人: 
        企业电话: 
        企业邮箱：
        主营业务: 

        【企业2】
        企业名称: 
        企业地址: 
        企业负责人: 
        企业电话: 
        企业邮箱：
        主营业务: 

        4. 如果某些信息无法确认，请明确标注"未提供"，不要猜测
        5. 优先选择有官方网站、权威商业目录或可靠新闻报道的企业
        6. 提供5-8家企业信息，确保质量而非数量
        7. 如果信息之间存在矛盾，请选择最可靠的来源
        8. 绝对不要输出任何虚假或编造的信息
        """
    )

    # 初始化Agent
    agent = initialize_agent(
        tools=tools,
        llm=llm,
        agent=AgentType.OPENAI_FUNCTIONS,
        verbose=False,  # 关闭详细日志，避免API响应过大
        agent_kwargs={
            "system_message": system_message,
        },
        handle_parsing_errors=True,
        max_iterations=5,
        early_stopping_method="generate",
    )

    return agent


def validate_email(email):
    """
    邮箱格式验证
    """
    if email in ["未提供", "未找到", "无法确认", "", None]:
        return False

    # 基本邮箱格式验证
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if not re.match(pattern, email):
        return False

    # 过滤常见无效邮箱和临时邮箱服务
    invalid_patterns = [
        "example", "sample", "test", "noreply", "no-reply",
        "admin", "webmaster", "postmaster", "hostmaster",
        "temp", "temporary", "fake", "disposable", "throwaway"
    ]

    email_lower = email.lower()
    if any(pattern in email_lower for pattern in invalid_patterns):
        return False

    return True


def validate_business_info(business_info):
    """
    验证企业信息的真实性
    """
    # 检查必要字段
    required_fields = ["企业名称", "企业地址"]
    for field in required_fields:
        if business_info.get(field) in ["未提供", "未找到", "无法确认", "", None]:
            return False

    # 检查企业名称是否合理
    name = business_info.get("企业名称", "")
    if len(name) < 4 or "示例" in name or "测试" in name:
        return False

    # 检查电话号码格式
    phone = business_info.get("企业电话", "")
    if phone not in ["未提供", "未找到", "无法确认", ""]:
        # 简单的电话号码格式验证
        if not re.match(r'^[\d\s\-\(\)\+]+$', phone):
            return False

    # 检查邮箱格式
    email = business_info.get("企业邮箱", "")
    if email not in ["未提供", "未找到", "无法确认", ""]:
        if not validate_email(email):
            return False

    return True


def extract_emails_from_text(text):
    """
    从文本中提取所有可能的邮箱地址
    """
    # 多种邮箱格式识别
    email_patterns = [
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',  # 标准邮箱格式
        r'邮箱[：:]\s*([^\s@]+@[^\s@]+\.[^\s@]+)',  # 中文标注的邮箱
        r'[Ee]-?[Mm]ail[：:]\s*([^\s@]+@[^\s@]+\.[^\s@]+)',  # 英文标注的邮箱
        r'[Cc]ontact[：:]\s*([^\s@]+@[^\s@]+\.[^\s@]+)',  # 联系邮箱
        r'电子邮箱[：:]\s*([^\s@]+@[^\s@]+\.[^\s@]+)',  # 电子邮箱
        r'业务联系[：:]\s*([^\s@]+@[^\s@]+\.[^\s@]+)',  # 业务联系邮箱
    ]

    all_emails = []
    for pattern in email_patterns:
        matches = re.findall(pattern, text)
        for match in matches:
            # 如果是分组匹配，取第一个分组
            if isinstance(match, tuple):
                match = match[0]
            if validate_email(match):
                all_emails.append(match)

    # 去重
    return list(set(all_emails))


def search_company_website(company_name):
    """
    专门搜索企业官网并提取联系方式
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 搜索企业官网
        query = f"{company_name} 官方网站 官网"
        result = agent.run(query)

        # 尝试从结果中提取网址
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, result)

        if urls:
            # 假设第一个URL是企业官网
            website = urls[0]

            # 现在搜索该网站的联系方式页面
            contact_query = f"site:{website} 联系方式 联系我們 邮箱 联系邮箱"
            contact_result = agent.run(contact_query)

            # 从结果中提取邮箱
            emails = extract_emails_from_text(contact_result)

            if emails:
                return emails[0]  # 返回第一个找到的有效邮箱

    except Exception as e:
        print(f"搜索企业官网失败: {e}")

    return None


def extract_business_info(text):
    """
    从文本中提取多个企业信息，并进行严格验证
    """
    # 检查是否没有找到相关企业
    if "没有找到相关企业" in text or "未找到相关企业" in text:
        return []

    # 使用正则表达式提取所有企业信息
    pattern = r"【企业\d+】\s*(.*?)(?=【企业\d+】|$)"
    business_blocks = re.findall(pattern, text, re.DOTALL)

    valid_businesses = []

    for block in business_blocks:
        # 初始化信息字典
        info = {
            "企业名称": "未提供",
            "企业地址": "未提供",
            "企业负责人": "未提供",
            "企业电话": "未提供",
            "企业邮箱": "未提供",
            "主营业务": "未提供"
        }

        # 使用正则表达式提取信息
        patterns = {
            "企业名称": r"企业名称:\s*([^\n]+)",
            "企业地址": r"企业地址:\s*([^\n]+)",
            "企业负责人": r"企业负责人:\s*([^\n]+)",
            "企业电话": r"企业电话:\s*([^\n]+)",
            "企业邮箱": r"企业邮箱:\s*([^\n]+)",
            "主营业务": r"主营业务:\s*([^\n]+)"
        }

        for key, pattern in patterns.items():
            match = re.search(pattern, block)
            if match:
                value = match.group(1).strip()

                # 过滤掉明显的占位符
                if value not in ["示例企业", "测试企业", "请填写", "待补充"]:
                    info[key] = value

        # 特别处理邮箱字段 - 增强提取
        if info["企业邮箱"] in ["未提供", "未找到", "无法确认"]:
            # 尝试从整个文本块中提取邮箱
            emails = extract_emails_from_text(block)
            if emails:
                info["企业邮箱"] = emails[0]

        # 验证企业信息的真实性
        if validate_business_info(info):
            # 如果邮箱仍然无效，尝试搜索企业官网获取邮箱
            if not validate_email(info["企业邮箱"]):
                email_from_website = search_company_website(info["企业名称"])
                if email_from_website:
                    info["企业邮箱"] = email_from_website

            valid_businesses.append(info)

    return valid_businesses


def search_business_info(product_name):
    """
    使用LangChain Agent搜索企业信息
    """
    global agent

    # 确保Agent已初始化
    if agent is None:
        agent = setup_agent()

    # 构造查询
    query = f"寻找生产或提供 {product_name} 的真实企业信息，包括联系方式、邮箱地址，要求信息准确可靠，不要编造"

    try:
        # 执行搜索
        result = agent.run(query)

        # 提取企业信息
        businesses = extract_business_info(result)

        # 如果没有找到有效企业，尝试更广泛的搜索
        if not businesses:
            time.sleep(2)  # 添加延迟避免API限制

            # 使用更广泛的关键词再次搜索
            broader_query = f"{product_name} 生产厂家 供应商 企业名录 联系方式 邮箱"
            result = agent.run(broader_query)
            businesses = extract_business_info(result)

        # 构建结果
        result_data = {
            "status": "found" if businesses else "not_found",
            "count": len(businesses),
            "companies": businesses,
            "search_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "keyword": product_name
        }

        return result_data

    except Exception as e:
        print(f"搜索过程中出错: {e}")
        return {
            "status": "error",
            "message": f"搜索失败: {str(e)}",
            "search_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "keyword": product_name
        }


def search_business_info_async(product_name, batch_size=6, task_id=None):
    """
    异步搜索企业信息，支持分批返回
    """
    if task_id is None:
        task_id = str(uuid.uuid4())

    # 初始化任务状态
    with task_lock:
        task_store[task_id] = {
            "type": "search",
            "status": "processing",
            "product_name": product_name,
            "batches": {},
            "total_batches": 0,
            "total_companies": 0,
            "created_at": time.time()
        }

    # 在后台线程中执行搜索
    def search_task():
        try:
            global agent
            if agent is None:
                agent = setup_agent()

            # 构造查询
            query = f"寻找生产或提供 {product_name} 的真实企业信息，包括联系方式、邮箱地址，要求信息准确可靠，不要编造"

            # 执行搜索
            result = agent.run(query)

            # 提取企业信息
            businesses = extract_business_info(result)

            # 如果没有找到有效企业，尝试更广泛的搜索
            if not businesses:
                time.sleep(2)
                broader_query = f"{product_name} 生产厂家 供应商 企业名录 联系方式 邮箱"
                result = agent.run(broader_query)
                businesses = extract_business_info(result)

            # 存储所有找到的企业
            if businesses:
                # 分批存储企业信息
                batches = {}
                for i in range(0, len(businesses), batch_size):
                    batch = businesses[i:i + batch_size]
                    batches[i // batch_size] = batch

                # 更新任务状态和总数
                with task_lock:
                    task_store[task_id]["batches"] = batches
                    task_store[task_id]["total_batches"] = (len(businesses) + batch_size - 1) // batch_size
                    task_store[task_id]["total_companies"] = len(businesses)
                    task_store[task_id]["status"] = "completed"
            else:
                with task_lock:
                    task_store[task_id]["status"] = "no_results"

        except Exception as e:
            print(f"异步搜索过程中出错: {e}")
            with task_lock:
                task_store[task_id]["status"] = f"error: {str(e)}"

    # 提交任务到线程池
    executor.submit(search_task)

    return task_id


def get_business_batch(task_id, batch_index):
    """
    获取指定批次的企业信息
    """
    # 检查任务状态
    with task_lock:
        task = task_store.get(task_id)

    if not task:
        return {"status": "error", "message": "任务不存在或已过期"}

    status = task["status"]

    if status == "processing":
        return {"status": "processing", "message": "任务正在处理中"}
    elif status.startswith("error"):
        return {"status": "error", "message": status.split(":", 1)[1]}
    elif status == "no_results":
        return {"status": "no_results", "message": "没有找到相关企业"}

    # 获取指定批次的数据
    batch_data = task["batches"].get(batch_index)
    if not batch_data:
        return {"status": "error", "message": "批次不存在"}

    return {
        "status": "success",
        "batch": batch_index,
        "total_batches": task["total_batches"],
        "total_companies": task["total_companies"],
        "companies": batch_data,
        "product_name": task["product_name"],
        "task_id": task_id
    }


def get_business_info_from_api(product_name):
    """
    从API接口获取企业信息
    """
    try:
        # 直接调用搜索函数，避免网络请求
        result = search_business_info(product_name)

        if result["status"] == "found" and result["count"] > 0:
            return result["companies"]
        else:
            print(f"未找到关于'{product_name}'的企业信息")
            return []

    except Exception as e:
        print(f"获取企业信息失败: {e}")
        return []


def sanitize_input(input_string):
    """
    清理输入，防止邮件头注入攻击
    """
    if not input_string:
        return ""
    # 移除可能用于注入的换行符和回车符
    return input_string.replace('\n', '').replace('\r', '')


def create_inquiry_email(product_name, company_info):
    """
    创建询价邮件内容
    """
    # 清理输入
    safe_product_name = sanitize_input(product_name)
    company_name = sanitize_input(company_info.get('企业名称', ''))

    # 获取收件人邮箱
    recipient_email = company_info.get("企业邮箱", "")
    if not recipient_email or recipient_email in ["未提供", "未找到", "无法确认"]:
        return None, None

    # 创建邮件主题
    subject = f"关于{safe_product_name}的询价"

    # 创建邮件内容
    email_content = f"""尊敬的{company_name}负责人：

您好！

我们在贵公司网站上了解到贵公司提供{safe_product_name}相关产品或服务。
我们对贵公司的产品很感兴趣，希望能了解更多详细信息。

请您提供以下信息：
1. {safe_product_name}的详细规格和参数
2. 价格报价单
3. 最小起订量和交货时间
4. 样品政策（如适用）

期待您的回复！

此致
敬礼

{SENDER_NAME}
{SENDER_COMPANY}
联系电话：{SENDER_PHONE}
邮箱：{MAIL_SENDER}
"""

    return recipient_email, email_content


def send_inquiry_emails(product_name):
    """
    获取企业信息并发送询价邮件
    """
    # 从API获取企业信息
    companies = get_business_info_from_api(product_name)

    if not companies:
        return {
            "status": "error",
            "message": "没有找到相关企业，无法发送询价邮件",
            "sent_count": 0,
            "failed_count": 0
        }

    sent_count = 0
    failed_count = 0
    sent_details = []
    failed_details = []

    # 为每个收件人创建单独的连接
    for company in companies:
        # 创建询价邮件
        recipient_email, email_content = create_inquiry_email(product_name, company)

        if not recipient_email or not email_content:
            print(f"跳过 {company.get('企业名称', '未知企业')}，无有效邮箱")
            failed_details.append({
                "company": company.get('企业名称', '未知企业'),
                "reason": "无有效邮箱地址"
            })
            failed_count += 1
            continue

        # 创建邮件对象
        message = MIMEText(email_content, 'plain', 'utf-8')
        message['From'] = f"{SENDER_NAME} <{MAIL_SENDER}>"
        message['To'] = recipient_email
        message['Subject'] = Header(f'关于{product_name}的询价', 'utf-8')

        # 发送邮件 - 为每封邮件创建新的连接
        try:
            # 使用加密连接 - 每次发送都创建新连接
            smtpObj = smtplib.SMTP_SSL(MAIL_HOST, 465)  # 使用SSL加密
            smtpObj.login(MAIL_USER, MAIL_PASS)
            smtpObj.sendmail(MAIL_SENDER, [recipient_email], message.as_string())
            smtpObj.quit()

            print(f"已向 {company.get('企业名称', '未知企业')} 发送询价邮件")
            sent_count += 1
            sent_details.append({
                "company": company.get('企业名称', '未知企业'),
                "email": recipient_email
            })

            # 添加延迟，避免发送过快被标记为垃圾邮件
            time.sleep(2)

        except smtplib.SMTPException as e:
            print(f"向 {company.get('企业名称', '未知企业')} 发送邮件失败: {e}")
            failed_count += 1
            failed_details.append({
                "company": company.get('企业名称', '未知企业'),
                "email": recipient_email,
                "reason": str(e)
            })

    # 返回发送结果
    return {
        "status": "success",
        "message": f"发送完成: 成功 {sent_count} 封，失败 {failed_count} 封",
        "sent_count": sent_count,
        "failed_count": failed_count,
        "sent_details": sent_details,
        "failed_details": failed_details
    }


def test_smtp_connection():
    """
    测试SMTP服务器连接
    """
    try:
        print("测试SMTP服务器连接...")
        print(f"主机: {MAIL_HOST}")
        print(f"用户: {MAIL_USER}")

        # 测试连接
        smtpObj = smtplib.SMTP_SSL(MAIL_HOST, 465)
        print("连接成功")

        # 测试登录
        smtpObj.login(MAIL_USER, MAIL_PASS)
        print("登录成功")

        smtpObj.quit()
        print("连接测试完成")
        return True

    except Exception as e:
        print(f"SMTP连接测试失败: {e}")
        return False


def send_inquiry_emails_async(product_name, task_id=None):
    """
    异步发送询价邮件，支持分批发送
    """
    if task_id is None:
        task_id = str(uuid.uuid4())

    # 初始化任务状态
    with task_lock:
        task_store[task_id] = {
            "type": "mail",
            "status": "processing",
            "product_name": product_name,
            "sent_count": 0,
            "failed_count": 0,
            "sent_details": [],
            "failed_details": [],
            "created_at": time.time()
        }

    # 在背景线程中执行邮件发送
    def send_task():
        try:
            # 从API获取企业信息
            companies = get_business_info_from_api(product_name)

            if not companies:
                with task_lock:
                    task_store[task_id]["status"] = "no_companies"
                return

            sent_count = 0
            failed_count = 0
            sent_details = []
            failed_details = []

            for i, company in enumerate(companies):
                # 创建询价邮件
                recipient_email, email_content = create_inquiry_email(product_name, company)

                if not recipient_email or not email_content:
                    failed_details.append({
                        "company": company.get('企业名称', '未知企业'),
                        "reason": "无有效邮箱地址"
                    })
                    failed_count += 1
                    continue

                # 创建邮件对象
                message = MIMEText(email_content, 'plain', 'utf-8')
                message['From'] = f"{SENDER_NAME} <{MAIL_SENDER}>"
                message['To'] = recipient_email
                message['Subject'] = Header(f'关于{product_name}的询价', 'utf-8')

                # 发送邮件
                try:
                    smtpObj = smtplib.SMTP_SSL(MAIL_HOST, 465)
                    smtpObj.login(MAIL_USER, MAIL_PASS)
                    smtpObj.sendmail(MAIL_SENDER, [recipient_email], message.as_string())
                    smtpObj.quit()

                    sent_count += 1
                    sent_details.append({
                        "company": company.get('企业名称', '未知企业'),
                        "email": recipient_email
                    })

                    # 更新发送计数
                    with task_lock:
                        task_store[task_id]["sent_count"] = sent_count
                        task_store[task_id]["failed_count"] = failed_count
                        task_store[task_id]["sent_details"] = sent_details
                        task_store[task_id]["failed_details"] = failed_details

                    # 添加延迟，避免发送过快被标记为垃圾邮件
                    time.sleep(2)

                except smtplib.SMTPException as e:
                    failed_details.append({
                        "company": company.get('企业名称', '未知企业'),
                        "email": recipient_email,
                        "reason": str(e)
                    })
                    failed_count += 1

                    with task_lock:
                        task_store[task_id]["failed_count"] = failed_count
                        task_store[task_id]["failed_details"] = failed_details

            # 更新最终状态
            with task_lock:
                task_store[task_id]["status"] = "completed"
                task_store[task_id]["sent_count"] = sent_count
                task_store[task_id]["failed_count"] = failed_count
                task_store[task_id]["sent_details"] = sent_details
                task_store[task_id]["failed_details"] = failed_details

        except Exception as e:
            print(f"异步邮件发送失败: {e}")
            with task_lock:
                task_store[task_id]["status"] = f"error: {str(e)}"

    # 提交任务到线程池
    executor.submit(send_task)

    return task_id