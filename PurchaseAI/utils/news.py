import os
import re
import requests
import matplotlib
import socket
import struct
from datetime import datetime, timedelta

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

# 可信域名列表（放宽条件）
CREDIBLE_DOMAINS = {
    # 官方媒体
    'gov.cn', 'xinhuanet.com', 'people.com.cn', 'cctv.com', 'china.com.cn',
    'xinhua.org', 'chinanews.com', 'gmw.cn', 'ce.cn', 'stdaily.com',

    # 主流门户
    'sina.com.cn', 'sohu.com', '163.com', 'qq.com', 'ifeng.com',
    'sina.com', 'sohu.com', 'netease.com', 'tencent.com',

    # 专业财经媒体
    'finance.sina.com.cn', 'business.sohu.com', 'money.163.com',
    'hexun.com', 'eastmoney.com', 'cnfol.com', 'yicai.com',
    'caixin.com', '21cn.com', 'jrj.com.cn',

    # 行业专业网站
    'steelhome.cn', 'mysteel.com', 'coal.com.cn', 'oilchem.net',
    'cableabc.com', 'alibaba.com', 'hc360.com', 'miit.gov.cn',
    'ndrc.gov.cn', 'mofcom.gov.cn',

    # 放宽条件：常见新闻域名
    'news.cn', 'news.com.cn', 'china.com', 'sohu.com', '163.com',
    'qq.com', 'ifeng.com', 'people.com.cn', 'cctv.com'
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

# NTP服务器列表
NTP_SERVERS = [
    'ntp.aliyun.com',
    'time.windows.com',
    'pool.ntp.org',
    'time.apple.com'
]


def get_ntp_time():
    """
    从NTP服务器获取网络时间
    """
    for server in NTP_SERVERS:
        try:
            # NTP协议实现
            client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            client.settimeout(5.0)

            # NTP协议数据包
            data = b'\x1b' + 47 * b'\0'
            client.sendto(data, (server, 123))
            data, address = client.recvfrom(1024)

            if data:
                # 解析NTP时间戳
                t = struct.unpack('!12I', data)[10]
                t -= 2208988800  # 从1900年转到1970年
                ntp_time = datetime.fromtimestamp(t, tz=pytz.UTC)
                ntp_time = ntp_time.astimezone(BEIJING_TZ)
                client.close()
                logger.info(f"NTP时间同步成功: {server} -> {ntp_time}")
                return ntp_time
        except Exception as e:
            logger.warning(f"NTP服务器 {server} 同步失败: {e}")
            continue

    # 如果所有NTP服务器都失败，返回系统时间
    logger.warning("所有NTP服务器同步失败，使用系统时间")
    return datetime.now(BEIJING_TZ)


def get_verified_timestamp():
    """
    获取经过验证的时间戳
    """
    try:
        # 获取NTP网络时间
        ntp_time = get_ntp_time()
        system_time = datetime.now(BEIJING_TZ)

        # 检查时间差异（5分钟阈值）
        time_diff = abs((system_time - ntp_time).total_seconds())
        if time_diff > 300:  # 5分钟差异
            logger.warning(f"系统时间与NTP时间差异较大: {time_diff}秒，使用NTP时间")
            return ntp_time
        else:
            logger.info(f"系统时间验证通过，差异: {time_diff}秒")
            return system_time

    except Exception as e:
        logger.error(f"NTP时间同步失败，使用系统时间: {e}")
        return datetime.now(BEIJING_TZ)


def get_beijing_time():
    """获取当前验证过的北京时间"""
    return get_verified_timestamp()


def enhanced_recency_check(date_text, content, threshold_days=30):
    """
    增强的时效性检查（放宽条件）
    """
    try:
        now_beijing = get_beijing_time()
        current_year = now_beijing.year

        # 放宽条件：不强制要求包含当前年份
        # 检查是否包含相对时间术语
        relative_terms = ['今天', '昨日', '本周', '本月', '近期', '刚刚', '最近']
        if any(term in date_text for term in relative_terms):
            return True

        # 多种日期格式解析
        date_patterns = [
            (r'(\d{4})年(\d{1,2})月(\d{1,2})日', '%Y年%m月%d日'),
            (r'(\d{4})-(\d{1,2})-(\d{1,2})', '%Y-%m-%d'),
            (r'(\d{4})/(\d{1,2})/(\d{1,2})', '%Y/%m/%d'),
            (r'(\d{1,2})月(\d{1,2})日', f'{current_year}年%m月%d日'),
        ]

        parsed_date = None
        for pattern, date_format in date_patterns:
            match = re.search(pattern, date_text)
            if match:
                try:
                    if pattern == r'(\d{1,2})月(\d{1,2})日':
                        date_str = f"{current_year}年{match.group(1)}月{match.group(2)}日"
                        parsed_date = datetime.strptime(date_str, '%Y年%m月%d日')
                    else:
                        date_str = match.group(0)
                        parsed_date = datetime.strptime(date_str, date_format)

                    parsed_date = BEIJING_TZ.localize(parsed_date)
                    break
                except ValueError:
                    continue

        # 相对时间术语处理
        if not parsed_date:
            relative_terms_days = {
                '今天': 0, '今日': 0, '刚刚': 0, '此刻': 0,
                '昨天': 1, '昨日': 1, '前天': 2,
                '本周': 7, '本月': 30, '近期': 15, '近日': 15, '最近': 15
            }

            for term, days in relative_terms_days.items():
                if term in date_text:
                    parsed_date = now_beijing - timedelta(days=days)
                    break

        # 如果没有日期信息，放宽条件：假设是近期的
        if not parsed_date:
            logger.info("未找到日期信息，假设为近期内容")
            return True

        # 时间逻辑检查
        if parsed_date > now_beijing:
            logger.warning(f"未来日期无效: {parsed_date}")
            return False

        # 时效性阈值检查
        time_diff = now_beijing - parsed_date
        is_recent = time_diff.days <= threshold_days

        if not is_recent:
            logger.warning(f"内容已过期: {time_diff.days}天前")

        return is_recent

    except Exception as e:
        logger.error(f"时效性检查失败: {e}")
        return True  # 出错时默认通过，避免过度过滤


def extract_domain_from_url(url):
    """
    从URL中提取域名
    """
    try:
        # 移除协议部分
        domain = re.sub(r'^https?://', '', url)
        # 移除路径部分
        domain = re.sub(r'/.*$', '', domain)
        # 移除端口部分
        domain = re.sub(r':\d+$', '', domain)
        return domain.lower()
    except:
        return ""


def assess_source_credibility(domain, content):
    """
    评估信息来源可信度（放宽条件）
    """
    credibility_score = 0
    indicators = []

    # 域名可信度评估（放宽条件）
    if domain:
        for credible_domain in CREDIBLE_DOMAINS:
            if credible_domain in domain:
                credibility_score += 20  # 降低权重
                indicators.append(f"可信域名: {credible_domain}")
                break
        else:
            # 放宽条件：普通域名也给基础分
            credibility_score += 10
            indicators.append("普通域名")

    # 内容特征评估（放宽条件）
    content_indicators = {
        '责任编辑': 5,  # 降低权重
        '记者': 5,
        '来源': 5,
        '发布时间': 5,
        '本报讯': 3,
        '报道': 3,
        '资讯': 3
    }

    for indicator, score in content_indicators.items():
        if indicator in content:
            credibility_score += score
            indicators.append(f"内容特征: {indicator}")

    # 放宽条件：不强制要求联系方式
    if re.search(r'联系电话?[：:]\s*\d+', content):
        credibility_score += 5  # 降低权重

    # 内容长度和质量（放宽条件）
    if len(content) > 100:  # 降低长度要求
        credibility_score += 5
        indicators.append("内容详实")

    # 检查具体数据引用（放宽条件）
    if re.search(r'\d+%|\d+元|\d+吨|\d+元/吨', content):
        credibility_score += 5  # 降低权重
        indicators.append("包含具体数据")

    # 放宽可信度等级判定阈值
    if credibility_score >= 30:  # 降低阈值
        credibility_level = "高"
    elif credibility_score >= 20:
        credibility_level = "中"
    elif credibility_score >= 10:
        credibility_level = "低"
    else:
        credibility_level = "极低"

    return {
        "score": credibility_score,
        "level": credibility_level,
        "indicators": indicators,
        "domain": domain
    }


def is_recent_news(date_text, days_threshold=30):
    """判断新闻是否在最近指定天数内（基于北京时间）- 放宽条件"""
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

        # 放宽条件：如果没有日期信息，默认通过
        return True

    except Exception as e:
        logger.warning(f"日期解析失败: {e}, 文本: {date_text}")
        return True  # 出错时默认通过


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
    从HTML内容中提取有意义的文本，排除技术性噪音，同时提取来源信息
    """
    soup = BeautifulSoup(html_content, 'html.parser')

    # 提取可能的来源信息
    source_info = ""
    meta_tags = soup.find_all('meta')
    for meta in meta_tags:
        if meta.get('property') in ['og:site_name', 'twitter:site']:
            source_info = meta.get('content', '')
            break

    # 尝试从链接中提取域名
    domain = ""
    links = soup.find_all('a', href=True)
    for link in links:
        href = link.get('href', '')
        if 'http' in href:
            domain = extract_domain_from_url(href)
            if any(credible in domain for credible in CREDIBLE_DOMAINS):
                break

    # 移除script和style标签
    for script in soup(["script", "style", "meta", "link"]):
        script.decompose()

    # 获取文本内容
    text = soup.get_text()

    # 进一步清理
    lines = []
    for line in text.split('\n'):
        line = line.strip()
        if len(line) > 10:  # 降低长度要求
            # 过滤技术性内容
            if not any(tech in line.lower() for tech in ['backendurl', 'reqid', 'yandexuid', 'cookie', 'session']):
                # 放宽条件：不强制要求中文内容
                if (re.search(r'[\u4e00-\u9fff]', line) or
                        any(keyword in line for keyword in ['新闻', '报道', '政策', '价格', '市场', '需求', '供应'])):
                    lines.append(line)

    content = '\n'.join(lines)

    # 返回内容和来源信息
    return {
        "content": content,
        "source_info": source_info,
        "domain": domain
    }


def is_meaningful_news(text):
    """
    判断文本是否有意义（非技术性内容）- 放宽条件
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

    # 放宽条件：降低中文内容要求
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
    if len(chinese_chars) < 3:  # 降低到3个中文字符
        return False

    # 放宽条件：不强制要求新闻关键词
    return True


def is_real_news(text):
    """
    判断是否为真实新闻条目（排除说明性、建议性文本）- 放宽条件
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

    # 放宽条件：不强制要求具体事件指标
    return True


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

    current_time = get_beijing_time().strftime('%Y年%m月%d日 %H:%M:%S')

    system_message = SystemMessage(
        content=f"""你是一个专业的工业品市场分析助手。请使用网络搜索工具查找用户提供的工业品近期新闻和市场影响因素。

        重要规则：
        1. 必须基于真实搜索到的信息返回结果，绝对不能编造或虚构任何信息
        2. 优先搜索最近一个月内的最新信息（基于北京时间：{current_time}）
        3. 如果搜索后没有找到相关信息，请直接返回"没有找到相关信息"，不要尝试猜测或编造
        4. 如果找到相关信息，请按照以下格式提供全面分析：

        【市场动态】（基于北京时间{current_time}）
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
    从文本中提取新闻条目，改进过滤逻辑 - 使用原有简化版本
    """
    # 先按句子分割
    sentences = re.split(r'[.!?。！？\n]', text)

    meaningful_sentences = []

    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) < 10:  # 降低最小长度要求
            continue

        # 过滤技术性内容
        if not is_meaningful_news(sentence):
            continue

        # 过滤非真实新闻内容（说明性、建议性文本）
        if not is_real_news(sentence):
            continue

        # 放宽时效性检查
        if not is_recent_news(sentence):
            continue

        meaningful_sentences.append(sentence)

    return meaningful_sentences[:15]  # 减少返回数量，提高质量


def yandex_search_news(item_name):
    """
    使用Yandex搜索物品的近期新闻，简化版本确保有输出
    """
    now_beijing = get_beijing_time()

    # 更具体的搜索查询
    search_queries = [
        f"{item_name} 最新新闻 价格 市场动态",
        f"{item_name} 政策 法规 影响",
        f"{item_name} 供需 库存 产能",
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
            extraction_result = extract_meaningful_content(response.text)
            cleaned_content = clean_search_text(extraction_result["content"])

            # 提取新闻条目（简化版本）
            news_items = extract_news_items(cleaned_content)

            if news_items:
                all_news.extend(news_items)

        except Exception as e:
            logger.error(f"Yandex搜索失败: {str(e)}")
            continue

    # 去重
    unique_news = []
    seen_news = set()

    for news in all_news:
        if news not in seen_news:
            unique_news.append(news)
            seen_news.add(news)

    # 简化可信度评估
    credibility_stats = {
        "total_items": len(unique_news),
        "average_length": sum(len(item) for item in unique_news) / len(unique_news) if unique_news else 0
    }

    return {
        "item_name": item_name,
        "search_time": now_beijing.isoformat(),
        "市场动态": unique_news[:10],
        "source": "Yandex Search",
        "time_zone": "Asia/Shanghai (UTC+8)",
        "verification_metadata": {
            "timestamp_verified": now_beijing.isoformat(),
            "time_source": "system_time",
            "total_items_found": len(all_news),
            "unique_items": len(unique_news),
            "credibility_stats": credibility_stats
        }
    }


def duckduckgo_search_news(item_name):
    """使用DuckDuckGo搜索新闻"""
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        now_beijing = get_beijing_time()
        one_month_ago = (now_beijing - timedelta(days=30)).strftime("%Y年%m月%d日")

        # 更简单的查询
        query = f"{item_name} 最新市场动态 价格趋势 2024年 2025年"

        result = agent.run(query)

        # 简化处理：直接返回文本结果
        news_items = extract_news_items(result)

        # 提取影响因素
        factors = extract_and_classify_factors(news_items, item_name)

        return {
            "item_name": item_name,
            "search_time": now_beijing.isoformat(),
            "市场动态": news_items[:10],
            "factors": factors,
            "source": "DuckDuckGo Search",
            "time_zone": "Asia/Shanghai (UTC+8)"
        }

    except Exception as e:
        logger.error(f"DuckDuckGo搜索失败: {str(e)}")
        # 返回空结果而不是错误
        return {
            "item_name": item_name,
            "search_time": get_beijing_time().isoformat(),
            "市场动态": [],
            "factors": {
                "国际因素": 60.0,
                "市场需求": 20.0,
                "政策因素": 20.0
            },
            "source": "DuckDuckGo Search",
            "time_zone": "Asia/Shanghai (UTC+8)",
            "error": f"搜索失败: {str(e)}"
        }


def extract_and_classify_factors(news_items, item_name):
    """
    从新闻中提取和分类影响因素 - 简化版本确保有输出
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

    # 如果文本太短，使用默认值
    if len(news_text) < 30:
        logger.warning(f"新闻文本过短，使用默认影响因素分布")
        return {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 使用jieba提取关键词
    try:
        keywords = jieba.analyse.extract_tags(news_text, topK=50, withWeight=True, allowPOS=('n', 'vn', 'v'))
    except:
        # 如果分词失败，使用默认值
        return {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 分类影响因素
    factors = {}
    total_weight = 0

    for keyword, weight in keywords:
        # 检查关键词属于哪个影响因素类别
        matched = False
        for factor_type, keywords_list in FACTOR_KEYWORDS.items():
            if any(k in keyword for k in keywords_list):
                if factor_type in factors:
                    factors[factor_type] += weight * 10  # 降低权重系数
                else:
                    factors[factor_type] = weight * 10
                total_weight += weight * 10
                matched = True
                break

        # 如果未匹配到任何类别，分配到国际因素
        if not matched:
            if "国际因素" in factors:
                factors["国际因素"] += weight * 5
            else:
                factors["国际因素"] = weight * 5
            total_weight += weight * 5

    # 确保三个因素都存在
    for factor in ["政策因素", "市场需求", "国际因素"]:
        if factor not in factors:
            factors[factor] = 5.0  # 降低默认权重
            total_weight += 5.0

    # 归一化处理，使总和为100
    if total_weight > 0:
        factors = {k: round(v / total_weight * 100, 1) for k, v in factors.items()}

    # 按照6:2:2的比例关系调整权重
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

        # 使用加权平均：实际分析占50%，目标比例占50%（降低实际分析权重）
        adjusted_factors = {}
        for factor in factors.keys():
            actual_ratio = actual_ratios.get(factor, 0)
            target_ratio = target_ratios.get(factor, 0)
            # 加权平均：实际分析占50%，目标比例占50%
            adjusted_ratio = 0.5 * actual_ratio + 0.5 * target_ratio
            adjusted_factors[factor] = round(adjusted_ratio * 100, 1)

        factors = adjusted_factors

    logger.info(f"提取的影响因素: {factors}")
    return factors


def analyze_news_with_ai(item_name, news_data):
    """
    使用AI进行全面分析：简化版本确保有输出
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 准备分析查询
        current_time = get_beijing_time().strftime('%Y年%m月%d日 %H:%M')

        # 构建更简单的查询
        query = f"""
        请对{item_name}进行市场分析，包括：
        1. 当前市场动态
        2. 价格影响因素
        3. 采购建议
        4. 市场展望

        请基于实际信息进行分析，避免编造。
        """

        # 执行分析
        result = agent.run(query)
        return result

    except Exception as e:
        logger.error(f"AI分析失败: {e}")
        return f"AI分析暂时不可用: {e}"


def parse_ai_analysis(analysis_text):
    """
    解析AI分析结果，提取结构化信息 - 简化版本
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
        "时效性检查": "基于北京时间分析",
        "可信度评估": "AI生成内容"
    }

    try:
        # 简单分割文本
        lines = analysis_text.split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 简单关键词匹配
            if '动态' in line or '新闻' in line:
                structured_result["市场动态"].append(line)
            elif '政策' in line:
                structured_result["价格因素分析"]["政策因素"] = line
            elif '需求' in line or '市场' in line:
                structured_result["价格因素分析"]["市场需求"] = line
            elif '国际' in line or '全球' in line:
                structured_result["价格因素分析"]["国际因素"] = line
            elif '建议' in line:
                structured_result["采购建议"].append(line)
            elif '风险' in line:
                structured_result["风险提示"].append(line)
            elif '展望' in line or '预测' in line:
                structured_result["市场展望"] = line

    except Exception as e:
        logger.error(f"解析AI分析结果失败: {e}")

    return structured_result


def merge_news_results(result1, result2):
    """
    合并两个新闻搜索结果 - 简化版本
    """
    # 合并市场动态信息
    news1 = result1.get('市场动态', [])
    news2 = result2.get('市场动态', [])

    # 去重
    merged_news = []
    seen_news = set()

    for news in news1 + news2:
        if news not in seen_news:
            merged_news.append(news)
            seen_news.add(news)

    # 合并影响因素
    factors1 = result1.get('factors', {})
    factors2 = result2.get('factors', {})

    # 简单平均合并
    merged_factors = {}
    all_factors = set(list(factors1.keys()) + list(factors2.keys()))

    for factor in all_factors:
        value1 = factors1.get(factor, 0)
        value2 = factors2.get(factor, 0)
        # 简单平均
        merged_factors[factor] = round((value1 + value2) / 2, 1) if value1 and value2 else value1 or value2

    # 构建合并后的结果
    merged_result = {
        "item_name": result1.get('item_name') or result2.get('item_name'),
        "search_time": get_beijing_time().isoformat(),
        "市场动态": merged_news[:15],
        "factors": merged_factors,
        "source": "Multiple Sources",
        "time_zone": "Asia/Shanghai (UTC+8)"
    }

    return merged_result


def generate_factor_chart(factors, item_name):
    """
    生成影响因素饼图 - 简化版本确保有输出
    """
    if not factors:
        # 使用默认值
        factors = {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 数据验证和清理
    valid_factors = {}
    for factor, value in factors.items():
        try:
            num_value = float(value)
            if num_value > 0:
                valid_factors[factor] = num_value
        except (ValueError, TypeError):
            continue

    # 如果没有有效数据，使用默认值
    if not valid_factors:
        valid_factors = {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }

    # 确保三个因素都存在
    for factor in ["政策因素", "市场需求", "国际因素"]:
        if factor not in valid_factors:
            if factor == "国际因素":
                valid_factors[factor] = 60.0
            elif factor == "市场需求":
                valid_factors[factor] = 20.0
            else:
                valid_factors[factor] = 20.0

    # 确保总和为100
    total = sum(valid_factors.values())
    if total <= 0:
        valid_factors = {
            "国际因素": 60.0,
            "市场需求": 20.0,
            "政策因素": 20.0
        }
        total = 100.0
    else:
        # 归一化
        valid_factors = {k: v / total * 100 for k, v in valid_factors.items()}

    # 创建图形
    fig, ax = plt.subplots(figsize=(10, 8))

    # 准备数据
    labels = list(valid_factors.keys())
    sizes = [float(valid_factors.get(label, 0)) for label in labels]

    # 使用简单颜色
    colors = ['#ff9999', '#66b3ff', '#99ff99']

    # 绘制饼图
    wedges, texts, autotexts = ax.pie(
        sizes,
        labels=labels,
        colors=colors,
        autopct='%1.1f%%',
        startangle=90
    )

    # 美化文本
    for autotext in autotexts:
        autotext.set_color('white')
        autotext.set_fontweight('bold')

    # 添加标题
    current_time = get_beijing_time().strftime('%Y年%m月%d日')
    ax.set_title(f'{item_name}价格影响因素分析', fontsize=16)

    # 确保饼图是圆的
    ax.axis('equal')

    # 清理文件名
    safe_item_name = re.sub(r'[<>:"/\\|?*]', '_', item_name)
    safe_item_name = safe_item_name.replace('.', '_')

    # 生成文件名
    filename = f"{safe_item_name}_{uuid.uuid4().hex}.png"
    filepath = os.path.join(IMAGE_DIR, filename)

    try:
        # 保存图片
        plt.savefig(filepath, format='png', dpi=150, bbox_inches='tight',
                    facecolor='white', edgecolor='none')
        plt.close(fig)
        logger.info(f"生成饼图成功: {filename}")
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
    """主搜索函数 - 简化版本确保有输出"""
    try:
        # 首先尝试使用Yandex搜索
        yandex_result = yandex_search_news(item_name)

        # 如果Yandex搜索结果不好，使用DuckDuckGo搜索
        if not yandex_result.get('市场动态') or len(yandex_result.get('市场动态', [])) < 3:
            duckduckgo_result = duckduckgo_search_news(item_name)
            result = merge_news_results(yandex_result, duckduckgo_result)
        else:
            result = yandex_result

        # 提取和分类影响因素
        meaningful_news = result.get('市场动态', [])
        if meaningful_news:
            factors = extract_and_classify_factors(meaningful_news, item_name)
            result['factors'] = factors

            try:
                image_filename = generate_factor_chart(factors, item_name)
                if image_filename:
                    result["chart_url"] = f"/images/{image_filename}"
            except Exception as e:
                logger.error(f"生成饼图失败: {e}")

        # 使用AI分析
        if meaningful_news or result.get('factors'):
            ai_analysis = analyze_news_with_ai(item_name, result)
            if ai_analysis:
                result["ai_analysis"] = ai_analysis
                structured_analysis = parse_ai_analysis(ai_analysis)
                result["structured_analysis"] = structured_analysis

        return result

    except Exception as e:
        logger.error(f"搜索失败: {e}")
        # 返回基本结果
        return {
            "item_name": item_name,
            "search_time": get_beijing_time().isoformat(),
            "市场动态": [f"搜索过程中出现错误: {e}"],
            "factors": {
                "国际因素": 60.0,
                "市场需求": 20.0,
                "政策因素": 20.0
            },
            "source": "Error",
            "time_zone": "Asia/Shanghai (UTC+8)",
            "error": str(e)
        }

