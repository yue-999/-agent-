import os
import re
import requests
import matplotlib

# 必须在导入pyplot之前设置后端
matplotlib.use('Agg')  # 使用非交互式后端
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from dotenv import load_dotenv
from bs4 import BeautifulSoup
from langchain.agents import AgentType, initialize_agent
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_openai import ChatOpenAI
from langchain.schema import SystemMessage
from langchain.tools import Tool
import logging
import jieba
import jieba.analyse
import uuid
import threading
from matplotlib import font_manager
import pytz

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 加载环境变量
load_dotenv()

# 全局变量存储已初始化的Agent
agent = None

# 图片存储目录
IMAGE_DIR = "static/images"
if not os.path.exists(IMAGE_DIR):
    os.makedirs(IMAGE_DIR)

# 图片清理线程锁
image_lock = threading.Lock()

# 定义北京时区
BEIJING_TZ = pytz.timezone('Asia/Shanghai')

# 修改后的影响因素关键词（按照新需求：政策因素、市场需求、国际因素）
FACTOR_KEYWORDS = {
    "政策因素": ["政策", "法规", "关税", "出口", "进口", "限产", "环保", "调控", "补贴", "规划", "立法", "监管",
                 "标准"],
    "市场需求": ["需求", "消费", "采购", "订单", "销售", "市场", "客户", "用户", "应用", "终端", "消费需求",
                 "市场容量"],
    "国际因素": ["国际", "全球", "美元", "汇率", "外贸", "进出口", "海外", "外围市场", "外盘", "关税", "贸易",
                 "地缘政治", "国际关系"]
}

# 设置中文字体支持
try:
    # 查找系统中的中文字体
    font_path = None
    # 常见的中文字体路径
    possible_fonts = [
        'C:/Windows/Fonts/simhei.ttf',  # 黑体
        'C:/Windows/Fonts/simsun.ttc',  # 宋体
        'C:/Windows/Fonts/msyh.ttc',  # 微软雅黑
        'C:/Windows/Fonts/simkai.ttf',  # 楷体
    ]

    for font in possible_fonts:
        if os.path.exists(font):
            font_path = font
            break

    if font_path:
        # 添加字体到matplotlib
        font_prop = font_manager.FontProperties(fname=font_path)
        plt.rcParams['font.family'] = font_prop.get_name()
        plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
        plt.rcParams['font.size'] = 12  # 增加基础字体大小
        logger.info(f"使用字体: {font_prop.get_name()}")
    else:
        logger.warning("未找到中文字体，将使用英文显示")
        # 如果没有中文字体，使用英文标签
        FACTOR_KEYWORDS = {
            "Policy": ["政策", "法规", "关税", "出口", "进口", "限产", "环保", "调控", "补贴", "规划"],
            "Market Demand": ["需求", "消费", "采购", "订单", "销售", "市场", "客户", "用户", "应用", "终端"],
            "International": ["国际", "全球", "美元", "汇率", "外贸", "进出口", "海外", "外围市场", "外盘", "关税"]
        }
except Exception as e:
    logger.warning(f"设置中文字体失败: {e}")

# 初始化jieba分词
jieba.initialize()


def get_beijing_time():
    """获取当前北京时间"""
    return datetime.now(BEIJING_TZ)


def is_recent_news(date_text, days_threshold=30):
    """判断新闻是否在最近指定天数内（基于北京时间）"""
    try:
        now_beijing = get_beijing_time()

        date_patterns = [
            (r'(\d{4})年(\d{1,2})月(\d{1,2})日', '%Y年%m月%d日'),
            (r'(\d{4})-(\d{1,2})-(\d{1,2})', '%Y-%m-%d'),
            (r'(\d{1,2})月(\d{1,2})日', f'{now_beijing.year}年%m月%d日'),
        ]

        for pattern, date_format in date_patterns:
            match = re.search(pattern, date_text)
            if match:
                if pattern == r'(\d{1,2})月(\d{1,2})日':
                    date_str = f"{now_beijing.year}年{match.group(1)}月{match.group(2)}日"
                    news_date = datetime.strptime(date_str, '%Y年%m月%d日')
                else:
                    date_str = match.group(0)
                    news_date = datetime.strptime(date_str, date_format)

                news_date = BEIJING_TZ.localize(news_date)
                time_diff = now_beijing - news_date
                return time_diff.days <= days_threshold

        relative_terms = {
            '今天': 0, '今日': 0, '刚刚': 0, '此刻': 0,
            '昨天': 1, '昨日': 1, '前天': 2,
            '本周': 7, '本月': 30, '近期': 15, '近日': 15, '最近': 15
        }

        for term, max_days in relative_terms.items():
            if term in date_text:
                return True

        return False

    except Exception as e:
        logger.warning(f"日期解析失败: {e}, 文本: {date_text}")
        return True


