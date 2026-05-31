from __future__ import annotations

import argparse

from src.build_kb import KnowledgeBaseBuilder
from src.config import AppConfig


def main() -> None:
    config = AppConfig()
    parser = argparse.ArgumentParser(description="Build PDF manual knowledge base.")
    parser.add_argument("--pdf_dir", default=str(config.paths.manuals_dir))
    parser.add_argument("--source_dir", default=None, help="Directory containing TXT manual files.")
    parser.add_argument("--image_dir", default=str(config.paths.images_dir))
    parser.add_argument("--output_dir", default=str(config.paths.processed_dir))
    parser.add_argument("--source_type", choices=["pdf", "txt"], default="pdf")
    parser.add_argument("--skip_index", action="store_true", help="Only parse PDFs; do not build ChromaDB index.")
    args = parser.parse_args()

    builder = KnowledgeBaseBuilder(config)
    if args.source_type == "txt":
        if not args.source_dir:
            parser.error("--source_dir is required when --source_type txt")
        manifest = builder.build_from_txt_manuals(
            source_dir=args.source_dir,
            image_dir=args.image_dir,
            output_dir=args.output_dir,
            skip_index=args.skip_index,
        )
    else:
        manifest = builder.build_from_pdfs(
            pdf_dir=args.pdf_dir,
            image_dir=args.image_dir,
            output_dir=args.output_dir,
            skip_index=args.skip_index,
        )
    print(f"Built knowledge base: {manifest['manual_count']} manuals, {manifest['chunk_count']} chunks")


if __name__ == "__main__":
    main()
