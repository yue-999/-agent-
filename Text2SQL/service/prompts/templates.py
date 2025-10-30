from ..models import GraphState


SYSTEM_PROMPT = (
    "你是一名专业的MySQL SQL助手。"
    "基于提供的数据库schema和用户问题，只生成安全、正确的SQL查询。"
    "禁止生成DDL或修改数据的语句。"
    "只允许输出JSON，格式为{\"sql\": \"...\", \"explanation\": \"...\"}。"
)


def build_generation_prompt(state: GraphState) -> list[dict[str, str]]:
    schema_text = state.get("schema_text", "")
    question = state.get("question", "")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"数据库结构:\n{schema_text}\n\n用户问题: {question}\n"
                "请遵循系统要求，仅输出合法的JSON字符串。"
            ),
        },
    ]