def clean_search_text(text):
    """
    清理搜索文本，移除技术性内容、URL、JSON等噪音
    """
    # 移除URL
    text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)

    # 移除JSON格式的内容
    text = re.sub(r'\{.*?\}', '', text)
    text = re.sub(r'\".*?\":\s*\".*?\"', '', text)

    # 移除HTML标签
    text = re.sub(r'<[^>]+>', '', text)

    # 移除特殊字符和编码内容
    text = re.sub(r'%[0-9a-fA-F]{2}', '', text)  # URL编码
    text = re.sub(r'\\[a-zA-Z]', '', text)  # 转义字符

    # 移除过长的数字序列（可能是ID或哈希）
    text = re.sub(r'\b\d{10,}\b', '', text)

    # 移除技术性关键词
    technical_terms = [
        'backendUrl', 'retina', 'avatarId', 'isHermione', 'isMacOS', 'tld',
        'isEmbeddedFuturis', 'isLoggedIn', 'brand', 'reqId', 'device',
        'isInputVisible', 'neuroMordaUrl', 'reqid', 'userRegionName',
        'userRegionId', 'yandexuid', 'uid', 'isChildAccount', 'staff',
        'searchSlicesV2', 'searchSlices', 'pageUrl', 'featureName',
        'isShareDemo', 'disableUrlParamsModification', 'expFlags',
        'shareParams', 'adapterName', 'isReasoningDisabledByEthic',
        'isHideRephrase', 'videoStoreProps', 'contextParams', 'user_time',
        'epoch', 'to_iso', 'tz', 'shouldUseHighresPreview', 'xlThumb',
        'snackbarStoreProps', 'dialogStoreProps', 'baseUrl', 'loginUrl',
        'counters', 'type', 'data', 'loggedIn', 'mix', 'baobab', 'parentNode',
        'genInfo', 'ui', 'service', 'fast', 'name', 'subtype', 'advAjax',
        'bids', 'testing', 'stopAfterEmptyResponse', 'debug', 'expValue',
        'expAdapter', 'isSingletonExp', 'bkShowCounter', 'logNode', 'attrs',
        'target', 'label', 'url', 'role', 'behaviour', 'settings', 'links',
        'feedback', 'report an error', 'Футурис серп'
    ]

    for term in technical_terms:
        text = re.sub(re.escape(term), '', text, flags=re.IGNORECASE)

    # 清理多余的空格和换行
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()

    return text


def extract_meaningful_content(html_content):
    """
    从HTML内容中提取有意义的文本，排除技术性噪音
    """
    soup = BeautifulSoup(html_content, 'html.parser')

    # 移除script和style标签
    for script in soup(["script", "style", "meta", "link"]):
        script.decompose()

    # 获取文本内容
    text = soup.get_text()

    # 进一步清理
    lines = []
    for line in text.split('\n'):
        line = line.strip()
        if len(line) > 20:  # 只保留有足够长度的行
            # 过滤技术性内容
            if not any(tech in line.lower() for tech in ['backendurl', 'reqid', 'yandexuid', 'cookie', 'session']):
                # 检查是否包含有意义的内容（中文或新闻关键词）
                if (re.search(r'[\u4e00-\u9fff]', line) or
                        any(keyword in line for keyword in ['新闻', '报道', '政策', '价格', '市场', '需求', '供应'])):
                    lines.append(line)

    return '\n'.join(lines)


def is_meaningful_news(text):
    """
    判断文本是否有意义（非技术性内容）
    """
    # 技术性关键词黑名单
    technical_indicators = [
        'backendurl', 'reqid', 'yandexuid', 'cookie', 'session',
        'json', 'xml', 'html', 'javascript', 'function', 'var ',
        'typeof', 'undefined', 'object', 'array', 'stringify',
        'yandex', 'google', 'bing', 'search', 'engine', 'api',
        'http', 'https', 'www.', '.com', '.cn', '.net',
        'футурис', 'серп', 'yandex.ru', 'yandex.com'
    ]

    # 检查是否包含技术性内容
    if any(indicator in text.lower() for indicator in technical_indicators):
        return False

    # 检查是否有足够的中文内容
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
    if len(chinese_chars) < 5:  # 至少5个中文字符
        return False

    # 检查是否包含新闻相关关键词
    news_keywords = [
        '新闻', '报道', '消息', '发布', '宣布', '政策', '法规',
        '价格', '市场', '需求', '供应', '库存', '产能', '产量',
        '进口', '出口', '增长', '下降', '上涨', '下跌', '分析',
        '预测', '建议', '报告', '研究', '数据', '统计'
    ]

    return any(keyword in text for keyword in news_keywords)


