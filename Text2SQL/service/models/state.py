from typing import List, Optional, TypedDict


class SqlResult(TypedDict):
    columns: List[str]
    rows: List[List[object]]


class GraphState(TypedDict, total=False):
    question: str
    schema_text: str
    sql: str
    sql_explanation: str
    result: SqlResult
    error: Optional[str]
