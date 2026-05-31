from __future__ import annotations

import json
import re
import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import ensure_dir, file_sha256, utc_now_iso, write_json


@dataclass
class ParsedTextManual:
    manual_id: str
    source_path: Path
    chunks: list[dict[str, Any]]
    image_ids: list[str]
    sha256: str


class TextManualParser:
    def __init__(self, image_dir: str | Path, chunk_max_chars: int = 600):
        self.image_dir = Path(image_dir)
        self.chunk_max_chars = chunk_max_chars
        self._image_index = self._build_image_index(self.image_dir)

    def parse_file(self, txt_path: str | Path) -> ParsedTextManual:
        txt_path = Path(txt_path)
        manual_id = txt_path.stem
        raw = txt_path.read_text(encoding="utf-8")
        text, image_ids = self._load_manual_payload(raw)
        chunks = self._build_chunks(manual_id, text, image_ids)
        return ParsedTextManual(
            manual_id=manual_id,
            source_path=txt_path,
            chunks=chunks,
            image_ids=image_ids,
            sha256=file_sha256(txt_path),
        )

    def parse_dir(self, source_dir: str | Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        source_dir = Path(source_dir)
        txt_paths = sorted(path for path in source_dir.glob("*.txt") if path.is_file())
        all_chunks: list[dict[str, Any]] = []
        manuals: list[dict[str, Any]] = []

        for txt_path in txt_paths:
            parsed = self.parse_file(txt_path)
            all_chunks.extend(parsed.chunks)
            manuals.append(
                {
                    "manual_id": parsed.manual_id,
                    "source_path": str(parsed.source_path),
                    "chunk_count": len(parsed.chunks),
                    "declared_image_count": len(parsed.image_ids),
                    "linked_image_count": sum(len(chunk.get("linked_images", [])) for chunk in parsed.chunks),
                    "sha256": parsed.sha256,
                }
            )

        manifest = {
            "created_at": utc_now_iso(),
            "source_type": "txt_manuals",
            "manual_count": len(manuals),
            "chunk_count": len(all_chunks),
            "image_file_count": len(self._image_index),
            "manuals": manuals,
            "parser": {
                "name": "TextManualParser",
                "chunk_max_chars": self.chunk_max_chars,
                "pic_marker": "<PIC>",
            },
        }
        return all_chunks, manifest

    def save_outputs(self, chunks: list[dict[str, Any]], manifest: dict[str, Any], output_dir: str | Path) -> None:
        output_dir = ensure_dir(output_dir)
        chunks_path = output_dir / "chunks.jsonl"
        with chunks_path.open("w", encoding="utf-8") as f:
            for chunk in chunks:
                f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        write_json(output_dir / "manifest.json", manifest)

    def _load_manual_payload(self, raw: str) -> tuple[str, list[str]]:
        payloads = self._load_payload_fragments(raw)
        texts: list[str] = []
        image_ids: list[str] = []
        for payload in payloads:
            if isinstance(payload, list) and payload:
                texts.append(str(payload[0]))
                if len(payload) > 1 and isinstance(payload[1], list):
                    image_ids.extend(str(image_id) for image_id in payload[1])
            elif isinstance(payload, dict):
                texts.append(str(payload.get("text", "")))
                maybe_images = payload.get("images", [])
                if isinstance(maybe_images, list):
                    image_ids.extend(str(image_id) for image_id in maybe_images)
        if not texts:
            return raw, []
        return "\n".join(texts), image_ids

    def _load_payload_fragments(self, raw: str) -> list[Any]:
        try:
            return self._load_json_fragments(raw)
        except json.JSONDecodeError:
            try:
                payload = ast.literal_eval(raw)
                return payload if isinstance(payload, list) and payload and isinstance(payload[0], (list, dict)) else [payload]
            except (SyntaxError, ValueError):
                return [raw]

    def _load_json_fragments(self, raw: str) -> list[Any]:
        decoder = json.JSONDecoder()
        payloads: list[Any] = []
        index = 0
        length = len(raw)
        while index < length:
            while index < length and raw[index].isspace():
                index += 1
            if index >= length:
                break
            payload, end = decoder.raw_decode(raw, index)
            payloads.append(payload)
            index = end
        return payloads

    def _build_chunks(self, manual_id: str, text: str, image_ids: list[str]) -> list[dict[str, Any]]:
        sections = self._split_sections(text)
        chunks: list[dict[str, Any]] = []
        image_cursor = 0

        for section_index, section in enumerate(sections, start=1):
            title_path, section_text = self._extract_title(section)
            for part_index, part in enumerate(self._split_long_text(section_text), start=1):
                pic_count = part.count("<PIC>")
                linked_images = []
                for image_id in image_ids[image_cursor:image_cursor + pic_count]:
                    image_path = self._image_index.get(image_id)
                    if image_path:
                        linked_images.append(str(image_path))
                image_cursor += pic_count

                clean_text = self._clean_text(part)
                if not clean_text:
                    continue
                chunk_id = f"{manual_id}_s{section_index:03d}_t{part_index:03d}"
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "manual_id": manual_id,
                        "page": section_index,
                        "type": "text",
                        "title_path": title_path,
                        "text": clean_text,
                        "bbox": [],
                        "linked_images": linked_images,
                    }
                )

                for linked_index, image_path in enumerate(linked_images, start=1):
                    image_name = Path(image_path).stem
                    chunks.append(
                        {
                            "chunk_id": (
                                f"{manual_id}_s{section_index:03d}_t{part_index:03d}"
                                f"_img{linked_index:03d}_{image_name}_caption"
                            ),
                            "manual_id": manual_id,
                            "page": section_index,
                            "type": "image_caption",
                            "title_path": title_path,
                            "text": f"手册插图 {Path(image_path).name}，关联内容：{clean_text[:180]}",
                            "bbox": [],
                            "linked_images": [image_path],
                            "image_path": image_path,
                        }
                    )

        return chunks

    def _split_sections(self, text: str) -> list[str]:
        normalized = text.replace("\\n", "\n")
        pieces = re.split(r"(?=^#\s*)", normalized, flags=re.MULTILINE)
        sections = [piece.strip() for piece in pieces if piece.strip()]
        return sections or [normalized.strip()]

    def _extract_title(self, section: str) -> tuple[str, str]:
        lines = [line.strip() for line in section.splitlines() if line.strip()]
        if not lines:
            return "", ""
        first = lines[0]
        if first.startswith("#"):
            title = first.lstrip("#").strip()
            return title, "\n".join(lines)
        return "", "\n".join(lines)

    def _split_long_text(self, text: str) -> list[str]:
        if len(text) <= self.chunk_max_chars:
            return [text]
        paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
        parts: list[str] = []
        current = ""
        for paragraph in paragraphs:
            if current and len(current) + len(paragraph) + 1 > self.chunk_max_chars:
                parts.append(current)
                current = paragraph
            else:
                current = f"{current}\n{paragraph}".strip() if current else paragraph
        if current:
            parts.append(current)
        return parts

    def _clean_text(self, text: str) -> str:
        return re.sub(r"\s+", " ", text.replace("<PIC>", " [相关插图] ")).strip()

    def _build_image_index(self, image_dir: Path) -> dict[str, Path]:
        if not image_dir.exists():
            return {}
        index: dict[str, Path] = {}
        for path in image_dir.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                index[path.stem] = path
        return index
