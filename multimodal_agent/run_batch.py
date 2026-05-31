from __future__ import annotations

import argparse

from src.config import AppConfig
from src.evaluator import BatchEvaluator


def main() -> None:
    config = AppConfig()
    parser = argparse.ArgumentParser(description="Run batch CSV generation.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--log_dir", default=str(config.paths.eval_logs_dir))
    parser.add_argument("--use_vl_model", action="store_true")
    args = parser.parse_args()

    count = BatchEvaluator(config, use_vl_model=args.use_vl_model).run_csv(
        input_path=args.input,
        output_path=args.output,
        log_dir=args.log_dir,
    )
    print(f"Generated {count} rows: {args.output}")


if __name__ == "__main__":
    main()

