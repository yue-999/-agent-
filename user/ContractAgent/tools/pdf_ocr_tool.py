"""
PDF/DOCX文本提取与合同风险评估工具
基于知识库进行风险标注，返回结构化风险信息
"""

import os
import re
import json
import logging
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
import difflib
from collections import defaultdict
import html

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 导入我们完善的知识库
try:
    from user.ContractAgent.konwledge.contractRiskRules import ContractRiskRules
    KNOWLEDGE_BASE_AVAILABLE = True
    logger.info("[系统] 合同风险知识库可用")
except ImportError as e:
    try:
        from konwledge.contractRiskRules  import ContractRiskRules
        KNOWLEDGE_BASE_AVAILABLE = True
        logger.info("[系统] 合同风险知识库可用")
    except ImportError as e2:
        KNOWLEDGE_BASE_AVAILABLE = False
        logger.warning(f"[警告] 合同风险知识库不可用: {e2}")

# PDF文本提取相关导入
try:
    import pdfplumber

    PDFPLUMBER_AVAILABLE = True
    logger.info("[系统] pdfplumber可用")
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.warning("[警告] pdfplumber不可用，请安装: pip install pdfplumber")

try:
    import fitz  # PyMuPDF

    PYMUPDF_AVAILABLE = True
    logger.info("[系统] PyMuPDF可用")
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("[警告] PyMuPDF不可用，请安装: pip install PyMuPDF")

try:
    from pdfminer.high_level import extract_text_to_fp
    from pdfminer.layout import LAParams
    from io import StringIO

    PDFMINER_AVAILABLE = True
    logger.info("[系统] pdfminer.six可用")
except ImportError:
    PDFMINER_AVAILABLE = False
    logger.warning("[警告] pdfminer.six不可用，请安装: pip install pdfminer.six")

# 检查 python-docx 可用性
try:
    from docx import Document
    DOCX_AVAILABLE = True
    logger.info("[系统] python-docx可用")
except ImportError:
    DOCX_AVAILABLE = False
    logger.warning("[警告] python-docx不可用，请安装: pip install python-docx")


@dataclass
class RiskItem:
    """风险项数据结构"""
    page: int
    start: int
    end: int
    level: str
    desc: str
    text: str = ""
    rule_name: str = ""
    keywords: List[str] = None
    case: str = ""
    suggestions: List[str] = None
    risk_level: str = ""
    source: str = ""

    def to_dict(self) -> Dict:
        """转换为字典格式"""
        return {
            "page": self.page,
            "start": self.start,
            "end": self.end,
            "level": self.level,
            "desc": self.desc,
            "text": self.text,
            "rule_name": self.rule_name,
            "keywords": self.keywords or [],
            "case": self.case,
            "suggestions": self.suggestions or [],
            "risk_level": self.risk_level,
            "source": self.source
        }


