"""Command-line interface for Grounded or Not."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from verifier import Verdict, verify_answer


class InputError(Exception):
    """Raised when input files cannot be used for verification."""


def _read_text_file(path_value: str, label: str) -> str:
    path = Path(path_value)
    if path.suffix.lower() != ".txt":
        raise InputError(f"{label} must be a .txt file: {path_value}")
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise InputError(f"{label} file does not exist: {path_value}") from exc
    except IsADirectoryError as exc:
        raise InputError(f"{label} path is a directory, not a file: {path_value}") from exc
    except (OSError, UnicodeError, ValueError) as exc:
        raise InputError(f"Could not read {label} file '{path_value}': {exc}") from exc
    if not text.strip():
        raise InputError(f"{label} file is empty: {path_value}")
    return text


def build_output(reference: str, answer: str) -> dict[str, object]:
    """Return the stable aggregate JSON object for a pair of text inputs."""
    results = verify_answer(answer, reference)
    counts = {verdict.value.lower(): 0 for verdict in Verdict}
    for result in results:
        counts[result.verdict.value.lower()] += 1
    summary: dict[str, int] = {"total_claims": len(results)}
    summary.update(counts)
    return {
        "overall_summary": summary,
        "results": [result.to_dict() for result in results],
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Read input files, print JSON to stdout, and report input errors to stderr."""
    parser = argparse.ArgumentParser(
        description="Check whether answer claims are grounded in a reference text file."
    )
    parser.add_argument("--reference", required=True, help="Path to the reference .txt file")
    parser.add_argument("--answer", required=True, help="Path to the answer .txt file")
    args = parser.parse_args(argv)

    try:
        reference = _read_text_file(args.reference, "Reference")
        answer = _read_text_file(args.answer, "Answer")
        output = build_output(reference, answer)
    except InputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # Keep unexpected runtime failures clear for CLI users.
        print(f"Error: verification failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