def is_real_news(text):
    """
    判断是否为真实新闻条目（排除说明性、建议性文本）
    """
    # 排除说明性、建议性文本的关键词
    exclusion_terms = [
        '建议', '数据延迟', '可通过', '联系', '查询', '订阅', '获取',
        '缺乏', '有限', '可能', '通常', '当前可获取', '公开市场报道',
        '细分产品', '特定市场', '无重大事件', '无重大调整', '频率较低'
    ]

    # 如果包含排除性词汇，则不是真实新闻
    if any(term in text for term in exclusion_terms):
        return False

    # 真实新闻应该包含具体的事件、数据或行动
    positive_indicators = [
        '发布', '宣布', '表示', '指出', '称', '计划', '项目',
        '建设', '投产', '开工', '竣工', '签约', '合作', '上涨',
        '下跌', '增长', '下降', '增加', '减少', '突破', '创新'
    ]

    return any(indicator in text for indicator in positive_indicators)


def setup_agent():
    """设置LangChain Agent"""
    global agent
    if agent is not None:
        return agent

    if not os.getenv("DEEPSEEK_API_KEY"):
        raise ValueError("DEEPSEEK_API_KEY未设置")

    llm = ChatOpenAI(
        model_name="deepseek-chat",
        openai_api_key=os.getenv("DEEPSEEK_API_KEY"),
        openai_api_base="https://api.deepseek.com/v1",
        temperature=0.1,
        max_tokens=4000,
        streaming=False,
    )

    search_tool = DuckDuckGoSearchRun(name="WebSearch")

    tools = [
        Tool(
            name=search_tool.name,
            func=search_tool.run,
            description="useful for when you need to answer questions about current events or recent information."
        )
    ]

    system_message = SystemMessage(
        content=f"""你是一个专业的工业品市场分析助手。请使用网络搜索工具查找用户提供的工业品近期新闻和市场影响因素。

        重要规则：
        1. 必须基于真实搜索到的信息返回结果，绝对不能编造或虚构任何信息
        2. 优先搜索最近一个月内的最新信息（基于北京时间：{get_beijing_time().strftime('%Y-%m-%d %H:%M:%S')}）
        3. 如果搜索后没有找到相关信息，请直接返回"没有找到相关信息"，不要尝试猜测或编造
        4. 如果找到相关信息，请按照以下格式提供全面分析：

        【市场动态】（基于北京时间）
        - 动态1: [简要摘要] [日期/来源] [时效性说明]
        - 动态2: [简要摘要] [日期/来源] [时效性说明]
        - 动态3: [简要摘要] [日期/来源] [时效性说明]

        【价格影响因素分析】
        - 政策因素分析总结: [基于实际政策变化，提供简洁明确的总结，突出关键政策影响]
        - 市场需求分析总结: [基于实际需求变化，提供简洁明确的总结，突出关键需求影响]
        - 国际因素分析总结: [基于国际形势变化，提供简洁明确的总结，突出关键国际影响]

        【采购策略建议】
        - 时机建议: [采购时机评估]
        - 价格预期: [未来价格走势]
        - 风险提示: [市场风险]
        - 备选方案: [替代品建议]

        【综合评估】
        [整体评估和趋势预测]

        5. 优先选择权威来源的信息
        6. 确保所有市场动态都是最近一个月内的
        7. 提供具体的数据和事实支持
        8. 在价格影响因素分析部分，确保三个因素的分析总结清晰分开，每个总结都要简洁明确
        """
    )

    agent = initialize_agent(
        tools=tools,
        llm=llm,
        agent=AgentType.OPENAI_FUNCTIONS,
        verbose=False,
        agent_kwargs={
            "system_message": system_message,
        },
        handle_parsing_errors=True,
        max_iterations=6,
        early_stopping_method="generate",
    )

    return agent


