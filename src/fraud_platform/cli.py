from __future__ import annotations

import argparse
from pathlib import Path

from .config import settings
from .feedback import read_labels
from .pipeline import run_pipeline
from .sample_data import sample_transactions


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local fraud detection replay")
    parser.add_argument("--output-dir", default="artifacts", help="Directory for JSONL outputs and metrics")
    parser.add_argument(
        "--feedback-file",
        default=None,
        help="Feedback JSONL to merge into labeled.jsonl (default: FRAUD_FEEDBACK_PATH)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from <output-dir>/stream_checkpoint instead of replaying from scratch",
    )
    args = parser.parse_args()

    feedback_path = Path(args.feedback_file) if args.feedback_file else Path(settings.feedback_path)
    labels = read_labels(feedback_path)
    metrics = run_pipeline(sample_transactions(), Path(args.output_dir), labels=labels, resume=args.resume)
    print(metrics)


if __name__ == "__main__":
    main()
