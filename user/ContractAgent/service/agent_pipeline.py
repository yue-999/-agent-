import os
from typing import TypedDict, List, Dict, Any, Optional
import logging
import re
from typing import Literal, Tuple
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END, state
from user.ContractAgent.tools.pdf_ocr_tool import DocumentTextExtractor, ContractRiskAnalyzer, DocumentComparator
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import (
    system_contract_analysis,
    llm_risks_json_prompt,
    llm_suggestion_prompt,
    llm_suggestion_per_risk_json_prompt,
    llm_suggestion_for_one_risk_prompt,
)
import json

logger = logging.getLogger(__name__)


class ContractState(TypedDict, total=False):
    file_path: str
    file_path2: str
    analysis_type: str
    skip_suggestions: bool
    disable_merge: bool
    pages: List[Dict[str, Any]]
    risks_raw: List[Dict[str, Any]]
    summary: Dict[str, Any]
    llm_content: Optional[str]
    llm_suggestion: Optional[str]
    output_risks: List[Dict[str, Any]]
    intent: Optional[str]
    comparison: Optional[Dict]

def _normalize_level(level: str) -> str:
    if not level:
        return 'low'
    level = str(level).lower()
    if level in ('high', 'medium', 'low'):
        return level
    if level == 'high_risk':
        return 'high'
    if level == 'medium_risk':
        return 'medium'
    if level == 'low_risk':
        return 'low'
    return 'low'


def node_extract_text(state: ContractState) -> ContractState:
    extractor = DocumentTextExtractor()
    text_result = extractor.extract_text(state['file_path'])
    pages = text_result.get('pages', []) if isinstance(text_result, dict) else []
    state['pages'] = pages
    return state


def node_rule_risk(state: ContractState) -> ContractState:
    analyzer = ContractRiskAnalyzer()

    # 如果有 pages 列表，基于文本逐页分析，避免重复提取
    risks: List[Dict[str, Any]] = []
    if state.get('pages'):
        for p in state['pages']:
            page_num = p.get('page', 1)
            text = p.get('text', '')
            page_risks = analyzer._analyze_page_risks(page_num, text)  # 直接复用内部方法
            risks.extend([r.to_dict() for r in page_risks])
        summary = analyzer._generate_summary([None.__class__(**r) if False else None for r in []])  # 占位，下面重算
        # 重新计算 summary
        # 简化：直接统计 risks 中的 level
        total = len(risks)
        high = len([r for r in risks if _normalize_level(r.get('level')) == 'high'])
        medium = len([r for r in risks if _normalize_level(r.get('level')) == 'medium'])
        low = len([r for r in risks if _normalize_level(r.get('level')) == 'low'])
        # 降低风险分数权重，与pdf_ocr_tool.py保持一致
        score = high * 25 + medium * 15 + low * 8
        # 降低风险等级阈值，包含更多中低风险项目
        level = 'high' if score >= 60 else 'medium' if score >= 30 else 'low'
        summary = {
            'total_risks': total,
            'high_risks': high,
            'medium_risks': medium,
            'low_risks': low,
            'risk_level': level,
            'risk_score': score,
        }
        state['risks_raw'] = risks
        state['summary'] = summary
        return state

    # 兜底：直接用 analyzer 的整体分析
    result = analyzer.analyze_contract_pdf(state['file_path'])
    state['risks_raw'] = result.get('risks', [])
    state['summary'] = result.get('summary', {})
    return state


def node_llm(state: ContractState) -> ContractState:
    if state.get('analysis_type') != 'advanced':
        state['llm_content'] = None
        return state

    pages = state.get('pages') or []
    combined_text = "\n\n".join([p.get('text', '') for p in pages])
    combined_text = combined_text[:8000]

    client = LLMClient(log_prompts=False, max_tokens=1536, timeout=60, prefer_http=True, temperature=0)
    user_prompt = llm_risks_json_prompt(combined_text)
    messages = build_chat_messages(system_contract_analysis(), user_prompt)
    resp = client.chat(messages)
    state['llm_content'] = resp.get('content') if resp.get('success') else None
    return state


