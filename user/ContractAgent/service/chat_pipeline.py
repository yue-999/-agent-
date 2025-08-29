from typing import TypedDict, List, Dict, Any, Optional
from langgraph.graph import StateGraph, END
from user.ContractAgent.tools.llm_client import LLMClient, build_chat_messages
from user.ContractAgent.tools.prompts import system_contract_analysis


class ChatState(TypedDict, total=False):
    session_id: str
    user_msg: str
    pages: List[Dict[str, Any]]
    risks: List[Dict[str, Any]]
    history: List[Dict[str, Any]]
    context_text: str
    answer: str
    sources: List[Dict[str, Any]]
    stream_cb: Any


def _node_chat_load_session(state: ChatState) -> ChatState:
    from user.ContractAgent.models.history_model import ContractAssessmentSession
    session_id = state.get('session_id')
    try:
        sess = ContractAssessmentSession.objects.get(id=session_id)
        sdata = sess.session_data or {}
        messages = sdata.get('messages', []) if isinstance(sdata, dict) else []
        analysis_result = (sdata.get('analysis_result') or {}) if isinstance(sdata, dict) else {}
        risks = (analysis_result.get('data') or {}).get('risks') or []
        pages = sdata.get('pages') or []
        state['history'] = messages[-20:]
        state['risks'] = risks
        state['pages'] = pages
    except Exception:
        state['history'] = []
        state['risks'] = []
        state['pages'] = []
    return state


def _node_chat_build_context(state: ChatState) -> ChatState:
    risks = state.get('risks') or []
    history = state.get('history') or []
    risk_lines = []
    for r in risks[:12]:
        desc = str(r.get('desc') or '')[:160]
        page = r.get('page')
        risk_lines.append(f"- P{page}: {desc}")
    risks_context = "\n".join(risk_lines)

    hist_lines = []
    for m in history[-6:]:
        role = m.get('role')
        content = (m.get('content') or '')[:200]
        hist_lines.append(f"{role}: {content}")
    history_context = "\n".join(hist_lines)

    parts = []
    if risks_context:
        parts.append("相关风险摘要：\n" + risks_context)
    if history_context:
        parts.append("近期对话：\n" + history_context)
    state['context_text'] = ("\n\n".join(parts))[:2000]
    return state


def _node_chat_llm_stream(state: ChatState) -> ChatState:
    user_msg = state.get('user_msg') or ''
    context_text = state.get('context_text') or ''
    client = LLMClient(log_prompts=False, max_tokens=768, timeout=90, prefer_http=True)
    prompt = (context_text + "\n\n用户问题：" + user_msg).strip()

    # 规范化历史消息的角色，'ai' -> 'assistant'
    raw_hist = state.get('history') or []
    mapped_hist = []
    for m in raw_hist[-8:]:
        role = (m.get('role') or '').lower()
        content = m.get('content') or ''
        if not content:
            continue
        if role in ('ai', 'assistant'):
            mapped_hist.append({'role': 'assistant', 'content': content})
        elif role == 'user':
            mapped_hist.append({'role': 'user', 'content': content})
        # 忽略其它角色

    messages = build_chat_messages(system_contract_analysis(), prompt, history=mapped_hist)

    full = ''
    cb = state.get('stream_cb')
    try:
        for chunk in client.chat_stream(messages):
            if not chunk:
                continue
            s = str(chunk)
            full += s
            if callable(cb):
                try:
                    cb('chat', s)
                except Exception:
                    pass
    except Exception:
        pass

    # 非流式兜底：若未得到任何增量，改用一次性调用
    if not full:
        try:
            resp = client.chat(messages)
            if resp.get('success') and resp.get('content'):
                full = str(resp.get('content'))
                if callable(cb):
                    try:
                        cb('chat', full)
                    except Exception:
                        pass
        except Exception:
            full = ''

    state['answer'] = full
    state['sources'] = []
    return state


def _node_chat_persist(state: ChatState) -> ChatState:
    from user.ContractAgent.models.history_model import ContractAssessmentSession
    try:
        sess = ContractAssessmentSession.objects.get(id=state.get('session_id'))
        if state.get('user_msg'):
            sess.add_message('user', state['user_msg'])
        if state.get('answer'):
            sess.add_message('ai', state['answer'], context={'action': 'chat'})
    except Exception:
        pass
    return state


def run_contract_chat_pipeline(session_id: str, user_msg: str, stream_cb=None) -> Dict[str, Any]:
    graph = StateGraph(ChatState)
    graph.add_node('load', _node_chat_load_session)
    graph.add_node('build', _node_chat_build_context)
    graph.add_node('llm', _node_chat_llm_stream)
    graph.add_node('persist', _node_chat_persist)

    graph.set_entry_point('load')
    graph.add_edge('load', 'build')
    graph.add_edge('build', 'llm')
    graph.add_edge('llm', 'persist')
    graph.add_edge('persist', END)

    app = graph.compile()
    init: ChatState = {
        'session_id': session_id,
        'user_msg': user_msg,
        'stream_cb': stream_cb,
    }
    final = app.invoke(init)
    return {'content': final.get('answer') or '', 'sources': final.get('sources') or []}

