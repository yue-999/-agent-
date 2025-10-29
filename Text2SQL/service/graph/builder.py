from __future__ import annotations

from langgraph.graph import StateGraph
from langgraph.checkpoint.memory import MemorySaver

from ..db import SchemaLoader, execute_sql
from ..llm import DeepSeekClient
from ..models import GraphState
from ..prompts import build_generation_prompt


def _schema_node(state: GraphState) -> GraphState:
    loader = SchemaLoader()
    state["schema_text"] = loader.format_schema()
    return state


def _generate_sql_node(state: GraphState) -> GraphState:
    client = DeepSeekClient()
    try:
        messages = build_generation_prompt(state)
        content = client.complete(messages)
    finally:
        client.close()

    sql = state.get("sql")
    explanation = state.get("sql_explanation")
    if not sql or not explanation:
        from json import loads

        parsed = loads(content)
        state["sql"] = parsed["sql"].strip()
        state["sql_explanation"] = parsed["explanation"].strip()
    return state


def _validate_node(state: GraphState) -> GraphState:
    sql = state.get("sql", "").lower()
    forbidden = ("drop", "truncate", "alter", "delete", "update", "insert")
    if any(keyword in sql for keyword in forbidden):
        state["error"] = "检测到潜在的危险SQL语句"
    return state


def _execute_node(state: GraphState) -> GraphState:
    if state.get("error"):
        return state
    result = execute_sql(state["sql"])
    state["result"] = result
    return state


def build_graph() -> StateGraph:
    graph = StateGraph(GraphState)
    graph.add_node("schema", _schema_node)
    graph.add_node("generate_sql", _generate_sql_node)
    graph.add_node("validate", _validate_node)
    graph.add_node("execute", _execute_node)

    graph.set_entry_point("schema")
    graph.add_edge("schema", "generate_sql")
    graph.add_edge("generate_sql", "validate")
    graph.add_edge("validate", "execute")

    return graph.compile(checkpointer=MemorySaver())