def node_format(state: ContractState) -> ContractState:
    risks_raw = state.get('risks_raw') or []

    # 优先保留知识库规则匹配的风险
    knowledge_base_risks = []
    llm_risks = []

    # 分离知识库规则匹配的风险和LLM识别的风险
    for r in risks_raw:
        if r.get('rule_name'):  # 有规则名称说明是知识库匹配的
            knowledge_base_risks.append(r)
        else:
            llm_risks.append(r)

    # 合并LLM识别的JSON风险
    llm_json = state.get('llm_content')
    if llm_json:
        try:
            # 处理可能被代码块包裹的JSON
            content = llm_json.strip()
            if content.startswith('```json'):
                content = content[7:]  # 移除 ```json
            if content.endswith('```'):
                content = content[:-3]  # 移除 ```
            content = content.strip()

            parsed = json.loads(content)
            if isinstance(parsed, dict) and isinstance(parsed.get('risks'), list):
                for r in parsed['risks']:
                    desc = (r.get('desc') or '').strip()
                    text = (r.get('text') or '').strip()
                    level = (r.get('level') or '').strip().lower()
                    if desc and level in ('high','medium','low'):
                        llm_risks.append({'desc': desc, 'text': text, 'level': level})
        except Exception as e:
            logger.warning(f"LLM JSON解析失败: {e}, 原始内容: {llm_json[:200]}...")
            pass

    # 尝试用 LLM 的 text 片段在每页内进行定位，得到 page/start/end
    pages = state.get('pages') or []
    located_llm_risks = []
    for lr in llm_risks:
        snippet = lr.get('text')
        located = False
        if snippet:
            for p in pages:
                txt = p.get('text') or ''
                idx = txt.find(snippet)
                if idx != -1:
                    # 检查是否与知识库规则匹配的风险重复
                    is_duplicate = False
                    for kb_risk in knowledge_base_risks:
                        if (kb_risk.get('text') == snippet and
                            kb_risk.get('desc') == lr.get('desc')):
                            is_duplicate = True
                            break

                    if not is_duplicate:
                        located_llm_risks.append({
                            'page': p.get('page', 1),
                            'start': idx,
                            'end': idx + len(snippet),
                            'level': lr.get('level', 'medium'),
                            'desc': lr.get('desc', ''),
                            'text': snippet,
                        })
                    located = True
                    break

    # 合并所有风险：知识库规则匹配的风险优先
    all_risks = knowledge_base_risks + located_llm_risks

    # 添加调试日志
    logger.info(f"[风险识别] 知识库规则匹配风险数量: {len(knowledge_base_risks)}")
    logger.info(f"[风险识别] LLM识别风险数量: {len(located_llm_risks)}")
    logger.info(f"[风险识别] 合并后总风险数量: {len(all_risks)}")

    # 如果知识库规则匹配的风险太少，增加LLM分析的权重
    if len(knowledge_base_risks) < 3 and len(located_llm_risks) > 0:
        logger.info("[风险识别] 知识库规则匹配风险较少，增加LLM识别风险的权重")
        # 将LLM识别的风险等级适当提升
        for risk in located_llm_risks:
            if risk.get('level') == 'low':
                risk['level'] = 'medium'
            elif risk.get('level') == 'medium':
                risk['level'] = 'high'

    # 去重：基于文本内容和描述去重（放宽去重条件）
    unique_risks = []
    seen_combinations = set()
    for r in all_risks:
        text = r.get('text', '')
        desc = r.get('desc', '')
        # 只对完全相同的文本和描述进行去重，允许相似但不完全相同的风险
        combination = f"{text}:{desc}"
        if combination not in seen_combinations:
            seen_combinations.add(combination)
            unique_risks.append(r)
        else:
            # 如果文本相同但描述不同，保留不同的描述
            text_only = text
            if text_only not in seen_combinations:
                seen_combinations.add(text_only)
                unique_risks.append(r)

    logger.info(f"[风险识别] 去重后风险数量: {len(unique_risks)}")

    # 二次去重：同页重叠片段/包含关系合并（优先级：high > medium > low，文本更长者优先）
    def risk_priority(level: str) -> int:
        lv = _normalize_level(level)
        return 3 if lv == 'high' else 2 if lv == 'medium' else 1

    def is_overlap_or_similar(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
        # 放宽条件：同页且区间高度重叠/接近，或文本高度相似/包含，即认为是同一位置的重复风险
        if a.get('page') != b.get('page'):
            return False
        a_start, a_end = int(a.get('start') or -1), int(a.get('end') or -1)
        b_start, b_end = int(b.get('start') or -1), int(b.get('end') or -1)
        # 数值齐全才判断区间
        if a_start >= 0 and b_start >= 0 and a_end >= 0 and b_end >= 0:
            inter = max(0, min(a_end, b_end) - max(a_start, b_start))
            union = max(1, max(a_end, b_end) - min(a_start, b_start))
            a_len = max(1, a_end - a_start)
            b_len = max(1, b_end - b_start)
            # IoU>=0.6 或单边覆盖>=0.9 视为重复
            if inter / union >= 0.6 or inter / a_len >= 0.9 or inter / b_len >= 0.9:
                return True
            # 边界接近（起止点差不超过3）也认为重复
            if abs(a_start - b_start) <= 3 and abs(a_end - b_end) <= 3:
                return True
        # 文本包含关系/高度相似
        ta = (a.get('text') or '').strip()
        tb = (b.get('text') or '').strip()
        if ta and tb:
            if ta in tb or tb in ta:
                return True
            set_a = set(ta)
            set_b = set(tb)
            if set_a and set_b:
                jacc = len(set_a & set_b) / len(set_a | set_b)
                if jacc >= 0.9:
                    return True
        return False

    if not state.get('disable_merge'):
        merged: List[Dict[str, Any]] = []
        for r in sorted(unique_risks, key=lambda x: (int(x.get('page') or 0), int(x.get('start') or 0))):
            merged_into_existing = False
            for i, kept in enumerate(merged):
                if is_overlap_or_similar(kept, r):
                    # 合并：区间取最小起点-最大终点，文本取更长者，等级取更高者，描述优先保留非空
                    kept['start'] = min(int(kept.get('start') or 0), int(r.get('start') or 0)) if kept.get('start') is not None and r.get('start') is not None else kept.get('start') or r.get('start')
                    kept['end'] = max(int(kept.get('end') or 0), int(r.get('end') or 0)) if kept.get('end') is not None and r.get('end') is not None else kept.get('end') or r.get('end')
                    kept_text = kept.get('text') or ''
                    r_text = r.get('text') or ''
                    kept['text'] = r_text if len(r_text) > len(kept_text) else kept_text
                    # 等级：取优先级高者
                    if risk_priority(r.get('level')) > risk_priority(kept.get('level')):
                        kept['level'] = r.get('level')
                    # 描述：尽量保留信息量更多的（更长者）
                    if len((r.get('desc') or '')) > len((kept.get('desc') or '')):
                        kept['desc'] = r.get('desc')
                    merged_into_existing = True
                    break
            if not merged_into_existing:
                merged.append(r)

        unique_risks = merged

    # 按风险等级排序：high > medium > low
    def risk_level_score(risk):
        level = _normalize_level(risk.get('level', ''))
        if level == 'high':
            return 3
        elif level == 'medium':
            return 2
        else:
            return 1

    unique_risks.sort(key=risk_level_score, reverse=True)

    # 确保至少有知识库规则匹配的风险
    if len(unique_risks) == 0:
        # 如果没有风险，尝试重新运行知识库规则匹配
        analyzer = ContractRiskAnalyzer()
        pages = state.get('pages') or []
        for p in pages:
            page_num = p.get('page', 1)
            text = p.get('text', '')
            page_risks = analyzer._analyze_page_risks(page_num, text)
            unique_risks.extend([r.to_dict() for r in page_risks])

    formatted: List[Dict[str, Any]] = []
    for r in unique_risks:
        item = {
            'page': r.get('page'),
            'start': r.get('start'),
            'end': r.get('end'),
            'level': _normalize_level(r.get('level')),
            'desc': r.get('desc') or r.get('rule_name') or ''
        }
        if r.get('text'):
            item['text'] = r.get('text')
        formatted.append(item)
    state['output_risks'] = formatted
    # 生成建议（依赖 output_risks）
    if state.get('analysis_type') == 'advanced' and not state.get('skip_suggestions'):
        try:
            snippet_pages = state.get('pages') or []
            combined_text = "\n\n".join([p.get('text', '') for p in snippet_pages])[:4000]
            risks_json = json.dumps({'risks': formatted}, ensure_ascii=False)

            # 逐条建议（JSON 对齐）
            client = LLMClient(log_prompts=False, max_tokens=1024, timeout=60, prefer_http=True, temperature=0)
            messages = build_chat_messages(
                system_contract_analysis(),
                llm_suggestion_per_risk_json_prompt(risks_json, combined_text)
            )
            per_json_resp = client.chat(messages)
            suggestions: list = []
            if per_json_resp.get('success'):
                try:
                    parsed = json.loads(per_json_resp.get('content') or '{}')
                    if isinstance(parsed, dict) and isinstance(parsed.get('suggestions'), list):
                        suggestions = [
                            (it or {}).get('suggestion') for it in parsed.get('suggestions')
                        ]
                except Exception:
                    suggestions = []

            # 回退：若逐条JSON失败，用整段文本建议
            if not suggestions or len(suggestions) != len(formatted):
                messages = build_chat_messages(
                    system_contract_analysis(),
                    llm_suggestion_prompt(combined_text, risks_json)
                )
                whole_resp = client.chat(messages)
                state['llm_suggestion'] = whole_resp.get('content') if whole_resp.get('success') else None

            # 将建议写回每条风险
            if suggestions and len(suggestions) == len(formatted):
                for idx, item in enumerate(formatted):
                    item['suggestion'] = suggestions[idx]
                state['llm_suggestion'] = None
            else:
                # 兜底再回退：逐条调用，保证每条都有建议
                try:
                    per_client = LLMClient(log_prompts=False, max_tokens=768, timeout=60, prefer_http=True, temperature=0)
                    for item in formatted:
                        try:
                            risk_desc = item.get('desc') or ''
                            risk_text = item.get('text') or ''
                            per_msg = build_chat_messages(
                                system_contract_analysis(),
                                llm_suggestion_for_one_risk_prompt(risk_desc, risk_text, combined_text)
                            )
                            per_resp = per_client.chat(per_msg)
                            if per_resp.get('success') and per_resp.get('content'):
                                item['suggestion'] = per_resp.get('content')
                            else:
                                item['suggestion'] = state.get('llm_suggestion') or ''
                        except Exception:
                            item['suggestion'] = state.get('llm_suggestion') or ''
                except Exception:
                    pass
        except Exception:
            state['llm_suggestion'] = None
    return state




def node_detect_intent(state: ContractState) -> ContractState:
    """
    根据用户 query 判断是 'analyze' 还是 'compare'，
    并把结果写进 state['intent']，后续节点直接读取。
    """
    query = (state.get("query") or "").strip().lower()

    # ---------- 优先使用大模型一句话判定 ----------
    intent = None
    try:
        client = LLMClient(
            log_prompts=False,
            max_tokens=16,
            timeout=5,
            prefer_http=True,
            temperature=0
        )
        sys_msg = (
            "你是意图分类器，仅返回 JSON：{\"intent\":\"compare\"} 或 {\"intent\":\"analyze\"}"
        )
        user_msg = f"用户说：{query}"
        messages = [{"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_msg}]
        resp = client.chat(messages)
        intent = json.loads(resp.get("content", "{}")).get("intent")
    except Exception:
        intent = None

    # ---------- 回退：关键词规则（不再以文件数量为主） ----------
    if not intent:
        kws_compare = ["compare", "对比", "比较", "差异", "区别", "不同"]
        if any(k in query for k in kws_compare):
            intent = "compare"
        else:
            intent = "analyze"

    state["intent"] = intent
    return state



def detect_intent_label(query: str) -> str:
    """
    仅根据 query 返回 'compare' 或 'analyze'，用于控制器快速判定。
    规则：关键词优先（对比/差异/比较/不同/区别/compare 命中则 compare），否则 analyze。
    不调用任何 LLM，避免额外延迟。
    """
    q = (query or '').strip().lower()
    kws_compare = ["compare", "对比", "比较", "差异", "区别", "不同"]
    try:
        if any(k in q for k in kws_compare):
            return 'compare'
    except Exception:
        pass
    return 'analyze'

# 合同对比
def node_compare_pdfs(state: ContractState) -> ContractState:
    try:
        comparator = DocumentComparator(extractor=DocumentTextExtractor())
        result = comparator.compare_documents(state.get("file_path"), state.get("file_path2"))
        state["comparison"] = result
    except Exception as e:
        logger.error(f"合同对比失败：{e}")
        state["comparison"] = {"success": False, "error": str(e)}
    return state


def route_by_intent(state: ContractState) -> str:
    """
    根据 state['intent'] 决定下一步
    返回节点 id 字符串
    """
    intent = (state.get("intent") or "analyze").strip().lower()
    if intent == "compare":
        return "compare_pdfs"
    return "extract_text"


def run_contract_auto_pipeline(query: str, file_path: str, file_path2: Optional[str] = None,
                               analysis_type: Optional[str] = None, skip_suggestions: bool = False,
                               disable_merge: bool = False) -> Dict[str, Any]:
    """
    自动分流：根据 query 语义选择 'analyze' 或 'compare'。
    - analyze: extract_text -> rule_risk -> llm -> format -> END
    - compare: compare_pdfs -> END
    返回 dict 中包含 intent 字段；compare 分支返回 comparison。
    """
    graph = StateGraph(ContractState)
    graph.add_node('detect_intent', node_detect_intent)
    graph.add_node('compare_pdfs', node_compare_pdfs)
    graph.add_node('extract_text', node_extract_text)
    graph.add_node('rule_risk', node_rule_risk)
    graph.add_node('llm', node_llm)
    graph.add_node('format', node_format)

    graph.set_entry_point('detect_intent')
    graph.add_conditional_edges('detect_intent', route_by_intent)

    # 分支连线
    graph.add_edge('compare_pdfs', END)
    graph.add_edge('extract_text', 'rule_risk')
    graph.add_edge('rule_risk', 'llm')
    graph.add_edge('llm', 'format')
    graph.add_edge('format', END)

    app = graph.compile()
    init_state: ContractState = {
        'query': query or '',
        'file_path': file_path,
        'file_path2': file_path2,
        'analysis_type': analysis_type or 'basic',
        'skip_suggestions': skip_suggestions,
        'disable_merge': disable_merge,
    }
    final_state = app.invoke(init_state)

    intent = (final_state.get('intent') or 'analyze').lower()
    if intent == 'compare':
        return {
            'success': True,
            'intent': 'compare',
            'comparison': final_state.get('comparison') or {},
        }

    # analyze 分支：沿用原 run_contract_pipeline 的返回结构
    output_risks = final_state.get('output_risks', []) or []
    if not output_risks:
        try:
            logger.info("[auto流水线兜底] output_risks 为空，回退到 ContractRiskAnalyzer.analyze_contract_pdf")
            analyzer = ContractRiskAnalyzer()
            basic = analyzer.analyze_contract_pdf(file_path)
            return {
                'success': basic.get('success', True),
                'intent': 'analyze',
                'risks': basic.get('risks', []),
                'summary': basic.get('summary', {}),
                'llm_analysis': final_state.get('llm_content'),
                'suggestion': final_state.get('llm_suggestion'),
            }
        except Exception:
            pass

    return {
        'success': True,
        'intent': 'analyze',
        'risks': output_risks,
        'summary': final_state.get('summary', {}),
        'llm_analysis': final_state.get('llm_content'),
        'suggestion': final_state.get('llm_suggestion'),
    }


def run_contract_pipeline(file_path: str, analysis_type: Optional[str] = None, skip_suggestions: bool = False, disable_merge: bool = False) -> Dict[str, Any]:
    graph = StateGraph(ContractState)
    graph.add_node('extract_text', node_extract_text)
    graph.add_node('rule_risk', node_rule_risk)
    graph.add_node('llm', node_llm)
    graph.add_node('format', node_format)

    graph.set_entry_point('extract_text')
    graph.add_edge('extract_text', 'rule_risk')
    graph.add_edge('rule_risk', 'llm')
    graph.add_edge('llm', 'format')
    graph.add_edge('format', END)

    app = graph.compile()
    init_state: ContractState = {
        'file_path': file_path,
        'analysis_type': analysis_type or 'basic',



        'skip_suggestions': skip_suggestions,
        'disable_merge': disable_merge,
    }
    final_state = app.invoke(init_state)

    # 兜底：若最终没有任何风险，回退到规则分析器的完整结果
    output_risks = final_state.get('output_risks', []) or []
    if not output_risks:
        try:
            logger.info("[流水线兜底] output_risks 为空，回退到 ContractRiskAnalyzer.analyze_contract_pdf")
            analyzer = ContractRiskAnalyzer()
            basic = analyzer.analyze_contract_pdf(file_path)
            return {
                'success': basic.get('success', True),
                'risks': basic.get('risks', []),
                'summary': basic.get('summary', {}),
                'llm_analysis': final_state.get('llm_content'),
                'suggestion': final_state.get('llm_suggestion'),
            }
        except Exception:
            pass

    return {
        'success': True,
        'risks': output_risks,
        'summary': final_state.get('summary', {}),
        'llm_analysis': final_state.get('llm_content'),
        'suggestion': final_state.get('llm_suggestion'),
    }
