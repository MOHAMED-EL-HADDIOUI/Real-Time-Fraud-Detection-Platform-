from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run_pipeline
from .sample_data import sample_transactions


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local fraud detection replay")
    parser.add_argument("--output-dir", default="artifacts", help="Directory for JSONL outputs and metrics")
    args = parser.parse_args()
    metrics = run_pipeline(sample_transactions(), Path(args.output_dir))
    print(metrics)


if __name__ == "__main__":
    main()
