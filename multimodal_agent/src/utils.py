from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def ensure_dir(path: str | Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def write_json(path: str | Path, data: Any) -> None:
    path = Path(path)
    ensure_dir(path.parent)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def append_jsonl(path: str | Path, rows: Iterable[dict[str, Any]]) -> int:
    path = Path(path)
    ensure_dir(path.parent)
    count = 0
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_prompt(prompts_dir: str | Path, name: str) -> str:
    path = Path(prompts_dir) / name
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return read_text(path)


def detect_response_language(text: str) -> str:
    ascii_letters = sum(1 for char in text if char.isascii() and char.isalpha())
    cjk = _cjk_count(text)
    if ascii_letters > max(12, cjk * 2):
        return "English"
    return "Chinese"


def repair_mojibake(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: repair_mojibake(item) for key, item in value.items()}
    if isinstance(value, list):
        return [repair_mojibake(item) for item in value]
    if not isinstance(value, str):
        return value
    if not any(marker in value for marker in ("Ã", "å", "æ", "ç", "è", "é", "ï")):
        return value
    try:
        from ftfy import fix_text

        repaired = fix_text(value)
        if _cjk_count(repaired) > _cjk_count(value):
            return repaired
    except ImportError:
        pass
    candidates = []
    for encoding in ("latin1", "cp1252"):
        try:
            candidates.append(value.encode(encoding).decode("utf-8"))
        except UnicodeError:
            continue
    if not candidates:
        return value
    repaired = max(candidates, key=_cjk_count)
    return repaired if _cjk_count(repaired) > _cjk_count(value) else value


def _cjk_count(value: str) -> int:
    return sum(1 for char in value if "\u4e00" <= char <= "\u9fff")


def require_package(import_name: str, install_hint: str) -> Any:
    try:
        return __import__(import_name)
    except ImportError as exc:
        raise RuntimeError(
            f"Missing optional dependency '{import_name}'. Install it with: {install_hint}"
        ) from exc
