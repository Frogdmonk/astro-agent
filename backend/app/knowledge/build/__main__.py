"""CLI: python -m app.knowledge.build [--source DIR] [--out DIR] (run from backend/)."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .build import build_knowledge_base

PROJECT_ROOT = Path(__file__).resolve().parents[4]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the agent-facing markdown knowledge base.")
    parser.add_argument("--source", type=Path, default=PROJECT_ROOT / "ASTROLOGY_KNOWLEDGE_BASE")
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "knowledge_base")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stats = build_knowledge_base(args.source, args.out)
    print(json.dumps(stats, indent=1))  # CLI output, not logging


if __name__ == "__main__":
    main()
