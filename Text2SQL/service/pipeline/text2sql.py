from __future__ import annotations

from typing import Any
from uuid import uuid4

from ..graph import build_graph
from ..models import GraphState


class Text2SQLPipeline:
    def __init__(self, graph: Any | None = None) -> None:
        self._graph = graph or build_graph()
        self._config: dict[str, Any] = {}

    def _build_config(self) -> dict[str, Any]:
        return {"configurable": {"thread_id": str(uuid4())}}

    def run(self, question: str) -> GraphState:
        state: GraphState = {"question": question}
        return self._graph.invoke(state, config=self._build_config())

    async def arun(self, question: str) -> GraphState:
        state: GraphState = {"question": question}
        return await self._graph.ainvoke(state, config=self._build_config())

    def stream(self, question: str) -> Any:
        state: GraphState = {"question": question}
        return self._graph.stream(state, config=self._build_config())
