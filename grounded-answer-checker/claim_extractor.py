"""Deterministic sentence and clause extraction for answer claims."""

from __future__ import annotations

import re

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+|\n+")
_MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_CLAUSE_BOUNDARY = re.compile(
    r"\s+(?:and|but|however|although|whereas)\s+", re.IGNORECASE
)


def _is_heading(line: str) -> bool:
    """Return whether a line is clearly formatted as a heading, not a claim."""
    stripped = line.strip()
    if not stripped:
        return True
    if _MARKDOWN_HEADING.match(stripped) or stripped.endswith(":"):
        return True
    return len(stripped.split()) <= 8 and stripped.isupper() and not re.search(
        r"[.!?]$", stripped
    )


def extract_claims(answer: str) -> list[str]:
    """Split an answer into non-empty sentences while preserving their wording."""
    claims: list[str] = []
    for line in answer.splitlines():
        if _is_heading(line):
            continue
        for segment in _SENTENCE_BOUNDARY.split(line.strip()):
            claim = segment.strip()
            if claim and not _MARKDOWN_HEADING.match(claim):
                claims.append(claim)
    return claims


def split_into_clauses(claim: str) -> list[str]:
    """Split a sentence into simple factual clauses for partial-support checks."""
    clauses = [part.strip(" ,;:") for part in _CLAUSE_BOUNDARY.split(claim)]
    return [part for part in clauses if part]
