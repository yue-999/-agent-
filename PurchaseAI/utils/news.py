# 修改后的代码：减少numpy依赖

import os
import re
import requests
import matplotlib
import warnings
import json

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
import colorsys  # 替代numpy的颜色生成功能

# 抑制LangChain弃用警告
warnings.filterwarnings('ignore', category=DeprecationWarning, module='langchain.*')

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

    # 强化系统消息，用于新闻和影响因素分析
    system_message = SystemMessage(
        content="""你是一个专业的工业品市场分析助手。请使用网络搜索工具查找用户提供的工业品近期新闻和市场影响因素。

        重要规则：
        1. 必须基于真实搜索到的信息返回结果，绝对不能编造或虚构任何信息
        2. 优先搜索最近一个月内的最新信息
        3. 如果搜索后没有找到相关信息，请直接返回"没有找到相关信息"，不要尝试猜测或编造
        4. 如果找到相关信息，请按照以下格式提供分析：

        【近期新闻摘要】
        - 新闻1: [简要摘要] [日期]
        - 新闻2: [简要摘要] [日期]
        - 新闻3: [简要摘要] [日期]
        - ...

        【影响因素分析】
        1. [因素1]: [详细说明]
        2. [因素2]: [详细说明]
        3. [因素3]: [详细说明]

        【综合评估】
        [对物品市场的整体评估和预测]

        5. 优先选择有权威来源的信息
        6. 特别关注政策变化、供需关系、国际市场等影响因素
        7. 确保所有新闻都是最近一个月内的
        """
    )

    # 初始化Agent
    agent = initialize_agent(
        tools=tools,
        llm=llm,
        agent=AgentType.OPENAI_FUNCTIONS,
        verbose=False,
        agent_kwargs={
            "system_message": system_message,
        },
        handle_parsing_errors=True,
        max_iterations=5,
        early_stopping_method="generate",
    )

    return agent


def search_item_news(item_name):
    """
    使用多种搜索方式获取物品新闻和影响因素信息
    """
    # 首先尝试使用Yandex搜索
    yandex_result = yandex_search_news(item_name)

    # 如果Yandex搜索没有获得足够信息，使用DuckDuckGo搜索
    if not yandex_result.get('news') or not yandex_result.get('factors'):
        duckduckgo_result = duckduckgo_search_news(item_name)
        # 合并结果
        yandex_result = merge_news_results(yandex_result, duckduckgo_result)

    # 提取和分类影响因素
    if yandex_result.get('news'):
        factors = extract_and_classify_factors(yandex_result['news'], item_name)
        yandex_result['factors'] = factors

        # 生成影响因素饼图并保存为文件
        image_filename = generate_factor_chart(factors, item_name)
        if image_filename:
            yandex_result["chart_url"] = f"/images/{image_filename}"

    # 使用AI分析新闻和影响因素
    if yandex_result.get('news'):
        ai_analysis = analyze_news_with_ai(item_name, yandex_result)
        if ai_analysis:
            yandex_result["ai_analysis"] = ai_analysis

    # 确保返回标准的JSON格式
    try:
        # 将Python字典转换为JSON字符串，确保使用双引号
        json_result = json.dumps(yandex_result, ensure_ascii=False, indent=2)
        return json_result
    except Exception as e:
        logger.error(f"JSON转换失败: {str(e)}")
        # 如果JSON转换失败，返回基本的错误信息
        error_result = {
            "error": f"数据格式化失败: {str(e)}",
            "search_time": datetime.now().isoformat(),
            "item_name": item_name
        }
        return json.dumps(error_result, ensure_ascii=False)


def yandex_search_news(item_name):
    """
    使用Yandex搜索物品的近期新闻和影响因素
    """
    # 计算一个月前的日期
    one_month_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")

    # 针对工业品优化搜索查询，专门搜索最近一个月内的信息
    search_query = f"{item_name} 新闻 最新 近期 市场动态 价格变化 影响因素 {one_month_ago}..{today}"

    yandex_url = f"https://yandex.com/search/?text={requests.utils.quote(search_query)}"

    try:
        # 设置请求头，模拟浏览器访问
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        # 发送GET请求
        response = requests.get(yandex_url, headers=headers, timeout=15)
        response.raise_for_status()

        # 解析HTML内容
        soup = BeautifulSoup(response.text, 'html.parser')

        # 提取搜索结果文本
        search_result = soup.get_text()

        # 解析搜索结果，提取新闻和影响因素
        news_info = parse_news_results(search_result, item_name)

        return news_info

    except Exception as e:
        logger.error(f"Yandex搜索失败: {str(e)}")
        error_result = {
            "error": f"Yandex搜索失败: {str(e)}",
            "search_time": datetime.now().isoformat(),
            "item_name": item_name,
            "search_url": yandex_url
        }
        return error_result


