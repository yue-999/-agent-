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
import colorsys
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

# 常见影响因素关键词
FACTOR_KEYWORDS = {
    "供需关系": ["供应", "需求", "库存", "产能", "产量", "消费", "供需", "短缺", "过剩"],
    "政策因素": ["政策", "法规", "关税", "出口", "进口", "限产", "环保", "调控", "补贴"],
    "原材料价格": ["原材料", "成本", "铁矿石", "煤炭", "石油", "能源", "电价", "运费"],
    "国际市场": ["国际", "全球", "美元", "汇率", "外贸", "进出口", "海外", "外围市场"],
    "季节性因素": ["季节", "天气", "气候", "旺季", "淡季", "节假日", "春节", "冬季", "夏季"],
    "宏观经济": ["经济", "GDP", "通胀", "通缩", "货币政策", "财政政策", "利率", "CPI", "PPI"],
    "行业动态": ["行业", "企业", "公司", "开工率", "停产", "检修", "扩建", "并购", "合作"],
    "地缘政治": ["战争", "冲突", "制裁", "贸易战", "政治", "局势", "危机", "动荡"],
    "技术因素": ["技术", "创新", "工艺", "自动化", "效率", "升级", "改造"],
    "市场情绪": ["预期", "信心", "恐慌", "乐观", "悲观", "投机", "炒作", "市场情绪"]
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
        logger.info(f"使用字体: {font_prop.get_name()}")
    else:
        logger.warning("未找到中文字体，将使用英文显示")
        # 如果没有中文字体，使用英文标签
        FACTOR_KEYWORDS = {
            "Supply-Demand": ["供应", "需求", "库存", "产能", "产量", "消费", "供需", "短缺", "过剩"],
            "Policy": ["政策", "法规", "关税", "出口", "进口", "限产", "环保", "调控", "补贴"],
            "Raw Material": ["原材料", "成本", "铁矿石", "煤炭", "石油", "能源", "电价", "运费"],
            "International": ["国际", "全球", "美元", "汇率", "外贸", "进出口", "海外", "外围市场"],
            "Seasonal": ["季节", "天气", "气候", "旺季", "淡季", "节假日", "春节", "冬季", "夏季"],
            "Macroeconomic": ["经济", "GDP", "通胀", "通缩", "货币政策", "财政政策", "利率", "CPI", "PPI"],
            "Industry": ["行业", "企业", "公司", "开工率", "停产", "检修", "扩建", "并购", "合作"],
            "Geopolitical": ["战争", "冲突", "制裁", "贸易战", "政治", "局势", "危机", "动荡"],
            "Technical": ["技术", "创新", "工艺", "自动化", "效率", "升级", "改造"],
            "Market Sentiment": ["预期", "信心", "恐慌", "乐观", "悲观", "投机", "炒作", "市场情绪"]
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

        【近期新闻摘要】（基于北京时间）
        - 新闻1: [简要摘要] [日期/来源] [时效性说明]
        - 新闻2: [简要摘要] [日期/来源] [时效性说明]
        - 新闻3: [简要摘要] [日期/来源] [时效性说明]

        【价格影响因素分析】
        1. 供需关系: [详细分析]
        2. 成本因素: [详细分析]
        3. 政策影响: [详细分析]
        4. 市场情绪: [详细分析]

        【市场动态与国家政策】
        - 国家政策: [最新政策法规]
        - 行业标准: [新标准实施]
        - 环保要求: [环保政策影响]
        - 贸易政策: [进出口状况]

        【采购策略建议】
        - 时机建议: [采购时机评估]
        - 价格预期: [未来价格走势]
        - 风险提示: [市场风险]
        - 备选方案: [替代品建议]

        【综合评估】
        [整体评估和趋势预测]

        5. 优先选择权威来源的信息
        6. 确保所有新闻都是最近一个月内的
        7. 提供具体的数据和事实支持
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
        if len(sentence) < 10:  # 太短的句子可能不完整
            continue

        # 过滤技术性内容
        if not is_meaningful_news(sentence):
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
            '价格', '成本', '采购', '分析', '预测', '建议'
        ]

        has_news_keyword = any(keyword in sentence for keyword in news_keywords)

        if has_date or has_news_keyword:
            meaningful_sentences.append(sentence)

    return meaningful_sentences[:20]  # 限制返回数量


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
        f"{item_name} 采购建议 市场分析"
    ]

    all_news = []

    for search_query in search_queries:
        yandex_url = f"https://yandex.com/search/?text={requests.utils.quote(search_query)}&lr=213"  # 213是俄罗斯，但返回中文结果较多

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
        # 简单的语义去重（基于前50个字符）
        content_key = news[:50]
        if content_key not in seen_content and is_recent_news(news) and is_meaningful_news(news):
            unique_news.append(news)
            seen_content.add(content_key)

    return {
        "item_name": item_name,
        "search_time": now_beijing.isoformat(),
        "news": unique_news[:15],  # 限制数量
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

        query = f"""
        请搜索{item_name}的2025年最新信息：
        1. 最新新闻和市场动态
        2. 价格影响因素
        3. 国家政策变化
        4. 采购建议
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

    # 提取影响因素
    factors = extract_and_classify_factors(news_items, item_name)

    return {
        "item_name": item_name,
        "search_time": get_beijing_time().isoformat(),
        "news": news_items,
        "factors": factors,
        "source": "Search Engine",
        "time_zone": "Asia/Shanghai (UTC+8)"
    }


def extract_and_classify_factors(news_items, item_name):
    """
    从新闻中提取和分类影响因素
    """
    # 合并所有新闻文本
    news_text = " ".join(news_items)

    # 使用jieba提取关键词
    keywords = jieba.analyse.extract_tags(news_text, topK=50, withWeight=True)

    # 分类影响因素
    factors = {}
    for keyword, weight in keywords:
        # 检查关键词属于哪个影响因素类别
        for factor_type, keywords_list in FACTOR_KEYWORDS.items():
            if any(k in keyword for k in keywords_list):
                if factor_type in factors:
                    factors[factor_type] += weight * 10  # 加权
                else:
                    factors[factor_type] = weight * 10
                break

    # 如果没有找到影响因素，使用默认分类
    if not factors:
        factors = {
            "供需关系": 5,
            "政策因素": 4,
            "原材料价格": 3,
            "国际市场": 3,
            "其他因素": 2
        }

    # 归一化处理，使总和为100
    total = sum(factors.values())
    if total > 0:
        factors = {k: round(v / total * 100, 1) for k, v in factors.items()}

    return factors


def analyze_news_with_ai(item_name, news_data):
    """
    使用AI进行全面分析：新闻、价格因素、政策动态、采购建议
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 准备全面的分析查询
        current_time = get_beijing_time().strftime('%Y年%m月%d日 %H:%M')

        query = f"""
        请基于搜索到的信息对{item_name}进行全面的专业市场分析（基于北京时间{current_time}）：

        搜索到的相关信息: 
        - 新闻: {news_data.get('news', [])[:10]}
        - 影响因素: {news_data.get('factors', {})}

        请提供以下四个方面的详细分析，并特别注意：

        时效性要求：
        - 只分析2025年或最近一个月内的信息
        - 明确标注每条信息的时间
        - 如果发现过时信息（2024年或更早），请明确指出并忽略

        1. 【近期新闻摘要】（基于北京时间）
           - 提取最重要的3-5条新闻，注明具体时间
           - 分析新闻对市场的实际影响
           - 标注每条新闻的时效性

        2. 【价格影响因素分析】
           - 供需关系分析（供应、需求、库存状况）
           - 成本因素（原材料、生产成本、运输成本）
           - 政策影响因素
           - 市场情绪和预期

        3. 【市场动态与国家政策】
           - 最新的国家政策法规（2025年）
           - 行业标准和环保要求变化
           - 贸易政策和进出口状况
           - 产业发展规划和支持政策

        4. 【采购策略建议】
           - 当前采购时机评估（立即采购/观望/等待）
           - 价格走势预测（短期1-3个月，中期3-6个月）
           - 风险提示和应对措施
           - 备选方案和供应商建议
           - 具体的谈判和签约建议

        重要提醒：
        - 基于真实搜索信息，不编造数据
        - 重点关注2025年最新信息
        - 对过时信息要明确标注并谨慎使用
        - 提供具体的数字和事实支持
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
        "news_summary": [],
        "price_factors": [],
        "policy_analysis": [],
        "procurement_advice": [],
        "risk_warnings": [],
        "market_outlook": "",
        "timeliness_check": "基于北京时间的最新分析"
    }

    try:
        # 解析新闻摘要
        if "【近期新闻摘要】" in analysis_text:
            news_section = analysis_text.split("【近期新闻摘要】")[1].split("【")[0]
            news_items = re.findall(r'[•\-]\s*(.*?)(?=\n|$)', news_section)
            structured_result["news_summary"] = [item.strip() for item in news_items if item.strip()]

        # 解析价格因素
        if "【价格影响因素分析】" in analysis_text:
            factors_section = analysis_text.split("【价格影响因素分析】")[1].split("【")[0]
            # 提取关键因素
            for factor in ["供需关系", "成本因素", "政策影响", "市场情绪"]:
                if factor in factors_section:
                    structured_result["price_factors"].append(factor)

        # 解析政策分析
        if "【市场动态与国家政策】" in analysis_text:
            policy_section = analysis_text.split("【市场动态与国家政策】")[1].split("【")[0]
            policy_items = re.findall(r'[•\-]\s*(.*?)(?=\n|$)', policy_section)
            structured_result["policy_analysis"] = [item.strip() for item in policy_items if item.strip()]

        # 解析采购建议
        if "【采购策略建议】" in analysis_text:
            advice_section = analysis_text.split("【采购策略建议】")[1].split("【")[0]
            advice_items = re.findall(r'[•\-]\s*(.*?)(?=\n|$)', advice_section)
            structured_result["procurement_advice"] = [item.strip() for item in advice_items if item.strip()]

        # 提取风险提示
        if "风险提示" in analysis_text:
            risk_section = analysis_text.split("风险提示")[1].split("\n\n")[0]
            risk_items = re.findall(r'[•\-]\s*(.*?)(?=\n|$)', risk_section)
            structured_result["risk_warnings"] = [item.strip() for item in risk_items if item.strip()]

        # 提取市场展望
        if "【综合评估】" in analysis_text:
            outlook_section = analysis_text.split("【综合评估】")[1]
            structured_result["market_outlook"] = outlook_section[:500]  # 限制长度

        # 检查时效性说明
        if "2025" in analysis_text or "最新" in analysis_text or "近期" in analysis_text:
            structured_result["timeliness_check"] = "包含2025年最新信息"
        elif "2024" in analysis_text:
            structured_result["timeliness_check"] = "注意：包含2024年信息，请谨慎参考"

    except Exception as e:
        logger.error(f"解析AI分析结果失败: {e}")

    return structured_result


def merge_news_results(result1, result2):
    """
    合并两个新闻搜索结果
    """
    # 如果第一个结果没有新闻信息，直接返回第二个结果
    if not result1.get('news'):
        return result2

    # 如果第二个结果没有新闻信息，直接返回第一个结果
    if not result2.get('news'):
        return result1

    # 合并新闻信息
    news1 = result1.get('news', [])
    news2 = result2.get('news', [])

    # 去重并过滤时效性
    merged_news = []
    seen_news = set()

    for news in news1 + news2:
        if news not in seen_news and is_recent_news(news) and is_meaningful_news(news):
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
        "news": merged_news[:20],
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
    生成影响因素饼图并保存为文件，返回文件名
    """
    if not factors:
        return None

    # 创建新的图形对象
    fig, ax = plt.subplots(figsize=(12, 9))

    # 准备数据
    labels = list(factors.keys())
    sizes = list(factors.values())

    # 设置颜色
    num_colors = len(labels)
    colors = []
    for i in range(num_colors):
        hue = i / max(num_colors, 1)
        saturation = 0.7 + 0.3 * (i % 2)
        value = 0.8 + 0.2 * ((i // 2) % 2)
        r, g, b = colorsys.hsv_to_rgb(hue, saturation, value)
        colors.append((r, g, b))

    # 绘制饼图
    wedges, texts, autotexts = ax.pie(
        sizes,
        labels=labels,
        colors=colors,
        autopct='%1.1f%%',
        startangle=90,
        shadow=True,
        textprops={'fontsize': 10}
    )

    # 美化百分比文本
    for autotext in autotexts:
        autotext.set_color('white')
        autotext.set_fontweight('bold')
        autotext.set_fontsize(9)

    # 添加标题
    current_time = get_beijing_time().strftime('%Y年%m月%d日')
    ax.set_title(f'{item_name}价格影响因素分析\n(基于{current_time}数据)', fontsize=16, fontweight='bold', pad=20)

    # 添加图例
    legend_labels = [f"{k}: {v}%" for k, v in factors.items()]
    ax.legend(
        wedges,
        legend_labels,
        title="影响因素",
        loc="center left",
        bbox_to_anchor=(1, 0, 0.5, 1),
        fontsize=10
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

    # 保存图片
    plt.savefig(filepath, format='png', dpi=120, bbox_inches='tight')
    plt.close(fig)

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
    meaningful_news_count = len([n for n in yandex_result.get('news', []) if is_meaningful_news(n)])
    if not yandex_result.get('news') or meaningful_news_count < 3:
        duckduckgo_result = duckduckgo_search_news(item_name)
        yandex_result = merge_news_results(yandex_result, duckduckgo_result)

    # 提取和分类影响因素
    meaningful_news = [n for n in yandex_result.get('news', []) if is_meaningful_news(n)]
    if meaningful_news:
        factors = extract_and_classify_factors(meaningful_news, item_name)
        yandex_result['factors'] = factors

        image_filename = generate_factor_chart(factors, item_name)
        if image_filename:
            yandex_result["chart_url"] = f"/images/{image_filename}"

    # 使用AI分析
    if meaningful_news or yandex_result.get('factors'):
        ai_analysis = analyze_news_with_ai(item_name, yandex_result)
        if ai_analysis:
            yandex_result["ai_analysis"] = ai_analysis
            structured_analysis = parse_ai_analysis(ai_analysis)
            yandex_result["structured_analysis"] = structured_analysis

    return yandex_result