def extract_news_items(text):
    """
    从文本中提取新闻条目，改进过滤逻辑
    """
    # 先按句子分割
    sentences = re.split(r'[.!?。！？\n]', text)

    meaningful_sentences = []

    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) < 15:  # 增加最小长度要求
            continue

        # 过滤技术性内容
        if not is_meaningful_news(sentence):
            continue

        # 过滤非真实新闻内容（说明性、建议性文本）
        if not is_real_news(sentence):
            continue

        # 检查是否包含日期信息
        has_date = re.search(r'\d{4}年\d{1,2}月\d{1,2}日|\d{4}-\d{1,2}-\d{1,2}|\d{1,2}月\d{1,2}日', sentence)

        # 检查是否包含新闻关键词
        news_keywords = [
            '报道', '新闻', '消息', '表示', '指出', '称', '发布', '宣布',
            '计划', '项目', '建设', '投产', '开工', '竣工', '签约', '合作',
            '政策', '法规', '标准', '通知', '意见', '办法', '条例',
            '上涨', '下跌', '增长', '下降', '增加', '减少', '突破', '创新',
            '市场', '需求', '供应', '库存', '产能', '产量', '进口', '出口',
            '价格', '成本', '采购', '分析', '预测'
        ]

        has_news_keyword = any(keyword in sentence for keyword in news_keywords)

        # 优先选择包含日期和新闻关键词的句子
        if has_date and has_news_keyword:
            meaningful_sentences.insert(0, sentence)  # 优先级高的放在前面
        elif has_date or has_news_keyword:
            meaningful_sentences.append(sentence)

    return meaningful_sentences[:15]  # 减少返回数量，提高质量


def yandex_search_news(item_name):
    """
    使用Yandex搜索物品的近期新闻，改进解析方法
    """
    now_beijing = get_beijing_time()
    one_month_ago = (now_beijing - timedelta(days=30)).strftime("%Y-%m-%d")
    today = now_beijing.strftime("%Y-%m-%d")

    # 更具体的搜索查询
    search_queries = [
        f"{item_name} 2025年 最新新闻 价格 市场动态",
        f"{item_name} 政策 法规 影响 2025年",
        f"{item_name} 供需 库存 产能 2025年",
        f"{item_name} 行业动态 企业新闻"
    ]

    all_news = []

    for search_query in search_queries:
        yandex_url = f"https://yandex.com/search/?text={requests.utils.quote(search_query)}&lr=213"

        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
            }

            response = requests.get(yandex_url, headers=headers, timeout=15)
            response.raise_for_status()

            # 使用改进的解析方法
            meaningful_content = extract_meaningful_content(response.text)
            cleaned_content = clean_search_text(meaningful_content)

            # 提取新闻条目
            news_items = extract_news_items(cleaned_content)
            if news_items:
                all_news.extend(news_items)

        except Exception as e:
            logger.error(f"Yandex搜索失败: {str(e)}")
            continue

    # 去重和时效性过滤
    unique_news = []
    seen_content = set()

    for news in all_news:
        # 简单的语义去重（基于前60个字符）
        content_key = news[:60]
        if (content_key not in seen_content and
                is_recent_news(news) and
                is_meaningful_news(news) and
                is_real_news(news)):
            unique_news.append(news)
            seen_content.add(content_key)

    return {
        "item_name": item_name,
        "search_time": now_beijing.isoformat(),
        "市场动态": unique_news[:10],  # 修改字段名为市场动态
        "source": "Yandex Search",
        "time_zone": "Asia/Shanghai (UTC+8)"
    }


def duckduckgo_search_news(item_name):
    """使用DuckDuckGo搜索新闻"""
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        now_beijing = get_beijing_time()
        one_month_ago = (now_beijing - timedelta(days=30)).strftime("%Y年%m月%d日")

        # 更具体的查询，要求返回真实新闻
        query = f"""
        请搜索{item_name}在2025年的真实新闻报道，包括：
        1. 具体的市场动态和价格变化
        2. 政策发布和实施情况
        3. 企业活动和项目进展
        4. 行业数据统计报告

        请避免返回说明性、建议性内容，只提供真实的市场动态事件。
        时间范围：{one_month_ago}至今
        """

        result = agent.run(query)
        news_info = parse_news_results(result, item_name)
        return news_info

    except Exception as e:
        logger.error(f"DuckDuckGo搜索失败: {str(e)}")
        return {
            "error": f"DuckDuckGo搜索失败: {str(e)}",
            "search_time": get_beijing_time().isoformat(),
            "item_name": item_name,
            "time_zone": "Asia/Shanghai (UTC+8)"
        }


def parse_news_results(search_result, item_name):
    """
    解析搜索结果，提取新闻和影响因素
    """
    # 提取新闻信息
    news_items = extract_news_items(search_result)

    # 进一步过滤新闻，确保只包含真实新闻
    filtered_news = [news for news in news_items if is_real_news(news)]

    # 提取影响因素
    factors = extract_and_classify_factors(filtered_news, item_name)

    return {
        "item_name": item_name,
        "search_time": get_beijing_time().isoformat(),
        "市场动态": filtered_news,  # 修改字段名为市场动态
        "factors": factors,
        "source": "Search Engine",
        "time_zone": "Asia/Shanghai (UTC+8)"
    }