class ContractRiskKnowledgeBase:
    """合同风险知识库"""

    def __init__(self):
        if KNOWLEDGE_BASE_AVAILABLE:
            self.risk_rules = self._load_risk_rules_from_knowledge_base()
        else:
            self.risk_rules = self._load_fallback_risk_rules()
            logger.warning("[警告] 使用备用风险规则，建议安装完善的知识库")

    def _load_risk_rules_from_knowledge_base(self) -> Dict:
        """从完善的知识库加载风险规则"""
        try:
            all_rules = ContractRiskRules.get_all_rules()

            # 按风险等级组织规则
            risk_rules = {
                'high_risk': [],
                'medium_risk': [],
                'low_risk': []
            }

            for rule in all_rules:
                level = rule.get('level', 'low')
                if level == 'high':
                    risk_rules['high_risk'].append(rule)
                elif level == 'medium':
                    risk_rules['medium_risk'].append(rule)
                else:
                    risk_rules['low_risk'].append(rule)

            logger.info(f"[知识库] 成功加载 {len(all_rules)} 个风险规则")
            logger.info(f"[知识库] 高风险: {len(risk_rules['high_risk'])} 个")
            logger.info(f"[知识库] 中风险: {len(risk_rules['medium_risk'])} 个")
            logger.info(f"[知识库] 低风险: {len(risk_rules['low_risk'])} 个")

            return risk_rules

        except Exception as e:
            logger.error(f"[错误] 加载知识库失败: {e}")
            return self._load_fallback_risk_rules()

    def _load_fallback_risk_rules(self) -> Dict:
        """加载备用风险规则（原有硬编码规则）"""
        return {
            'high_risk': [
                {
                    'name': '质量条款空心化',
                    'patterns': [
                        r'符合.*国家标准',
                        r'符合.*行业标准',
                        r'质量.*标准.*未明确',
                        r'验收.*标准.*模糊',
                        r'技术.*指标.*未量化'
                    ],
                    'keywords': ['质量', '标准', '验收', '技术指标', '量化'],
                    'desc': '质量条款表述模糊，缺乏量化指标，易导致争议',
                    'score': 30
                },
                {
                    'name': '违约责任倒挂',
                    'patterns': [
                        r'违约金.*比例.*失衡',
                        r'赔偿.*比例.*不对等',
                        r'责任.*承担.*不公平',
                        r'违约.*赔偿.*差异.*大'
                    ],
                    'keywords': ['违约金', '赔偿', '责任', '追偿', '比例'],
                    'desc': '上下游违约金比例失衡，导致追偿不足',
                    'score': 40
                },
                {
                    'name': '预付款比例过高',
                    'patterns': [
                        r'预付款.*超过.*30%',
                        r'预付款.*比例.*过高',
                        r'未约定.*银行.*保函',
                        r'付款.*条件.*不合理'
                    ],
                    'keywords': ['预付款', '比例', '保函', '付款', '资金'],
                    'desc': '预付款比例过高，存在资金冻结风险',
                    'score': 30
                },
                {
                    'name': '不可抗力范围过窄',
                    'patterns': [
                        r'不可抗力.*仅.*地震.*战争',
                        r'不可抗力.*范围.*过窄',
                        r'未约定.*制裁.*断供',
                        r'未约定.*传染病.*疫情'
                    ],
                    'keywords': ['不可抗力', '制裁', '断供', '疫情', '传染病'],
                    'desc': '不可抗力条款范围过窄，未覆盖新型风险',
                    'score': 30
                },
                {
                    'name': '技术成果归属不明',
                    'patterns': [
                        r'技术.*成果.*归属.*未明确',
                        r'知识产权.*权属.*未约定',
                        r'模具.*权属.*不明',
                        r'技术.*保密.*未约定'
                    ],
                    'keywords': ['技术', '知识产权', '权属', '保密', '模具'],
                    'desc': '技术成果归属不明确，易导致知识产权纠纷',
                    'score': 30
                },
                {
                    'name': '环保连带责任',
                    'patterns': [
                        r'环保.*责任.*未明确',
                        r'供应商.*合规.*未约定',
                        r'二级.*供应商.*未审查',
                        r'ESG.*要求.*未明确'
                    ],
                    'keywords': ['环保', '合规', '供应商', 'ESG', '责任'],
                    'desc': '供应商环保合规问题可能导致连带责任',
                    'score': 35
                }
            ],
            'medium_risk': [
                {
                    'name': '管辖条款缺失',
                    'patterns': [
                        r'管辖.*条款.*缺失',
                        r'争议.*解决.*未明确',
                        r'法院.*管辖.*未约定',
                        r'仲裁.*条款.*未明确'
                    ],
                    'keywords': ['管辖', '争议', '法院', '仲裁', '解决'],
                    'desc': '争议解决条款不明确，影响执行效率',
                    'score': 20
                },
                {
                    'name': '验收与证据链漏洞',
                    'patterns': [
                        r'验收.*程序.*未明确',
                        r'封样.*留存.*未约定',
                        r'证据.*链.*不完整',
                        r'异议.*时效.*未明确'
                    ],
                    'keywords': ['验收', '封样', '证据', '异议', '时效'],
                    'desc': '验收程序和证据保全机制不完善',
                    'score': 25
                },
                {
                    'name': '价格波动无对冲',
                    'patterns': [
                        r'价格.*波动.*未约定',
                        r'调价.*机制.*缺失',
                        r'成本.*控制.*未明确',
                        r'市场.*价格.*未考虑'
                    ],
                    'keywords': ['价格', '波动', '调价', '成本', '市场'],
                    'desc': '缺乏价格波动应对机制',
                    'score': 20
                },
                {
                    'name': '中断应急机制缺失',
                    'patterns': [
                        r'未约定.*应急.*机制',
                        r'未约定.*备选.*方案',
                        r'断供.*处理.*未明确',
                        r'应急.*接管.*未约定'
                    ],
                    'keywords': ['应急', '断供', '备选', '接管', '机制'],
                    'desc': '缺乏供应链中断的应急处理机制',
                    'score': 25
                }
            ],
            'low_risk': [
                {
                    'name': '验收程序瑕疵',
                    'patterns': [
                        r'验收.*流程.*简单',
                        r'仅.*外观.*检查',
                        r'未.*抽检.*质量'
                    ],
                    'keywords': ['验收', '外观', '功能', '抽检', '检验', '质量'],
                    'desc': '验收流程简单（如仅外观检查），但产品非核心部件且非定制化',
                    'score': 10
                }
            ]
        }

    def get_all_rules(self) -> List[Dict]:
        """获取所有风险规则"""
        all_rules = []
        for level, rules in self.risk_rules.items():
            for rule in rules:
                rule['level'] = level
                all_rules.append(rule)
        return all_rules


