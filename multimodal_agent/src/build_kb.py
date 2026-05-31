from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import AppConfig
from .pdf_parser import PDFManualParser
from .text_manual_parser import TextManualParser
from .utils import ensure_dir, read_jsonl, write_json


def to_chroma_metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    return {
        "chunk_id": chunk["chunk_id"],
        "manual_id": chunk["manual_id"],
        "page": int(chunk["page"]),
        "type": chunk["type"],
        "title_path": chunk.get("title_path", ""),
        "bbox_json": json.dumps(chunk.get("bbox", []), ensure_ascii=False),
        "linked_images_json": json.dumps(chunk.get("linked_images", []), ensure_ascii=False),
    }


class KnowledgeBaseBuilder:
    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()

    def build_from_pdfs(
        self,
        pdf_dir: str | Path | None = None,
        image_dir: str | Path | None = None,
        output_dir: str | Path | None = None,
        skip_index: bool = False,
    ) -> dict[str, Any]:
        paths = self.config.paths
        pdf_dir = Path(pdf_dir or paths.manuals_dir)
        image_dir = Path(image_dir or paths.images_dir)
        output_dir = Path(output_dir or paths.processed_dir)
        ensure_dir(output_dir)

        parser = PDFManualParser(image_dir=image_dir)
        chunks, manifest = parser.parse_dir(pdf_dir)
        parser.save_outputs(chunks, manifest, output_dir)

        if not skip_index:
            embedding_model = self.build_chroma_index(output_dir / "chunks.jsonl", output_dir / "chroma_db")
            manifest["vector_index"] = {
                "backend": "ChromaDB",
                "embedding_model": embedding_model,
                "collection_name": self.config.retrieval.collection_name,
            }
            write_json(output_dir / "manifest.json", manifest)

        return manifest

    def build_from_txt_manuals(
        self,
        source_dir: str | Path,
        image_dir: str | Path,
        output_dir: str | Path | None = None,
        skip_index: bool = False,
    ) -> dict[str, Any]:
        paths = self.config.paths
        output_dir = Path(output_dir or paths.processed_dir)
        ensure_dir(output_dir)

        parser = TextManualParser(image_dir=image_dir)
        chunks, manifest = parser.parse_dir(source_dir)
        parser.save_outputs(chunks, manifest, output_dir)

        if not skip_index:
            embedding_model = self.build_chroma_index(output_dir / "chunks.jsonl", output_dir / "chroma_db")
            manifest["vector_index"] = {
                "backend": "ChromaDB",
                "embedding_model": embedding_model,
                "collection_name": self.config.retrieval.collection_name,
            }
            write_json(output_dir / "manifest.json", manifest)

        return manifest

    def build_chroma_index(self, chunks_path: str | Path, chroma_dir: str | Path | None = None) -> str:
        try:
            import chromadb
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "ChromaDB and sentence-transformers are required for indexing. "
                "Install them with: pip install chromadb sentence-transformers"
            ) from exc

        chunks = read_jsonl(chunks_path)
        paths = self.config.paths
        model_path = paths.bge_model_dir if paths.bge_model_dir.exists() else "BAAI/bge-small-zh-v1.5"
        model_ref = str(model_path)
        if not chunks:
            return model_ref

        chroma_dir = ensure_dir(chroma_dir or paths.chroma_dir)
        embedder = SentenceTransformer(model_ref)

        documents = [chunk["text"] for chunk in chunks]
        embeddings = embedder.encode(documents, batch_size=32, normalize_embeddings=True).tolist()
        ids = [chunk["chunk_id"] for chunk in chunks]
        metadatas = [to_chroma_metadata(chunk) for chunk in chunks]

        client = chromadb.PersistentClient(path=str(chroma_dir))
        collection = client.get_or_create_collection(name=self.config.retrieval.collection_name)
        existing = collection.get(ids=ids, include=[])
        existing_ids = set(existing.get("ids", []))
        new_rows = [
            (row_id, doc, metadata, embedding)
            for row_id, doc, metadata, embedding in zip(ids, documents, metadatas, embeddings)
            if row_id not in existing_ids
        ]
        if not new_rows:
            return model_ref

        collection.add(
            ids=[row[0] for row in new_rows],
            documents=[row[1] for row in new_rows],
            metadatas=[row[2] for row in new_rows],
            embeddings=[row[3] for row in new_rows],
        )
        return model_ref
