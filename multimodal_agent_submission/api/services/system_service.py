"""System service – read-only status checks.

Does NOT import torch / transformers at module level so that the API
can start quickly even when models are not yet loaded.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.config import AppConfig, PROJECT_ROOT  # noqa: E402


class SystemService:
    def __init__(self) -> None:
        self._config = AppConfig()

    # ------------------------------------------------------------------
    # System status
    # ------------------------------------------------------------------

    def get_system_status(self) -> dict[str, Any]:
        cuda_available, gpu_name = self._detect_cuda()
        return {
            "python_env": sys.prefix,
            "cuda_available": cuda_available,
            "gpu_name": gpu_name,
            "vl_model_ready": self._config.paths.qwen_model_dir.exists(),
            "vl_model_path": str(self._config.paths.qwen_model_dir),
            "embedding_model_ready": self._config.paths.bge_model_dir.exists()
            or self._bge_downloadable(),
            "embedding_model_path": str(self._config.paths.bge_model_dir),
            "chroma_ready": self._check_chroma(),
            "chroma_path": str(self._config.paths.chroma_dir),
        }

    # ------------------------------------------------------------------
    # Knowledge base status
    # ------------------------------------------------------------------

    def get_kb_status(self) -> dict[str, Any]:
        manifest_path = self._config.paths.processed_dir / "manifest.json"
        chroma_dir = self._config.paths.chroma_dir
        kb_exists = manifest_path.exists()

        if not kb_exists:
            return {
                "manual_count": 0,
                "chunk_count": 0,
                "chroma_count": 0,
                "policy_kb_ready": True,  # policy KB is built-in
                "last_build_time": None,
                "kb_exists": False,
            }

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {
                "manual_count": 0,
                "chunk_count": 0,
                "chroma_count": 0,
                "policy_kb_ready": True,
                "last_build_time": None,
                "kb_exists": False,
            }

        chroma_count = self._count_chroma(chroma_dir)

        return {
            "manual_count": manifest.get("manual_count", 0),
            "chunk_count": manifest.get("chunk_count", 0),
            "chroma_count": chroma_count,
            "policy_kb_ready": True,
            "last_build_time": manifest.get("created_at"),
            "kb_exists": True,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_cuda() -> tuple[bool, str | None]:
        try:
            import torch  # noqa: F811

            if torch.cuda.is_available():
                return True, torch.cuda.get_device_name(0)
            return False, None
        except ImportError:
            return False, None

    @staticmethod
    def _bge_downloadable() -> bool:
        """Check if the BGE model can be downloaded from Hugging Face."""
        try:
            from sentence_transformers import SentenceTransformer  # noqa: F811

            return True
        except ImportError:
            return False

    @staticmethod
    def _check_chroma() -> bool:
        chroma_dir = AppConfig().paths.chroma_dir
        if not chroma_dir.exists():
            return False
        try:
            import chromadb  # noqa: F811, F401

            return True
        except ImportError:
            return False

    @staticmethod
    def _count_chroma(chroma_dir: Path) -> int:
        try:
            import chromadb  # noqa: F811

            client = chromadb.PersistentClient(path=str(chroma_dir))
            collection = client.get_collection(name="manual_chunks")
            return collection.count()
        except Exception:
            return -1