class DocumentTextExtractor:
    """文档文本提取器（支持PDF和DOCX）"""

    def __init__(self):
        self.extractors = []

        if PDFPLUMBER_AVAILABLE:
            self.extractors.append(('pdfplumber', self._extract_with_pdfplumber))

        # if PYMUPDF_AVAILABLE:
        #     self.extractors.append(('pymupdf', self._extract_with_pymupdf))
        #
        # if PDFMINER_AVAILABLE:
        #     self.extractors.append(('pdfminer', self._extract_with_pdfminer))

    def extract_text(self, file_path: str) -> Dict:
        """
        提取文档文本（支持PDF和DOCX）

        Args:
            file_path: 文档文件路径

        Returns:
            Dict: 包含页面文本和元数据
        """
        result = {
            'success': False,
            'pages': [],
            'error': None
        }

        if not os.path.exists(file_path):
            result['error'] = f"文件不存在: {file_path}"
            return result

        # 根据文件扩展名选择提取方法
        file_ext = os.path.splitext(file_path)[1].lower()

        if file_ext == '.docx':
            return self._extract_docx(file_path)
        elif file_ext == '.pdf':
            return self._extract_pdf(file_path)
        else:
            result['error'] = f"不支持的文件格式: {file_ext}"
            return result

    def _extract_pdf(self, pdf_path: str) -> Dict:
        """提取PDF文本"""
        result = {
            'success': False,
            'pages': [],
            'error': None
        }

        for extractor_name, extractor_func in self.extractors:
            try:
                logger.info(f"尝试使用 {extractor_name} 提取文本")
                pages = extractor_func(pdf_path)

                if pages and any(len(page['text'].strip()) > 50 for page in pages):
                    result['pages'] = pages
                    result['success'] = True
                    logger.info(f"使用 {extractor_name} 成功提取文本，共{len(pages)}页")
                    break

            except Exception as e:
                logger.warning(f"{extractor_name} 提取失败: {e}")
                continue

        if not result['success']:
            result['error'] = "所有PDF提取方法都失败了"

        return result

    def _extract_docx(self, docx_path: str) -> Dict:
        """提取DOCX文本并尽量按“页”拆分

        说明：
        - DOCX 本身不存储最终分页结果（需要渲染引擎）。
        - 这里基于可检测的分页线索进行拆分：
          1) 段落的 pageBreakBefore（段前分页）
          2) 运行中的硬分页符 w:br[@w:type="page"]
          3) w:lastRenderedPageBreak（已渲染的分页标记）
          4) 段落上的节属性 sectPr（通常会导致分页）
        - 若未检测到分页线索，则退化为单页，保持与原实现兼容。
        """
        result = {
            'success': False,
            'pages': [],
            'error': None
        }

        if not DOCX_AVAILABLE:
            result['error'] = "python-docx不可用，请安装: pip install python-docx"
            return result

        try:
            doc = Document(docx_path)

            # WordprocessingML 命名空间
            WNS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

            pages_text: List[str] = []  # 每页的纯文本
            current_page_lines: List[str] = []  # 当前页的行（段落）集合

            def finalize_page():
                # 结束当前页，将其加入 pages_text
                nonlocal current_page_lines
                page_text = "\n".join([ln for ln in current_page_lines if (ln or '').strip() != ''])
                pages_text.append(page_text)
                current_page_lines = []

            def maybe_page_break_before_paragraph(paragraph) -> bool:
                # 1) 段前分页属性
                try:
                    pbf = getattr(paragraph.paragraph_format, 'page_break_before', None)
                    if bool(pbf):
                        return True
                except Exception:
                    pass
                # 2) 段落节属性（sectPr），通常也意味着分页
                try:
                    pPr = getattr(paragraph._p, 'pPr', None)
                    if pPr is not None and getattr(pPr, 'sectPr', None) is not None:
                        return True
                except Exception:
                    pass
                return False

            # 遍历段落，检测运行级分页符并拼接文本
            for para in doc.paragraphs:
                # 若该段前应分页，先结束上一页
                if maybe_page_break_before_paragraph(para) and current_page_lines:
                    finalize_page()

                # 累积当前段文本，遇到分页符即时换页
                para_buf_parts: List[str] = []

                try:
                    for run in para.runs:
                        # 逐个子节点处理，保持 w:t 与 w:br 的顺序
                        for child in run._element.iterchildren():  # type: ignore[attr-defined]
                            try:
                                localname = child.tag.rsplit('}', 1)[-1]
                            except Exception:
                                localname = ''

                            if localname == 't':  # 文本节点
                                txt = (getattr(child, 'text', None) or '')
                                para_buf_parts.append(txt)
                            elif localname == 'br':  # 软/硬换行，关注 type=page 的分页
                                br_type = child.get(f'{{{WNS}}}type')
                                if (br_type or '').lower() == 'page':
                                    # 先把分页前已收集的段内文本落到当前页
                                    para_text_before = ''.join(para_buf_parts).strip()
                                    if para_text_before:
                                        current_page_lines.append(para_text_before)
                                    para_buf_parts = []
                                    # 分页
                                    finalize_page()
                                else:
                                    # 普通换行，按段内空格处理；这里简单转为空格
                                    para_buf_parts.append('\n')
                            elif localname == 'lastRenderedPageBreak':
                                # Word 渲染得到的分页标记
                                para_text_before = ''.join(para_buf_parts).strip()
                                if para_text_before:
                                    current_page_lines.append(para_text_before)
                                para_buf_parts = []
                                finalize_page()
                            else:
                                # 其他内联节点忽略
                                pass
                except Exception:
                    # 无法细粒度遍历时回退到 para.text
                    if para.text:
                        para_buf_parts.append(para.text)

                # 段落结束，将剩余内容加入当前页
                para_text = ''.join(para_buf_parts).strip()
                if para_text:
                    current_page_lines.append(para_text)

            # 文档结束，收尾：若还有内容，封一页
            if current_page_lines:
                finalize_page()

            # 过滤掉完全空白的页（若有）
            pages_text = [p for p in pages_text if (p or '').strip() != '']

            if pages_text:
                result['pages'] = [{
                    'page': idx + 1,
                    'text': text,
                    'style': {'main_fonts': [], 'word_boxes_preview': []}
                } for idx, text in enumerate(pages_text)]
                result['success'] = True
                logger.info(f"成功提取DOCX文本并拆分页，共{len(pages_text)}页: {docx_path}")
            else:
                result['error'] = "DOCX文档为空或无法提取文本"

        except Exception as e:
            result['error'] = f"DOCX提取失败: {str(e)}"
            logger.error(f"DOCX提取失败: {e}")

        return result


    def _extract_page_style(self, page) -> Dict:
        """从 pdfplumber 的 page 中提取简易样式信息（字体使用与部分文字框预览）。"""
        style: Dict = {
            'main_fonts': [],
            'word_boxes_preview': []
        }
        # 统计字体与字号
        try:
            chars = getattr(page, 'chars', []) or []
            font_sizes: Dict[str, List[float]] = defaultdict(list)
            for ch in chars:
                try:
                    fname = ch.get('fontname') or ch.get('font') or 'unknown'
                    size_val = ch.get('size') if 'size' in ch else ch.get('fontsize')
                    size = float(size_val) if size_val is not None else 0.0
                    font_sizes[fname].append(size)
                except Exception:
                    continue
            fonts_summary = []
            for fname, sizes in font_sizes.items():
                cnt = len(sizes)
                avg = (sum(sizes) / cnt) if cnt else 0.0
                fonts_summary.append({'name': fname, 'count': cnt, 'avg_size': round(avg, 2)})
            fonts_summary.sort(key=lambda x: x['count'], reverse=True)
            style['main_fonts'] = fonts_summary[:5]
        except Exception:
            pass
        # 抽样单词框，便于前端定位预览
        try:
            words = page.extract_words(x_tolerance=1, y_tolerance=1, keep_blank_chars=False) or []
            preview = []
            for w in words[:15]:
                preview.append({
                    'text': w.get('text', ''),
                    'x0': float(w.get('x0', 0)),
                    'y0': float(w.get('top', w.get('y0', 0))),
                    'x1': float(w.get('x1', 0)),
                    'y1': float(w.get('bottom', w.get('y1', 0)))
                })
            style['word_boxes_preview'] = preview
        except Exception:
            pass
        return style

    def _extract_with_pdfplumber(self, pdf_path: str) -> List[Dict]:
        """使用pdfplumber提取文本（附带简单样式信息）"""
        pages = []

        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                if text:
                    style_info = self._extract_page_style(page)
                    pages.append({
                        'page': page_num,
                        'text': text,
                        'metadata': {
                            'width': page.width,
                            'height': page.height
                        },
                        'style': style_info
                    })

        return pages

    def _extract_with_pymupdf(self, pdf_path: str) -> List[Dict]:
        """使用PyMuPDF提取文本"""
        pages = []

        doc = fitz.open(pdf_path)
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            text = page.get_text()
            if text:
                pages.append({
                    'page': page_num + 1,
                    'text': text,
                    'metadata': {
                        'width': page.rect.width,
                        'height': page.rect.height
                    }
                })

        doc.close()
        return pages

    def _extract_with_pdfminer(self, pdf_path: str) -> List[Dict]:
        """使用pdfminer提取文本"""
        pages = []

        # pdfminer.six 提取整个文档的文本
        output = StringIO()
        with open(pdf_path, 'rb') as pdf_file:
            extract_text_to_fp(pdf_file, output, laparams=LAParams())

        full_text = output.getvalue()
        if full_text:
            # 简单按页分割（这里可能需要更复杂的逻辑）
            pages.append({
                'page': 1,
                'text': full_text,
                'metadata': {}
            })

        return pages


