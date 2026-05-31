from __future__ import annotations

import argparse
import json
import sys

from src.agent import IntentAnalyzer
from src.config import AppConfig
from src.vl_client import VLClient


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run Qwen2.5-VL multimodal intent analysis.")
    parser.add_argument("--query", required=True)
    parser.add_argument("--image", action="append", default=[])
    args = parser.parse_args()

    config = AppConfig()
    vl_client = VLClient(config.paths.qwen_model_dir, config.generation)
    analyzer = IntentAnalyzer(config, vl_client)
    result = analyzer.analyze(args.query, image_paths=args.image or None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

