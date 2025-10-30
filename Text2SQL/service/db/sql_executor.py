from sqlalchemy import text
from sqlalchemy.engine import Result

from ..config import get_settings
from ..db.engine import get_engine
from ..models import SqlResult


def execute_sql(sql: str) -> SqlResult:
    settings = get_settings()
    engine = get_engine()
    with engine.connect() as connection:
        result: Result = connection.execute(text(sql))
        columns = list(result.keys())
        rows = [list(row) for row in result.fetchmany(settings.result_max_rows)]
    return SqlResult(columns=columns, rows=rows)