def duckduckgo_search_news(item_name):
    """
    使用DuckDuckGo搜索物品新闻和影响因素
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 计算一个月前的日期
        one_month_ago = (datetime.now() - timedelta(days=30)).strftime("%Y年%m月%d日")

        # 构造查询，明确要求最近一个月的信息
        query = f"{item_name} 最新新闻 市场动态 价格变化 影响因素 {one_month_ago}以来"

        # 执行搜索
        result = agent.invoke(query)
        
        # 将结果转换为字符串，确保parse_news_results能正确处理
        if isinstance(result, dict):
            # 如果结果是字典，尝试提取output字段
            result_text = result.get('output', str(result))
        elif isinstance(result, str):
            result_text = result
        else:
            # 其他类型转换为字符串
            result_text = str(result)

        # 解析结果
        news_info = parse_news_results(result_text, item_name)

        return news_info

    except Exception as e:
        logger.error(f"DuckDuckGo搜索失败: {str(e)}")
        error_result = {
            "error": f"DuckDuckGo搜索失败: {str(e)}",
            "search_time": datetime.now().isoformat(),
            "item_name": item_name
        }
        return error_result


def analyze_news_with_ai(item_name, news_data):
    """
    使用AI分析新闻和影响因素
    """
    global agent
    if agent is None:
        agent = setup_agent()

    try:
        # 准备分析查询
        query = f"""
        请基于以下搜索到的信息对{item_name}进行专业的市场分析：

        找到的相关新闻: {news_data.get('news', [])}
        提取的影响因素: {news_data.get('factors', {})}

        请提供专业的分析，包括：
        1. 最近一个月内的重要新闻摘要（请特别关注新闻的时效性）
        2. 主要影响因素分析（分点说明）
        3. 市场趋势预测
        4. 投资或采购建议

        注意：请确保分析与提供的信息一致，不要编造数据。特别关注新闻的时效性，只分析最近一个月内的信息。
        """

        # 执行分析
        result = agent.invoke(query)
        return result

    except Exception as e:
        logger.error(f"AI分析失败: {e}")
        return None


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
    merged_news = list(set(news1 + news2))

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
        "search_time": datetime.now().isoformat(),
        "news": merged_news[:15],  # 最多保留15条新闻
        "factors": merged_factors,
        "source": "Yandex & DuckDuckGo Search"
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
        "search_time": datetime.now().isoformat(),
        "news": news_items,
        "factors": factors,
        "source": "Search Engine"
    }


def extract_news_items(text):
    """
    从文本中提取新闻条目，特别关注包含日期的新闻
    """
    # 分割文本为句子
    sentences = re.split(r'[.!?。！？]', text)

    # 新闻相关关键词
    news_keywords = [
        '报道', '新闻', '消息', '表示', '指出', '称', '发布', '宣布',
        '计划', '项目', '建设', '投产', '开工', '竣工', '签约', '合作',
        '政策', '法规', '标准', '通知', '意见', '办法', '条例',
        '上涨', '下跌', '增长', '下降', '增加', '减少', '突破', '创新',
        '市场', '需求', '供应', '库存', '产能', '产量', '进口', '出口',
    ]

    # 日期模式，用于识别包含日期的句子
    date_patterns = [
        r'\d{1,2}月\d{1,2}日',  # 9月22日
        r'\d{4}年\d{1,2}月\d{1,2}日',  # 2025年9月22日
        r'\d{4}-\d{1,2}-\d{1,2}',  # 2025-09-22
        r'\d{1,2}/\d{1,2}/\d{4}',  # 9/22/2025
        r'昨天', r'今日', r'近日', r'近期', r'本月'
    ]

    # 过滤出包含新闻关键词的句子，优先选择包含日期的句子
    news_sentences = []
    date_sentences = []

    for sentence in sentences:
        # 过滤掉过短或无效的句子
        if len(sentence.strip()) > 15 and not sentence.strip().isdigit():
            # 检查是否包含日期模式
            has_date = any(re.search(pattern, sentence) for pattern in date_patterns)

            # 检查是否包含新闻关键词
            has_news_keyword = any(keyword in sentence for keyword in news_keywords)

            if has_date and has_news_keyword:
                date_sentences.append(sentence.strip())
            elif has_news_keyword:
                news_sentences.append(sentence.strip())

    # 优先返回包含日期的新闻，然后是不含日期的新闻
    result = date_sentences + news_sentences

    return result[:20]  # 最多返回20条新闻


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

    # 设置颜色 - 使用替代方案而不是numpy
    num_colors = len(labels)
    colors = []
    for i in range(num_colors):
        # 使用HSV颜色空间生成不同的颜色
        hue = i / max(num_colors, 1)  # 避免除以零
        saturation = 0.7 + 0.3 * (i % 2)  # 交替使用高饱和度和低饱和度
        value = 0.8 + 0.2 * ((i // 2) % 2)  # 交替使用高亮度和低亮度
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
    ax.set_title(f'{item_name}价格影响因素分析\n(基于最近一个月数据)', fontsize=16, fontweight='bold', pad=20)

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
    safe_item_name = re.sub(r'[<>:"/\\|?*]', '_', item_name)  # 替换所有非法字符为下划线
    safe_item_name = safe_item_name.replace('.', '_')  # 替换点号为下划线

    # 生成唯一文件名
    filename = f"{safe_item_name}_{uuid.uuid4().hex}.png"
    filepath = os.path.join(IMAGE_DIR, filename)

    # 保存图片
    plt.savefig(filepath, format='png', dpi=120, bbox_inches='tight')
    plt.close(fig)  # 明确关闭图形

    # 清理旧图片（最多保留20张）
    cleanup_old_images()

    return filename


def cleanup_old_images():
    """
    清理旧图片，只保留最近的20张
    """
    with image_lock:
        try:
            # 获取所有图片文件
            images = [os.path.join(IMAGE_DIR, f) for f in os.listdir(IMAGE_DIR)
                      if os.path.isfile(os.path.join(IMAGE_DIR, f)) and f.endswith('.png')]

            # 按修改时间排序
            images.sort(key=lambda x: os.path.getmtime(x), reverse=True)

            # 删除超过20张的旧图片
            if len(images) > 20:
                for old_image in images[20:]:
                    try:
                        os.remove(old_image)
                    except Exception as e:
                        logger.error(f"删除旧图片失败: {e}")
        except Exception as e:
            logger.error(f"清理图片时出错: {e}")