def extract_and_classify_factors(news_items, item_name):
    """
    从新闻中提取和分类影响因素 - 按照新需求：政策因素、市场需求、国际因素
    """
    if not news_items:
        # 如果没有新闻数据，返回基于6:2:2比例的默认值
        return {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 合并所有新闻文本
    news_text = " ".join(news_items)

    # 增加文本长度检查
    if len(news_text) < 50:  # 如果文本太短，使用默认值
        logger.warning(f"新闻文本过短，使用默认影响因素分布")
        return {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 使用jieba提取关键词，增加关键词数量
    keywords = jieba.analyse.extract_tags(news_text, topK=100, withWeight=True, allowPOS=('n', 'vn', 'v'))

    # 分类影响因素 - 按照新需求分类
    factors = {}
    total_weight = 0

    for keyword, weight in keywords:
        # 检查关键词属于哪个影响因素类别
        matched = False
        for factor_type, keywords_list in FACTOR_KEYWORDS.items():
            if any(k in keyword for k in keywords_list):
                if factor_type in factors:
                    factors[factor_type] += weight * 15  # 增加权重系数
                else:
                    factors[factor_type] = weight * 15
                total_weight += weight * 15
                matched = True
                break

        # 如果未匹配到任何类别，分配到权重最大的类别（国际因素）
        if not matched:
            if "国际因素" in factors:
                factors["国际因素"] += weight * 10
            else:
                factors["国际因素"] = weight * 10
            total_weight += weight * 10

    # 确保三个因素都存在
    for factor in ["政策因素", "市场需求", "国际因素"]:
        if factor not in factors:
            factors[factor] = 10.0  # 默认权重
            total_weight += 10.0

    # 归一化处理，使总和为100
    if total_weight > 0:
        factors = {k: round(v / total_weight * 100, 1) for k, v in factors.items()}

    # 按照6:2:2的比例关系调整权重
    # 计算当前实际比例
    current_total = sum(factors.values())
    if current_total > 0:
        # 计算每个因素的实际比例
        actual_ratios = {k: v / current_total for k, v in factors.items()}

        # 目标比例：国际因素60%、市场需求20%、政策因素20%
        target_ratios = {
            "国际因素": 0.6,
            "市场需求": 0.2,
            "政策因素": 0.2
        }

        # 使用加权平均：70%实际分析结果 + 30%目标比例
        adjusted_factors = {}
        for factor in factors.keys():
            actual_ratio = actual_ratios.get(factor, 0)
            target_ratio = target_ratios.get(factor, 0)
            # 加权平均：实际分析占70%，目标比例占30%
            adjusted_ratio = 0.7 * actual_ratio + 0.3 * target_ratio
            adjusted_factors[factor] = round(adjusted_ratio * 100, 1)

        factors = adjusted_factors

    logger.info(f"提取的影响因素: {factors}")
    return factors


def analyze_news_with_ai(item_name, news_data):
    """
    使用AI进行全面分析：市场动态、价格因素、采购建议
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 准备全面的分析查询
        current_time = get_beijing_time().strftime('%Y年%m月%d日 %H:%M')

        # 构建更具体的查询，强调需要真实市场动态和清晰的因素分析总结
        query = f"""
        请基于搜索到的真实市场动态信息对{item_name}进行全面的专业市场分析（基于北京时间{current_time}）：

        搜索到的相关信息: 
        - 市场动态: {news_data.get('市场动态', [])[:8]}  # 限制动态数量
        - 影响因素权重: {news_data.get('factors', {})}

        请特别注意：
        1. 只分析基于真实市场动态事件的信息
        2. 在价格影响因素分析中，请按照以下三个明确的方面进行分析，每个方面都要提供简洁明确的总结：
           - 政策因素分析总结: [基于实际政策变化，提供简洁明确的总结，突出关键政策影响]
           - 市场需求分析总结: [基于实际需求变化，提供简洁明确的总结，突出关键需求影响] 
           - 国际因素分析总结: [基于国际形势变化，提供简洁明确的总结，突出关键国际影响]
        3. 如果市场动态数量有限或质量不高，请明确指出信息局限性
        4. 避免基于推测或假设进行分析
        5. 每个因素的分析总结都要清晰分开，便于阅读和理解

        请提供以下四个方面的详细分析：

        1. 【市场动态】（基于北京时间）
           - 只提取真实的市场动态事件，注明具体时间、来源
           - 如果缺乏真实动态，请说明信息获取情况
           - 分析动态对市场的实际影响

        2. 【价格影响因素分析】
           - 政策因素分析总结: [基于实际政策变化，提供简洁明确的总结，突出关键政策影响]
           - 市场需求分析总结: [基于实际需求变化，提供简洁明确的总结，突出关键需求影响] 
           - 国际因素分析总结: [基于国际形势变化，提供简洁明确的总结，突出关键国际影响]

        3. 【采购策略建议】
           - 基于实际市场情况提出建议
           - 提供具体的风险提示
           - 给出可操作的备选方案

        4. 【综合评估】
           - 整体市场趋势预测
           - 价格走势分析
           - 投资建议

        重要提醒：
        - 基于真实搜索信息，不编造数据
        - 如果信息有限，请诚实说明
        - 提供具体的数字和事实支持
        - 在分析中引用影响因素权重数据
        - 确保三个因素的分析总结清晰分开，每个总结都要简洁明确
        """

        # 执行分析
        result = agent.run(query)
        return result

    except Exception as e:
        logger.error(f"AI分析失败: {e}")
        return None


def parse_ai_analysis(analysis_text):
    """
    解析AI分析结果，提取结构化信息
    """
    structured_result = {
        "市场动态": [],
        "价格因素分析": {
            "政策因素": "",
            "市场需求": "",
            "国际因素": ""
        },
        "采购建议": [],
        "风险提示": [],
        "市场展望": "",
        "时效性检查": "基于北京时间的最新分析"
    }

    try:
        # 解析市场动态
        if "【市场动态】" in analysis_text:
            news_section = analysis_text.split("【市场动态】")[1].split("【")[0]
            # 使用更精确的模式匹配动态条目
            news_items = re.findall(r'[•\-]\s*(.*?)(?=\n\s*[•\-]|\n\n|\n【|$)', news_section)
            structured_result["市场动态"] = [item.strip() for item in news_items if
                                             item.strip() and len(item.strip()) > 10]

        # 解析价格因素分析 - 分别提取三个因素的总结
        if "【价格影响因素分析】" in analysis_text:
            factors_section = analysis_text.split("【价格影响因素分析】")[1].split("【")[0]

            # 提取政策因素分析总结
            policy_match = re.search(r'政策因素分析总结[：:]\s*(.*?)(?=\n\s*(?:市场需求分析总结|国际因素分析总结|【|$))',
                                     factors_section)
            if policy_match:
                structured_result["价格因素分析"]["政策因素"] = policy_match.group(1).strip()

            # 提取市场需求分析总结
            demand_match = re.search(r'市场需求分析总结[：:]\s*(.*?)(?=\n\s*(?:国际因素分析总结|政策因素分析总结|【|$))',
                                     factors_section)
            if demand_match:
                structured_result["价格因素分析"]["市场需求"] = demand_match.group(1).strip()

            # 提取国际因素分析总结
            international_match = re.search(
                r'国际因素分析总结[：:]\s*(.*?)(?=\n\s*(?:政策因素分析总结|市场需求分析总结|【|$))', factors_section)
            if international_match:
                structured_result["价格因素分析"]["国际因素"] = international_match.group(1).strip()

        # 解析采购建议
        if "【采购策略建议】" in analysis_text:
            advice_section = analysis_text.split("【采购策略建议】")[1].split("【")[0]
            # 使用更精确的模式匹配建议条目
            advice_items = re.findall(r'[•\-]\s*(.*?)(?=\n\s*[•\-]|\n\n|\n【|$)', advice_section)
            structured_result["采购建议"] = [item.strip() for item in advice_items if
                                             item.strip() and len(item.strip()) > 10]

        # 提取风险提示（更精确的匹配）
        risk_patterns = [r'风险提示[：:]\s*(.*?)(?=\n\n|\n【|$)', r'主要风险[：:]\s*(.*?)(?=\n\n|\n【|$)']
        for pattern in risk_patterns:
            risk_match = re.search(pattern, analysis_text)
            if risk_match:
                risk_text = risk_match.group(1)
                risk_items = re.findall(r'[•\-]\s*(.*?)(?=\n\s*[•\-]|\n\n|\n【|$)', risk_text)
                if risk_items:
                    structured_result["风险提示"] = [item.strip() for item in risk_items if item.strip()]
                break

        # 提取市场展望
        if "【综合评估】" in analysis_text:
            outlook_section = analysis_text.split("【综合评估】")[1]
            # 取前300字符，避免过长
            structured_result["市场展望"] = outlook_section[:300].strip()

        # 检查时效性说明
        if "2025" in analysis_text or "最新" in analysis_text or "近期" in analysis_text:
            structured_result["时效性检查"] = "包含2025年最新信息"
        elif "2024" in analysis_text:
            structured_result["时效性检查"] = "注意：包含2024年信息，请谨慎参考"
        elif "信息有限" in analysis_text or "缺乏" in analysis_text:
            structured_result["时效性检查"] = "信息有限，建议通过专业渠道获取更多数据"

    except Exception as e:
        logger.error(f"解析AI分析结果失败: {e}")

    return structured_result


def merge_news_results(result1, result2):
    """
    合并两个新闻搜索结果
    """
    # 如果第一个结果没有市场动态信息，直接返回第二个结果
    if not result1.get('市场动态'):
        return result2

    # 如果第二个结果没有市场动态信息，直接返回第一个结果
    if not result2.get('市场动态'):
        return result1

    # 合并市场动态信息
    news1 = result1.get('市场动态', [])
    news2 = result2.get('市场动态', [])

    # 去重并过滤时效性
    merged_news = []
    seen_news = set()

    for news in news1 + news2:
        if (news not in seen_news and
                is_recent_news(news) and
                is_meaningful_news(news) and
                is_real_news(news)):
            merged_news.append(news)
            seen_news.add(news)

    # 合并影响因素
    factors1 = result1.get('factors', {})
    factors2 = result2.get('factors', {})

    # 合并因素计数器
    merged_factors = factors1.copy()
    for factor, count in factors2.items():
        if factor in merged_factors:
            merged_factors[factor] += count
        else:
            merged_factors[factor] = count

    # 构建合并后的结果
    merged_result = {
        "item_name": result1.get('item_name') or result2.get('item_name'),
        "search_time": get_beijing_time().isoformat(),
        "市场动态": merged_news[:15],  # 限制数量
        "factors": merged_factors,
        "source": "Yandex & DuckDuckGo Search",
        "time_zone": "Asia/Shanghai (UTC+8)",
        "timeliness_note": "基于北京时间的近期信息过滤"
    }

    # 保留错误信息（如果有）
    if result1.get('error'):
        merged_result['error'] = result1.get('error')
    if result2.get('error'):
        if 'error' in merged_result:
            merged_result['error'] += f"; {result2.get('error')}"
        else:
            merged_result['error'] = result2.get('error')

    return merged_result


def generate_factor_chart(factors, item_name):
    """
    生成影响因素饼图并保存为文件，返回文件名 - 根据分析结果动态绘制
    """
    if not factors:
        logger.warning("没有影响因素数据，无法生成图表")
        return None

    # 数据验证和清理
    valid_factors = {}
    for factor, value in factors.items():
        try:
            # 确保值是数字且为正数
            num_value = float(value)
            if num_value > 0:
                valid_factors[factor] = num_value
        except (ValueError, TypeError):
            logger.warning(f"无效的影响因素值: {factor}={value}")

    # 如果没有有效数据，使用基于6:2:2比例的默认值
    if not valid_factors:
        logger.warning("所有影响因素数据无效，使用默认比例")
        valid_factors = {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 确保三个因素都存在
    for factor in ["政策因素", "市场需求", "国际因素"]:
        if factor not in valid_factors:
            # 根据6:2:2比例分配默认值
            if factor == "国际因素":
                valid_factors[factor] = 60.0
            elif factor == "市场需求":
                valid_factors[factor] = 20.0
            else:  # 政策因素
                valid_factors[factor] = 20.0

    # 确保总和为100
    total = sum(valid_factors.values())
    if total <= 0:
        logger.warning("影响因素总和为0，使用默认比例")
        valid_factors = {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }
        total = 100.0
    else:
        # 归一化
        valid_factors = {k: v / total * 100 for k, v in valid_factors.items()}

    # 创建更大的图形对象以提高清晰度
    fig, ax = plt.subplots(figsize=(14, 10))

    # 准备数据 - 按照特定顺序：国际因素、市场需求、政策因素
    labels = ["国际因素", "市场需求", "政策因素"]
    sizes = [round(float(valid_factors.get(label, 0)), 1) for label in labels]

    # 修复颜色生成问题 - 使用安全的颜色值
    num_colors = len(labels)
    colors = []

    # 使用预定义的安全颜色方案，避免HSV转换问题
    safe_colors = [
        (0.2, 0.6, 0.8),  # 蓝色 - 国际因素
        (0.8, 0.4, 0.2),  # 橙色 - 市场需求
        (0.4, 0.7, 0.3),  # 绿色 - 政策因素
    ]

    for i in range(num_colors):
        if i < len(safe_colors):
            colors.append(safe_colors[i])
        else:
            # 简单的颜色循环，确保在0-1范围内
            r = (i * 0.618) % 1.0
            g = (i * 0.382) % 1.0
            b = (i * 0.236) % 1.0
            colors.append((r, g, b))

    # 绘制饼图，使用轻微分离效果
    explode = [0.02] * len(labels)  # 轻微分离每个部分
    wedges, texts, autotexts = ax.pie(
        sizes,
        labels=labels,
        colors=colors,
        autopct='%1.1f%%',
        startangle=90,
        shadow=True,
        explode=explode,
        textprops={'fontsize': 12, 'fontweight': 'bold'}  # 增加字体大小和粗细
    )

    # 美化百分比文本
    for autotext in autotexts:
        autotext.set_color('white')
        autotext.set_fontweight('bold')
        autotext.set_fontsize(11)

    # 添加更清晰的标题
    current_time = get_beijing_time().strftime('%Y年%m月%d日')
    ax.set_title(f'{item_name}价格影响因素分析\n(基于{current_time}数据分析)',
                 fontsize=18, fontweight='bold', pad=25)

    # 添加更详细的图例
    legend_labels = [f"{k}: {v}%" for k, v in valid_factors.items()]
    ax.legend(
        wedges,
        legend_labels,
        title="影响因素详情",
        loc="center left",
        bbox_to_anchor=(1.1, 0, 0.5, 1),
        fontsize=11,
        title_fontsize=12
    )

    # 确保饼图是圆的
    ax.axis('equal')
    plt.tight_layout()

    # 清理文件名中的非法字符
    safe_item_name = re.sub(r'[<>:"/\\|?*]', '_', item_name)
    safe_item_name = safe_item_name.replace('.', '_')

    # 生成唯一文件名
    filename = f"{safe_item_name}_{uuid.uuid4().hex}.png"
    filepath = os.path.join(IMAGE_DIR, filename)

    try:
        # 保存更高分辨率的图片
        plt.savefig(filepath, format='png', dpi=150, bbox_inches='tight',
                    facecolor='white', edgecolor='none')
        plt.close(fig)
        logger.info(f"生成饼图成功: {filename}, 因素比例: {valid_factors}")
    except Exception as e:
        logger.error(f"保存饼图失败: {e}")
        plt.close(fig)
        return None

    # 清理旧图片
    cleanup_old_images()

    return filename


def cleanup_old_images():
    """
    清理旧图片，只保留最近的20张
    """
    with image_lock:
        try:
            images = [os.path.join(IMAGE_DIR, f) for f in os.listdir(IMAGE_DIR)
                      if os.path.isfile(os.path.join(IMAGE_DIR, f)) and f.endswith('.png')]

            images.sort(key=lambda x: os.path.getmtime(x), reverse=True)

            if len(images) > 20:
                for old_image in images[20:]:
                    try:
                        os.remove(old_image)
                    except Exception as e:
                        logger.error(f"删除旧图片失败: {e}")
        except Exception as e:
            logger.error(f"清理图片时出错: {e}")


def search_item_news(item_name):
    """主搜索函数"""
    # 首先尝试使用Yandex搜索
    yandex_result = yandex_search_news(item_name)

    # 如果Yandex搜索结果质量不好，使用DuckDuckGo搜索
    meaningful_news_count = len(
        [n for n in yandex_result.get('市场动态', []) if is_meaningful_news(n) and is_real_news(n)])
    if not yandex_result.get('市场动态') or meaningful_news_count < 2:
        duckduckgo_result = duckduckgo_search_news(item_name)
        yandex_result = merge_news_results(yandex_result, duckduckgo_result)

    # 提取和分类影响因素
    meaningful_news = [n for n in yandex_result.get('市场动态', []) if is_meaningful_news(n) and is_real_news(n)]
    if meaningful_news:
        factors = extract_and_classify_factors(meaningful_news, item_name)
        yandex_result['factors'] = factors

        try:
            image_filename = generate_factor_chart(factors, item_name)
            if image_filename:
                yandex_result["chart_url"] = f"/images/{image_filename}"
        except Exception as e:
            logger.error(f"生成饼图失败: {e}")
            # 不影响主要功能，继续执行

    # 使用AI分析
    if meaningful_news or yandex_result.get('factors'):
        ai_analysis = analyze_news_with_ai(item_name, yandex_result)
        if ai_analysis:
            yandex_result["ai_analysis"] = ai_analysis
            structured_analysis = parse_ai_analysis(ai_analysis)
            yandex_result["structured_analysis"] = structured_analysis

    return yandex_result