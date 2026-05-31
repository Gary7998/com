#!/usr/bin/env bash
set -euo pipefail

python run_build_kb.py \
  --pdf_dir "${PDF_DIR:-data/manuals}" \
  --image_dir "${IMAGE_DIR:-data/images}" \
  --output_dir "${OUTPUT_DIR:-data/processed}" \
  "$@"

