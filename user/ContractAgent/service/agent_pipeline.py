from typing import TypedDict, List, Dict, Any, Optional

from langgraph.graph import StateGraph, END

from user.ContractAgent.tools.pdf_ocr_tool import PDFTextExtractor, ContractRiskAnalyzer
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import (
    system_contract_analysis,
    llm_risks_json_prompt,
    llm_suggestion_prompt,
    llm_suggestion_per_risk_json_prompt,
    llm_suggestion_for_one_risk_prompt,
)
import json


class ContractState(TypedDict, total=False):
    file_path: str
    analysis_type: str
    pages: List[Dict[str, Any]]
    risks_raw: List[Dict[str, Any]]
    summary: Dict[str, Any]
    llm_content: Optional[str]
    llm_suggestion: Optional[str]
    output_risks: List[Dict[str, Any]]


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
    extractor = PDFTextExtractor()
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
        score = high * 30 + medium * 20 + low * 10
        level = 'high' if score >= 80 else 'medium' if score >= 50 else 'low'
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

    client = LLMClient(log_prompts=False, max_tokens=1024, timeout=60, prefer_http=True)
    user_prompt = llm_risks_json_prompt(combined_text)
    messages = build_chat_messages(system_contract_analysis(), user_prompt)
    resp = client.chat(messages)
    state['llm_content'] = resp.get('content') if resp.get('success') else None
    return state


def node_format(state: ContractState) -> ContractState:
    risks_raw = state.get('risks_raw') or []
    # 合并LLM识别的JSON风险
    llm_json = state.get('llm_content')
    llm_risks: List[Dict[str, Any]] = []
    if llm_json:
        try:
            parsed = json.loads(llm_json)
            if isinstance(parsed, dict) and isinstance(parsed.get('risks'), list):
                for r in parsed['risks']:
                    desc = (r.get('desc') or '').strip()
                    text = (r.get('text') or '').strip()
                    level = (r.get('level') or '').strip().lower()
                    if desc and level in ('high','medium','low'):
                        llm_risks.append({'desc': desc, 'text': text, 'level': level})
        except Exception:
            pass

    # 尝试用 LLM 的 text 片段在每页内进行定位，得到 page/start/end
    pages = state.get('pages') or []
    for lr in llm_risks:
        snippet = lr.get('text')
        located = False
        if snippet:
            for p in pages:
                txt = p.get('text') or ''
                idx = txt.find(snippet)
                if idx != -1:
                    risks_raw.append({
                        'page': p.get('page', 1),
                        'start': idx,
                        'end': idx + len(snippet),
                        'level': lr['level'],
                        'desc': lr['desc'],
                        'text': snippet,
                    })
                    located = True
                    break
        # 若无法定位，先追加无位置信息风险（可选，当前忽略以保证结构规范）

    formatted: List[Dict[str, Any]] = []
    for r in risks_raw:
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
    if state.get('analysis_type') == 'advanced':
        try:
            snippet_pages = state.get('pages') or []
            combined_text = "\n\n".join([p.get('text', '') for p in snippet_pages])[:4000]
            risks_json = json.dumps({'risks': formatted}, ensure_ascii=False)

            # 逐条建议（JSON 对齐）
            client = LLMClient(log_prompts=False, max_tokens=768, timeout=60, prefer_http=True)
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
                    per_client = LLMClient(log_prompts=False, max_tokens=512, timeout=60, prefer_http=True)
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


def run_contract_pipeline(file_path: str, analysis_type: Optional[str] = None) -> Dict[str, Any]:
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
    }
    final_state = app.invoke(init_state)
    return {
        'success': True,
        'risks': final_state.get('output_risks', []),
        'summary': final_state.get('summary', {}),
        'llm_analysis': final_state.get('llm_content'),
        'suggestion': final_state.get('llm_suggestion'),
    }


