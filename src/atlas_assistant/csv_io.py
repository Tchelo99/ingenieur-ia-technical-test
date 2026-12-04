"""Readable CSV files: ``; `` between fields (a space after each separator) and a UTF-8 BOM so
Excel shows accents and splits columns. Readers accept both ``;`` and ``; ``."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

SEPARATOR = "; "


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    if any(ch in text for ch in ';"\n\r') or text != text.strip():
        return '"' + text.replace('"', '""') + '"'
    return text


def write_rows(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    lines = [SEPARATOR.join(_cell(h) for h in header)]
    lines += [SEPARATOR.join(_cell(v) for v in row) for row in rows]
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8-sig", newline="")


def write_dicts(path: Path, columns: Sequence[str], rows: Iterable[dict]) -> None:
    write_rows(path, columns, ([row.get(c, "") for c in columns] for row in rows))


def read_dicts(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";", skipinitialspace=True))
