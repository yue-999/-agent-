from __future__ import annotations

from typing import Any

from ..pipeline import Text2SQLPipeline
from ..models import GraphState


class Text2SQLService:
    def __init__(self, pipeline: Text2SQLPipeline | None = None) -> None:
        self._pipeline = pipeline or Text2SQLPipeline()

    def answer(self, question: str) -> GraphState:
        return self._pipeline.run(question)

    async def aanswer(self, question: str) -> GraphState:
        return await self._pipeline.arun(question)

    def stream_answer(self, question: str) -> Any:
        return self._pipeline.stream(question)