class DocumentComparator:
    """文档比较工具（支持PDF和DOCX）"""

    def __init__(self, extractor):
        """
        初始化比较器

        Args:
            extractor: PDF文本提取器实例
        """
        self.extractor = extractor  # DocumentTextExtractor 实例

    def compare_documents(self, file_path1: str, file_path2: str) -> Dict:
        """
        比较两个文档的差异（支持PDF和DOCX）

        Args:
            file_path1: 第一个文档文件路径
            file_path2: 第二个文档文件路径

        Returns:
            Dict: 包含比较结果的字典
        """
        # 提取两个文档的文本
        result1 = self.extractor.extract_text(file_path1)
        result2 = self.extractor.extract_text(file_path2)

        if not result1['success'] or not result2['success']:
            return {
                'success': False,
                'error': f"提取失败: 文档1: {result1.get('error')}, 文档2: {result2.get('error')}"
            }

        # 获取页面文本
        pages1 = result1['pages']
        pages2 = result2['pages']

        # 准备每页的规范化预览，便于前端按页渲染
        max_pages = max(len(pages1), len(pages2))
        normalized_pages = []
        for i in range(max_pages):
            t1 = pages1[i].get('text', '') if i < len(pages1) else ''
            t2 = pages2[i].get('text', '') if i < len(pages2) else ''
            normalized_pages.append({
                'page': i + 1,
                'pdf1': re.sub(r'\s+', ' ', t1 or '').strip(),
                'pdf2': re.sub(r'\s+', ' ', t2 or '').strip(),
            })

        # 比较文档
        comparison_result = self._compare_pages(pages1, pages2)

        # 生成每页的 HTML 标注与样式信息，供前端直接展示
        html_pages: List[Dict] = []
        pages_style: List[Dict] = []
        for i in range(max_pages):
            t1 = pages1[i].get('text', '') if i < len(pages1) else ''
            t2 = pages2[i].get('text', '') if i < len(pages2) else ''
            html_pair = self._render_diff_html(t1, t2)
            html_pages.append({
                'page': i + 1,
                'pdf1': html_pair['html1'],
                'pdf2': html_pair['html2'],
                'stats': html_pair.get('stats', {})
            })
            pages_style.append({
                'page': i + 1,
                'pdf1_style': (pages1[i].get('style') if i < len(pages1) else None) or {},
                'pdf2_style': (pages2[i].get('style') if i < len(pages2) else None) or {}
            })

        return {
            'success': True,
            'doc1_page_count': len(pages1),
            'doc2_page_count': len(pages2),
            'comparison': comparison_result,
            'normalized_pages': normalized_pages,
            'html_pages': html_pages,
            'pages_style': pages_style,
        }


    def _escape_for_html(self, s: str) -> str:
        try:
            return html.escape(s, quote=False)
        except Exception:
            return s

    def _render_diff_html(self, text1: str, text2: str) -> Dict:
        """
        生成两段文本的对比 HTML，返回两个字符串：html1、html2，
        使用 span 标注：diff-added / diff-removed / diff-replaced
        """
        matcher = difflib.SequenceMatcher(None, text1, text2)
        parts1: List[str] = []
        parts2: List[str] = []
        added = removed = replaced = 0
        for opcode, i1, i2, j1, j2 in matcher.get_opcodes():
            if opcode == 'equal':
                seg1 = self._escape_for_html(text1[i1:i2])
                seg2 = self._escape_for_html(text2[j1:j2])
                parts1.append(seg1)
                parts2.append(seg2)
            elif opcode == 'delete':
                removed += 1
                seg1 = self._escape_for_html(text1[i1:i2])
                parts1.append(f'<span class="diff-removed">{seg1}</span>')
            elif opcode == 'insert':
                added += 1
                seg2 = self._escape_for_html(text2[j1:j2])
                parts2.append(f'<span class="diff-added">{seg2}</span>')
            elif opcode == 'replace':
                replaced += 1
                seg1 = self._escape_for_html(text1[i1:i2])
                seg2 = self._escape_for_html(text2[j1:j2])
                parts1.append(f'<span class="diff-replaced">{seg1}</span>')
                parts2.append(f'<span class="diff-replaced">{seg2}</span>')
        return {
            'html1': ''.join(parts1),
            'html2': ''.join(parts2),
            'stats': {'added': added, 'removed': removed, 'replaced': replaced}
        }






    def _compare_pages(self, pages1: List[Dict], pages2: List[Dict]) -> Dict:
        """
        比较两个PDF的页面内容（返回的 changes 附带 pos1/pos2、行列，以及供前端直观渲染的规范化片段）

        Args:
            pages1: 第一个PDF的页面列表
            pages2: 第二个PDF的页面列表

        Returns:
            Dict: 比较结果
        """
        result = {
            'page_changes': [],
            'added_pages': [],
            'removed_pages': [],
            'total_changes': 0
        }

        max_pages = max(len(pages1), len(pages2))

        for page_num in range(1, max_pages + 1):
            page1 = None
            page2 = None

            if page_num <= len(pages1):
                page1 = pages1[page_num - 1]
            if page_num <= len(pages2):
                page2 = pages2[page_num - 1]

            # 处理页面存在性
            if page1 and not page2:
                result['removed_pages'].append(page_num)
                continue
            elif not page1 and page2:
                result['added_pages'].append(page_num)
                continue

            # 比较页面内容
            text1 = page1['text']
            text2 = page2['text']

            if text1 == text2:
                # 页面内容相同
                result['page_changes'].append({
                    'page': page_num,
                    'status': 'unchanged',
                    'changes': []
                })
            else:
                # 页面内容不同，进行详细比较
                changes = self._compare_text(text1, text2)
                result['page_changes'].append({
                    'page': page_num,
                    'status': 'modified',
                    'changes': changes
                })
                result['total_changes'] += len(changes)

        return result

    def _compare_text(self, text1: str, text2: str) -> List[Dict]:
        """
        比较两段文本的差异（基于字符级别比较），忽略空格差异

        Args:
            text1: 第一段文本
            text2: 第二段文本

        Returns:
            List[Dict]: 差异列表，包含差异类型、内容和位置信息
        """
        # 直接基于原始文本进行 diff（不做空白归一化）
        def line_col(s: str, pos: int) -> tuple:
            line = s.count('\n', 0, pos) + 1
            last_nl = s.rfind('\n', 0, pos)
            col = pos - (last_nl + 1) if last_nl != -1 else pos + 1
            return line, col

        matcher = difflib.SequenceMatcher(None, text1, text2)
        changes: List[Dict] = []

        for opcode, i1, i2, j1, j2 in matcher.get_opcodes():
            if opcode == 'replace':
                old_text = text1[i1:i2]
                new_text = text2[j1:j2]
                l1, c1 = line_col(text1, i1)
                l2, c2 = line_col(text2, j1)
                changes.append({
                    'type': 'replaced',
                    'position': i1,  # 兼容旧字段：基于 text1 的0基坐标
                    'pos1': i1,
                    'pos2': j1,
                    'line1': l1,
                    'col1': c1,
                    'line2': l2,
                    'col2': c2,
                    'old_content': old_text,
                    'new_content': new_text
                })
            elif opcode == 'delete':
                deleted_text = text1[i1:i2]
                l1, c1 = line_col(text1, i1)
                changes.append({
                    'type': 'removed',
                    'position': i1,
                    'pos1': i1,
                    'line1': l1,
                    'col1': c1,
                    'content': deleted_text
                })
            elif opcode == 'insert':
                inserted_text = text2[j1:j2]
                l1, c1 = line_col(text1, i1)
                l2, c2 = line_col(text2, j1)
                changes.append({
                    'type': 'added',
                    'position': i1,  # 兼容旧字段：text1 的插入参照点
                    'pos1': i1,
                    'pos2': j1,
                    'line1': l1,
                    'col1': c1,
                    'line2': l2,
                    'col2': c2,
                    'content': inserted_text
                })

        return changes


