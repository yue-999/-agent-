from sqlalchemy import MetaData

from ..db.engine import get_engine


class SchemaLoader:
    def __init__(self) -> None:
        self._metadata = MetaData()
        self._loaded: bool = False

    def load(self) -> None:
        if not self._loaded:
            engine = get_engine()
            self._metadata.reflect(bind=engine)
            self._loaded = True

    @property
    def metadata(self) -> MetaData:
        self.load()
        return self._metadata

    def format_schema(self) -> str:
        self.load()
        lines: list[str] = []
        for table in sorted(self._metadata.tables.values(), key=lambda t: t.name):
            column_defs = ", ".join(f"{col.name} {col.type}" for col in table.columns)
            lines.append(f"表 {table.name}({column_defs})")
        return "\n".join(lines)

    def as_dict(self) -> dict[str, dict[str, str]]:
        self.load()
        result: dict[str, dict[str, str]] = {}
        for table in self._metadata.tables.values():
            result[table.name] = {col.name: str(col.type) for col in table.columns}
        return result
