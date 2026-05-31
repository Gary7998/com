from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.agent import CustomerServiceAgent


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run one multimodal customer-service question.")
    parser.add_argument("--query", required=True)
    parser.add_argument("--image", action="append", default=[])
    parser.add_argument("--use_vl_model", action="store_true")
    parser.add_argument("--output_json", default=None)
    args = parser.parse_args()

    agent = CustomerServiceAgent(use_vl_model=args.use_vl_model)
    result = agent.answer(args.query, image_paths=args.image or None)
    payload = {k: v for k, v in result.items() if k != "state"}
    text = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    if args.output_json:
        Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output_json).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