class ContractRiskAnalyzer:
    """合同风险分析器（支持PDF和DOCX）"""

    def __init__(self):
        self.knowledge_base = ContractRiskKnowledgeBase()
        self.text_extractor = DocumentTextExtractor()

    def analyze_contract(self, file_path: str) -> Dict:
        """
        分析合同文件（支持PDF和DOCX）

        Args:
            file_path: 合同文件路径

        Returns:
            Dict: 分析结果，包含风险列表
        """
        result = {
            'success': False,
            'risks': [],
            'summary': {},
            'error': None
        }

        try:
            # 1. 提取文档文本
            text_result = self.text_extractor.extract_text(file_path)

            if not text_result['success']:
                result['error'] = text_result['error']
                return result

            # 2. 分析每页的风险
            all_risks = []
            for page_data in text_result['pages']:
                page_risks = self._analyze_page_risks(
                    page_data['page'],
                    page_data['text']
                )
                all_risks.extend(page_risks)

            # 3. 生成分析结果
            result['risks'] = [risk.to_dict() for risk in all_risks]
            result['summary'] = self._generate_summary(all_risks)
            result['success'] = True

            logger.info(f"合同分析完成，发现{len(all_risks)}个风险点")

        except Exception as e:
            result['error'] = f"合同分析失败: {str(e)}"
            logger.error(f"合同分析失败: {e}")

        return result

    def _analyze_page_risks(self, page_num: int, text: str) -> List[RiskItem]:
        """分析单页风险"""
        risks = []

        # 获取所有风险规则
        all_rules = []
        for level_rules in self.knowledge_base.risk_rules.values():
            all_rules.extend(level_rules)

        logger.info(f"[页面分析] 第{page_num}页，文本长度: {len(text)}，规则总数: {len(all_rules)}")

        for rule in all_rules:
            page_risks = self._check_rule_on_page(page_num, text, rule)
            if page_risks:
                logger.info(f"[页面分析] 第{page_num}页，规则'{rule.get('name', '')}'匹配到{len(page_risks)}个风险")
            risks.extend(page_risks)

        logger.info(f"[页面分析] 第{page_num}页，总风险数量: {len(risks)}")
        return risks

    def _check_rule_on_page(self, page_num: int, text: str, rule: Dict) -> List[RiskItem]:
        """在单页中检查特定规则"""
        risks = []

        for pattern in rule['patterns']:
            try:
                # 查找所有匹配项
                matches = list(re.finditer(pattern, text, re.IGNORECASE))

                for match in matches:
                    # 从知识库规则中获取详细信息
                    level = rule.get('level', 'low')
                    desc = rule.get('description', rule.get('desc', ''))
                    case = rule.get('case', '')
                    suggestions = rule.get('suggestions', [])
                    risk_level = rule.get('risk_level', '')
                    source = rule.get('source', '')

                    risk_item = RiskItem(
                        page=page_num,
                        start=match.start(),
                        end=match.end(),
                        level=level,
                        desc=desc,
                        text=match.group(),
                        rule_name=rule.get('name', ''),
                        keywords=rule.get('keywords', []),
                        case=case,
                        suggestions=suggestions,
                        risk_level=risk_level,
                        source=source
                    )
                    risks.append(risk_item)

            except re.error:
                logger.warning(f"正则表达式错误: {pattern}")
                continue

        return risks

    def _generate_summary(self, risks: List[RiskItem]) -> Dict:
        """生成风险摘要"""
        summary = {
            'total_risks': len(risks),
            'high_risks': len([r for r in risks if r.level == 'high']),
            'medium_risks': len([r for r in risks if r.level == 'medium']),
            'low_risks': len([r for r in risks if r.level == 'low']),
            'risk_level': 'low',
            'risk_score': 0
        }

        # 计算风险分数（降低权重，让更多风险被识别）
        for risk in risks:
            if risk.level == 'high':
                summary['risk_score'] += 25  # 从30降低到25
            elif risk.level == 'medium':
                summary['risk_score'] += 15  # 从20降低到15
            else:
                summary['risk_score'] += 8   # 从10降低到8

        # 降低风险等级阈值，包含更多中低风险项目
        if summary['risk_score'] >= 60:  # 从80降低到60
            summary['risk_level'] = 'high'
        elif summary['risk_score'] >= 30:  # 从50降低到30
            summary['risk_level'] = 'medium'
        else:
            summary['risk_level'] = 'low'

        return summary

    def generate_llm_text_stream(self,llm, prompt: str, stream_to_console: bool = False) -> str:
        """从大模型以流式（token/块）方式获取文本；若不支持则回退为一次性输出。"""
        text_parts: List[str] = []
        try:
            # 新版 LangChain 支持 .stream 返回 AIMessageChunk 序列
            for chunk in self.stream(prompt):  # type: ignore[attr-defined]
                piece = getattr(chunk, "content", None)
                if piece:
                    text_parts.append(piece)
                    if stream_to_console:
                        print(piece, end="", flush=True)
            if stream_to_console:
                print()  # 换行
            return "".join(text_parts)
        except Exception:
            # 回退到同步调用
            resp = llm.invoke(prompt)
            content = getattr(resp, "content", str(resp))
            if stream_to_console and content:
                print(content, flush=True)
            return content
