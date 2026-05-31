from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class PathConfig:
    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    manuals_dir: Path = PROJECT_ROOT / "data" / "manuals"
    images_dir: Path = PROJECT_ROOT / "data" / "images"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"
    chroma_dir: Path = PROJECT_ROOT / "data" / "processed" / "chroma_db"
    eval_logs_dir: Path = PROJECT_ROOT / "data" / "processed" / "eval_logs"
    prompts_dir: Path = PROJECT_ROOT / "prompts"
    models_dir: Path = PROJECT_ROOT / "models"
    qwen_model_dir: Path = PROJECT_ROOT / "models" / "Qwen2.5-VL-7B-Instruct"
    bge_model_dir: Path = PROJECT_ROOT / "models" / "bge-small-zh-v1.5"


@dataclass
class RetrievalConfig:
    collection_name: str = "manual_chunks"
    top_k: int = 6
    candidate_top_k: int = 12
    evidence_top_k: int = 5
    min_answer_score: float = 0.25
    relative_score_floor: float = 0.55
    vector_weight: float = 0.70
    title_keyword_weight: float = 0.15
    image_caption_weight: float = 0.10
    same_page_weight: float = 0.05


@dataclass
class GenerationConfig:
    load_in_4bit: bool = True
    min_pixels: int = 256 * 28 * 28
    max_pixels: int = 512 * 28 * 28          # 降低分辨率加速视觉编码
    max_new_tokens: int = 512                 # 降低生成长度加速推理
    temperature: float = 0.2


@dataclass
class AppConfig:
    paths: PathConfig = field(default_factory=PathConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)

