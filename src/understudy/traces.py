"""Read and write JSONL files of Pydantic rows, and hash inputs for the answer cache."""

import hashlib
from pathlib import Path

from pydantic import BaseModel


def read_jsonl[RowModel: BaseModel](path: Path, row_model: type[RowModel]) -> list[RowModel]:
    """Read one row per line; a missing file reads as no rows."""
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as jsonl_file:
        for line in jsonl_file:
            if line.strip():
                rows.append(row_model.model_validate_json(line))
    return rows


def write_jsonl(path: Path, rows: list[BaseModel]) -> None:
    """Write rows to a new file, replacing any old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as jsonl_file:
        for row in rows:
            jsonl_file.write(row.model_dump_json() + "\n")


def append_jsonl(path: Path, row: BaseModel) -> None:
    """Add one row to the end of a file, creating it if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as jsonl_file:
        jsonl_file.write(row.model_dump_json() + "\n")


def input_hash(model_id: str, system_prompt: str, user_prompt: str) -> str:
    """A stable key for one call, so a re-run never pays for the same answer twice."""
    joined = "\n\x00\n".join([model_id, system_prompt, user_prompt])
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
