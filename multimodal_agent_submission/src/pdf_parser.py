from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import ensure_dir, file_sha256, utc_now_iso, write_json


@dataclass
class ParsedManual:
    manual_id: str
    pdf_path: Path
    chunks: list[dict[str, Any]]
    images: list[dict[str, Any]]
    page_count: int
    sha256: str


class PDFManualParser:
    def __init__(self, image_dir: str | Path, chunk_min_chars: int = 300, chunk_max_chars: int = 600):
        self.image_dir = ensure_dir(image_dir)
        self.chunk_min_chars = chunk_min_chars
        self.chunk_max_chars = chunk_max_chars

    def parse_file(self, pdf_path: str | Path) -> ParsedManual:
        try:
            import fitz
        except ImportError as exc:
            raise RuntimeError("PyMuPDF is required for PDF parsing. Install it with: pip install PyMuPDF") from exc

        pdf_path = Path(pdf_path)
        manual_id = pdf_path.stem
        manual_image_dir = ensure_dir(self.image_dir / manual_id)
        chunks: list[dict[str, Any]] = []
        images: list[dict[str, Any]] = []

        with fitz.open(pdf_path) as doc:
            for page_index, page in enumerate(doc, start=1):
                page_text = page.get_text("text").strip()
                text_chunks = self._split_text(page_text)
                page_images = self._extract_images(page, doc, manual_id, page_index, manual_image_dir)
                images.extend(page_images)
                linked_images = [item["image_path"] for item in page_images]

                for chunk_index, text in enumerate(text_chunks, start=1):
                    chunks.append(
                        {
                            "chunk_id": f"{manual_id}_p{page_index}_t{chunk_index:03d}",
                            "manual_id": manual_id,
                            "page": page_index,
                            "type": "text",
                            "title_path": "",
                            "text": text,
                            "bbox": [],
                            "linked_images": linked_images,
                        }
                    )

                for image_index, image in enumerate(page_images, start=1):
                    nearby_text = text_chunks[0] if text_chunks else ""
                    chunks.append(
                        {
                            "chunk_id": f"{manual_id}_p{page_index}_img{image_index:03d}_caption",
                            "manual_id": manual_id,
                            "page": page_index,
                            "type": "image_caption",
                            "title_path": "",
                            "text": self._caption_from_context(nearby_text),
                            "bbox": image.get("bbox", []),
                            "linked_images": [image["image_path"]],
                            "image_path": image["image_path"],
                        }
                    )

            page_count = doc.page_count

        return ParsedManual(
            manual_id=manual_id,
            pdf_path=pdf_path,
            chunks=chunks,
            images=images,
            page_count=page_count,
            sha256=file_sha256(pdf_path),
        )

    def parse_dir(self, pdf_dir: str | Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        pdf_dir = Path(pdf_dir)
        pdf_paths = sorted(pdf_dir.glob("*.pdf"))
        all_chunks: list[dict[str, Any]] = []
        manuals: list[dict[str, Any]] = []

        for pdf_path in pdf_paths:
            parsed = self.parse_file(pdf_path)
            all_chunks.extend(parsed.chunks)
            manuals.append(
                {
                    "manual_id": parsed.manual_id,
                    "pdf_path": str(parsed.pdf_path),
                    "page_count": parsed.page_count,
                    "chunk_count": len(parsed.chunks),
                    "image_count": len(parsed.images),
                    "sha256": parsed.sha256,
                }
            )

        manifest = {
            "created_at": utc_now_iso(),
            "manual_count": len(manuals),
            "chunk_count": len(all_chunks),
            "manuals": manuals,
            "parser": {
                "name": "PyMuPDF",
                "chunk_min_chars": self.chunk_min_chars,
                "chunk_max_chars": self.chunk_max_chars,
            },
        }
        return all_chunks, manifest

    def save_outputs(self, chunks: list[dict[str, Any]], manifest: dict[str, Any], output_dir: str | Path) -> None:
        output_dir = ensure_dir(output_dir)
        chunks_path = output_dir / "chunks.jsonl"
        if chunks_path.exists():
            chunks_path.unlink()
        with chunks_path.open("w", encoding="utf-8") as f:
            for chunk in chunks:
                f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        write_json(output_dir / "manifest.json", manifest)

    def _split_text(self, text: str) -> list[str]:
        paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
        chunks: list[str] = []
        current = ""
        for paragraph in paragraphs:
            if current and len(current) + len(paragraph) + 1 > self.chunk_max_chars:
                chunks.append(current)
                current = paragraph
            else:
                current = f"{current}\n{paragraph}".strip() if current else paragraph
        if current:
            chunks.append(current)
        return chunks

    def _extract_images(self, page: Any, doc: Any, manual_id: str, page_index: int, output_dir: Path) -> list[dict[str, Any]]:
        images: list[dict[str, Any]] = []
        for image_index, image_info in enumerate(page.get_images(full=True), start=1):
            xref = image_info[0]
            image_data = doc.extract_image(xref)
            ext = image_data.get("ext", "png")
            image_name = f"{manual_id}_p{page_index}_img{image_index:03d}.{ext}"
            image_path = output_dir / image_name
            image_path.write_bytes(image_data["image"])
            images.append(
                {
                    "manual_id": manual_id,
                    "page": page_index,
                    "image_path": str(image_path),
                    "bbox": [],
                }
            )
        return images

    def _caption_from_context(self, nearby_text: str) -> str:
        if not nearby_text:
            return "手册插图，当前页未提取到可用的周边文字说明。"
        clipped = nearby_text.replace("\n", " ")[:180]
        return f"手册插图，周边文字说明：{clipped}"

