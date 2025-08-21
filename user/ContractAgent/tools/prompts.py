"""提示模板集中管理"""

from typing import Dict


def system_contract_analysis() -> str:
    return (
        "你是一名资深法务与合同风控专家。"
        "基于输入的合同文本，进行风险识别与解释，输出结构化建议。"
        "请遵循：明确、可执行、可追踪。"
    )


def user_contract_risk_prompt(cleaned_text: str) -> str:
    return (
        "以下是合同文本的清洗结果，请识别条款风险并给出理由与建议：\n\n"
        f"{cleaned_text}\n\n"
        "请输出：\n"
        "- 总体风险等级(high/medium/low)\n"
        "- 关键风险点列表(条款片段、风险类型、原因)\n"
        "- 建议(针对每个风险，给出修改建议或谈判策略)\n"
    )


def user_qa_prompt(question: str, context: str) -> str:
    return (
        "根据提供的上下文回答问题。若无法从上下文得到答案，请说明'无法从提供文本中确定'。\n\n"
        f"问题：{question}\n\n"
        f"上下文：\n{context}"
    )


def llm_risks_json_prompt(cleaned_text: str) -> str:
    return (
        "你是合同风控专家。请从下列合同文本中找出所有潜在风险条款并以JSON返回，严格仅返回JSON：\n"
        "{\n  \"risks\": [\n"
        "    {\n      \"desc\": \"一句话描述风险\",\n      \"text\": \"原文中能定位的短片段(尽量原句的一部分)\",\n      \"level\": \"high|medium|low\"\n    }\n"
        "  ]\n}\n\n"
        "注意：\n- desc用中文，简洁明确。\n- text尽量贴近原文片段（不要太长），便于我们在后端用该片段去定位页码和起止位置。\n- level只能是high/medium/low。\n\n"
        f"合同文本：\n{cleaned_text}"
    )


def llm_suggestion_prompt(cleaned_text: str, risks_json: str) -> str:
    return (
        "你是一名资深合同风控与法务专家。根据提供的合同文本与已识别的风险点，生成实操性的修改建议与谈判策略。"
        "输出要求：\n"
        "- 使用中文，分条列出，简洁明确，可落地\n"
        "- 与风险逐条对齐（可引用风险的关键短语）\n"
        "- 避免空话，如有条款示例请给出\n\n"
        f"合同文本（节选）：\n{cleaned_text}\n\n"
        f"已识别风险(JSON)：\n{risks_json}\n\n"
        "请直接输出建议文本（不需要再输出JSON）。"
    )


def llm_suggestion_per_risk_json_prompt(risks_json: str, cleaned_text: str) -> str:
    return (
        "你是合同风控与法务专家。根据下列已识别的风险列表与文本节选，逐条给出可执行的修改建议或谈判策略。"
        "严格以JSON返回，且仅返回JSON，结构如下：\n\n"
        "{\n  \"suggestions\": [\n"
        "    { \"suggestion\": \"针对第1条风险的建议(中文，简洁明确)\" },\n"
        "    { \"suggestion\": \"针对第2条风险的建议\" }\n"
        "  ]\n}\n\n"
        "要求：\n"
        "- suggestions 数组长度与输入的 risks 数组长度一致，顺序一一对应\n"
        "- 每条建议尽量包含具体修改方向或可落地的谈判要点\n"
        "- 不要输出多余说明文字\n\n"
        f"已识别风险(JSON)：\n{risks_json}\n\n"
        f"合同文本（节选）：\n{cleaned_text}"
    )

def llm_suggestion_for_one_risk_prompt(desc: str, risk_text: str, context: str) -> str:
    return (
        "你是合同风控与法务专家。请针对下述单条风险给出可执行的修改建议或谈判策略。"
        "要求：中文、简洁明确、可落地，可给出示例条款。仅输出建议文本，不要输出JSON或多余说明。\n\n"
        f"风险描述：{desc}\n"
        f"风险原文片段：{risk_text}\n\n"
        f"上下文（节选）：\n{context}"
    )

TEMPLATES: Dict[str, str] = {
    "summary_schema": (
        "请用JSON输出如下结构：{risk_level, risk_score, risks:[{rule_name, level, desc, text}]}"
    )
}


