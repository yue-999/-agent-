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
        "注意：\n"
        "- desc用中文，简洁明确。\n"
        "- text尽量贴近原文片段（不要太长），便于我们在后端用该片段去定位页码和起止位置。\n"
        "- level只能是high/medium/low。\n"
        "- 请识别所有发现的风险，不要限制数量，包括高风险、中风险和低风险。\n"
        "- 重点关注以下风险类型：\n"
        "  * 质量条款风险：质量标准模糊、缺乏量化指标、验收程序不明确\n"
        "  * 违约责任风险：违约金比例失衡、责任承担不公平、赔偿机制缺失\n"
        "  * 不可抗力风险：范围过窄、未包含新型风险、处理机制缺失\n"
        "  * 交付条款风险：交货期限不明确、风险转移节点模糊、物流责任不清\n"
        "  * 知识产权风险：技术成果归属不明、保密义务期限过长、专利使用条款缺失\n"
        "  * 争议解决风险：管辖条款缺失、仲裁程序不明确、执行效率低\n"
        "  * 支付条款风险：预付款比例过高、付款条件不合理、资金安全保障缺失\n"
        "  * 保密条款风险：保密范围过宽、期限过长、违约责任不明确\n"
        "  * 通知条款风险：通知方式不明确、时效要求不合理、送达确认缺失\n"
        "  * 变更条款风险：变更程序不明确、审批权限不清、变更成本分担缺失\n"
        "  * 终止条款风险：终止条件不明确、善后处理不完善、损失分担不合理\n"
        "  * 其他风险：任何可能影响合同履行的条款缺陷\n"
        "- 请尽可能识别所有潜在风险，包括细微的条款缺陷。\n"
        "- 即使条款看起来正常，也要考虑其潜在风险。\n"
        "- 重点关注单方面有利的条款、模糊表述、缺乏具体标准的条款。\n"
        "- 建议识别至少5-10个风险点，确保全面覆盖。\n\n"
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
        "    { \"suggestion\": \"针对第1条风险的建议(中文，详细具体，包含修改方向、谈判策略、示例条款)\" },\n"
        "    { \"suggestion\": \"针对第2条风险的建议\" }\n"
        "  ]\n}\n\n"
        "要求：\n"
        "- suggestions 数组长度与输入的 risks 数组长度一致，顺序一一对应\n"
        "- 每条建议应包含：\n"
        "  * 具体修改方向（如何修改条款）\n"
        "  * 谈判策略（如何与对方协商）\n"
        "  * 示例条款（给出修改后的条款示例）\n"
        "  * 风险控制措施（如何降低风险）\n"
        "- 建议要详细、具体、可操作\n"
        "- 不要输出多余说明文字\n\n"
        f"已识别风险(JSON)：\n{risks_json}\n\n"
        f"合同文本（节选）：\n{cleaned_text}"
    )

def llm_suggestion_for_one_risk_prompt(desc: str, risk_text: str, context: str) -> str:
    return (
        "你是合同风控与法务专家。请针对下述单条风险，输出精简可落地的要点式建议。"
        "输出要求（务必遵守）：\n"
        "- 仅输出3条要点，每条不超过40字，中文；\n"
        "- 要点包含：修改方向（必须具体）、一句示例条款、一个落地控制点；\n"
        "- 不要展开长段描述，不要输出多余说明或JSON。\n\n"
        f"风险描述：{desc}\n"
        f"风险原文片段：{risk_text}\n\n"
        f"上下文（节选）：\n{context}"
    )

TEMPLATES: Dict[str, str] = {
    "summary_schema": (
        "请用JSON输出如下结构：{risk_level, risk_score, risks:[{rule_name, level, desc, text}]}"
    )
}


