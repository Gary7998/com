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
    def __init__(self, image_dir: str | Path, chunk_max_chars: int = 520):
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
        current_product_id = ""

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
                product_id = self._infer_product_id(manual_id, title_path, clean_text, linked_images, current_product_id)
                if product_id:
                    current_product_id = product_id
                chunk_id = f"{manual_id}_s{section_index:03d}_t{part_index:03d}"
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "manual_id": manual_id,
                        "product_id": product_id,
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
                            "product_id": product_id,
                            "page": section_index,
                            "type": "image_caption",
                            "title_path": title_path,
                            "text": self._caption_text(manual_id, title_path, clean_text, image_path, product_id),
                            "bbox": [],
                            "linked_images": [image_path],
                            "image_path": image_path,
                        }
                    )

        return chunks

    def _split_sections(self, text: str) -> list[str]:
        normalized = text.replace("\\n", "\n")
        normalized = re.sub(r"\s+(#{1,4}\s+)", r"\n\1", normalized)
        pieces = re.split(r"(?=^#\s*)", normalized, flags=re.MULTILINE)
        sections = [piece.strip() for piece in pieces if piece.strip()]
        return sections or [normalized.strip()]

    def _extract_title(self, section: str) -> tuple[str, str]:
        lines = [line.strip() for line in section.splitlines() if line.strip()]
        if not lines:
            return "", ""
        first = lines[0]
        if first.startswith("#"):
            title = self._clean_text(first.lstrip("#").strip())[:180]
            return title, "\n".join(lines)
        return "", "\n".join(lines)

    def _split_long_text(self, text: str) -> list[str]:
        if len(text) <= self.chunk_max_chars:
            return [text]
        paragraphs = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            paragraphs.extend(self._split_long_paragraph(line))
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

    def _split_long_paragraph(self, paragraph: str) -> list[str]:
        if len(paragraph) <= self.chunk_max_chars:
            return [paragraph]
        sentences = [
            item.strip()
            for item in re.split(r"(?<=[。！？.!?])\s+|(?<=[。！？])", paragraph)
            if item.strip()
        ]
        if len(sentences) <= 1:
            sentences = [
                item.strip()
                for item in re.split(r"(?<=[.;；])\s+|(?<=,)\s+(?=[A-Z0-9])", paragraph)
                if item.strip()
            ]
        parts: list[str] = []
        current = ""
        for sentence in sentences:
            if current and len(current) + len(sentence) + 1 > self.chunk_max_chars:
                parts.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip() if current else sentence
        if current:
            parts.append(current)
        return parts or [paragraph[: self.chunk_max_chars]]

    def _caption_text(self, manual_id: str, title: str, text: str, image_path: str | Path, product_id: str) -> str:
        image_name = Path(image_path).name
        compact_title = self._clean_text(title or text)[:140]
        if manual_id == "汇总英文手册":
            product = product_id.replace("_", " ") if product_id else "manual"
            return f"Figure {image_name} for {product}: {compact_title}"
        return f"手册插图 {image_name}：{compact_title}"

    def _infer_product_id(
        self,
        manual_id: str,
        title: str,
        text: str,
        linked_images: list[str],
        current_product_id: str,
    ) -> str:
        if manual_id != "汇总英文手册":
            return ""
        haystack = " ".join([title, text, " ".join(Path(path).stem for path in linked_images)]).lower()
        aliases = {
            "camera": ("camera", "eos", "lens", "shutter", "battery pack", "cp direct"),
            "boat": ("jet boat", "boat", "bimini", "sailing", "jet wash", "anchor light"),
            "jetski": ("jetski", "personal watercraft", "watercraft", "qsts", "boarding", "deep water"),
            "motherboard": ("motherboard", "bios", "pci express", "com)", "tpm", "asus", "connector"),
            "pressure_cooker": ("pressure cooker", "air fryer", "quick release", "float valve", "anti-block shield", "silicone cap"),
            "electric_toothbrush": ("electric toothbrush", "toothbrush", "brushsync", "oral care", "intensity"),
            "coffee": ("coffee", "espresso", "lungo", "descaling"),
            "earphones": ("earphones", "earbuds", "headphones"),
            "ereader": ("ereader", "e-reader", "ebook", "photo viewer", "navigation keys"),
            "fax": ("fax", "facsimile"),
            "grill": ("grill", "charcoal"),
            "landline": ("landline", "telephone"),
            "lawn_mower": ("lawn mower", "mower", "blade-control", "anti-scalp", "engine oil"),
            "microwave": ("microwave", "over-the-range", "charcoal filter", "turntable"),
            "vacuum": ("vacuum", "home base", "dust bin"),
            "snowmobile": ("snowmobile",),
            "television": ("television", "tv", "caption", "on-screen text"),
            "antenna": ("antenna",),
        }
        best_product = current_product_id
        best_score = 0
        for product_id, terms in aliases.items():
            score = sum(3 if " " in term else 1 for term in terms if term in haystack)
            if score > best_score:
                best_product = product_id
                best_score = score
        return best_product

    def _build_image_index(self, image_dir: Path) -> dict[str, Path]:
        if not image_dir.exists():
            return {}
        index: dict[str, Path] = {}
        for path in image_dir.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                index[path.stem] = path
        return index
