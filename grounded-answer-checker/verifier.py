"""Explainable, rule-based claim verification against reference sentences."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from claim_extractor import split_into_clauses, extract_claims


class Verdict(str, Enum):
    """Possible outcomes; CONTRADICTED is distinct from missing evidence."""

    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    NOT_SUPPORTED = "NOT_SUPPORTED"
    CONTRADICTED = "CONTRADICTED"


@dataclass(frozen=True)
class VerificationResult:
    claim: str
    verdict: Verdict
    evidence: str | None
    explanation: str

    def to_dict(self) -> dict[str, str | None]:
        """Return the stable JSON-compatible result shape."""
        return {
            "claim": self.claim,
            "verdict": self.verdict.value,
            "evidence": self.evidence,
            "explanation": self.explanation,
        }


_STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "however", "although", "whereas",
    "is", "are", "was", "were", "be", "been", "being", "am", "do", "does",
    "did", "has", "have", "had", "can", "could", "may", "might", "must",
    "shall", "should", "will", "would", "to", "of", "in", "on", "at", "by",
    "for", "from", "with", "within", "after", "before", "during", "as", "if",
    "then", "than", "that", "this", "these", "those", "it", "its", "they",
    "them", "their", "we", "our", "you", "your", "i", "he", "she", "who",
    "what", "which", "when", "where", "while", "not", "no", "never", "without",
    "cannot", "cant", "wont", "dont", "doesnt", "isnt", "arent", "wasnt", "werent",
    "very", "more", "most", "some", "any", "all", "each", "every", "only",
    "also", "into", "up", "out", "about", "there", "here", "per", "than",
}
_NEGATION_WORDS = {
    "not", "no", "never", "cannot", "cant", "wont", "dont", "doesnt", "isnt",
    "arent", "wasnt", "werent", "without", "neither", "nor",
}
_TOKEN_PATTERN = re.compile(r"\d+(?:\.\d+)?%?|[a-z]+", re.IGNORECASE)
_NON_FACTIVE_TIME_WORDS = {"day", "week", "month", "year", "hour", "minute"}
_GENERIC_CONTRADICTION_TERMS = _NON_FACTIVE_TIME_WORDS | {
    "customer", "company", "take", "use", "get", "make", "have",
}
_SOURCE_CLAUSE_BOUNDARY = re.compile(
    r";|,\s+(?=[A-Za-z][A-Za-z'-]*\s+(?:is|are|was|were|can|cannot|must|may|might|will|would|do|does|did|has|have|had)\b)",
    re.IGNORECASE,
)


def _stem(token: str) -> str:
    """Apply deliberately small normalization for common English inflections."""
    if token.isdigit() or re.fullmatch(r"\d+(?:\.\d+)?%", token):
        return token
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        base = token[:-3]
        if len(base) > 2 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokens(text: str, *, include_stop_words: bool = False) -> list[str]:
    tokens = [_stem(token.lower()) for token in _TOKEN_PATTERN.findall(text)]
    if include_stop_words:
        return tokens
    return [token for token in tokens if token not in _STOP_WORDS]


def _negated(text: str) -> bool:
    words = [token.lower().replace("'", "") for token in re.findall(r"[a-zA-Z']+", text)]
    for index, word in enumerate(words):
        if word == "not" and words[index + 1 : index + 2] == ["only"]:
            continue
        if word in _NEGATION_WORDS:
            return True
    return False


def _number_tokens(tokens: list[str]) -> set[str]:
    return {token for token in tokens if re.fullmatch(r"\d+(?:\.\d+)?%?", token)}


def _candidate_evidence(clause: str, reference_sentences: list[str]) -> list[tuple[str, set[str]]]:
    """Find source sentences with multiple meaningful terms in common."""
    claim_tokens = set(_tokens(clause))
    claim_non_numbers = claim_tokens - _number_tokens(list(claim_tokens))
    candidates: list[tuple[str, set[str]]] = []
    for sentence in reference_sentences:
        source_tokens = set(_tokens(sentence))
        overlap = claim_tokens & source_tokens
        # One generic/shared word is never enough to count as evidence.
        if len(overlap) >= 2 or (len(claim_non_numbers) == 1 and len(overlap) == 1):
            candidates.append((sentence, source_tokens))
    return candidates


def _select_evidence(clause: str, candidates: list[tuple[str, set[str]]]) -> tuple[list[str], float, int]:
    """Greedily select source sentences that cover the most claim terms."""
    claim_tokens = set(_tokens(clause))
    if not claim_tokens:
        return [], 0.0, 0

    remaining = list(candidates)
    chosen: list[str] = []
    covered: set[str] = set()
    while remaining:
        best = max(remaining, key=lambda item: len((item[1] & claim_tokens) - covered))
        newly_covered = (best[1] & claim_tokens) - covered
        if not newly_covered:
            break
        chosen.append(best[0])
        covered.update(newly_covered)
        remaining.remove(best)
        if covered == claim_tokens:
            break
    return chosen, len(covered) / len(claim_tokens), len(covered)


def _has_anchor_phrase(clause: str, candidates: list[tuple[str, set[str]]]) -> bool:
    """Require a shared adjacent content-term pair, not just broad word overlap."""
    claim_tokens = _tokens(clause)
    claim_set = set(claim_tokens)
    meaningful_pairs = [
        (claim_tokens[index], claim_tokens[index + 1])
        for index in range(len(claim_tokens) - 1)
        if any(
            not token.isdigit()
            and not re.fullmatch(r"\d+(?:\.\d+)?%", token)
            and token not in _NON_FACTIVE_TIME_WORDS
            for token in claim_tokens[index : index + 2]
        )
    ]
    for sentence, _ in candidates:
        source_tokens = _tokens(sentence)
        if any(
            source_tokens[index : index + 2] == list(pair)
            for pair in meaningful_pairs
            for index in range(len(source_tokens) - 1)
        ):
            return True
        # A date tied directly to an action (e.g. "30-day return") is an anchor
        # even when the answer expresses the same relation in a different order.
        for index in range(len(source_tokens) - 2):
            window = source_tokens[index : index + 3]
            numbers = [token for token in window if token.isdigit()]
            time_words = [token for token in window if token in _NON_FACTIVE_TIME_WORDS]
            actions = [
                token for token in window
                if token not in numbers and token not in time_words
            ]
            if len(numbers) == 1 and len(time_words) == 1 and actions and set(window) <= claim_set:
                return True
    return False


def _find_contradiction(clause: str, candidates: list[tuple[str, set[str]]]) -> str | None:
    """Detect only direct polarity reversals or conflicting explicit numbers."""
    claim_tokens = set(_tokens(clause))
    claim_anchor = claim_tokens - _number_tokens(list(claim_tokens))
    claim_numbers = _number_tokens(list(claim_tokens))
    for sentence, _ in candidates:
        source_segments = _SOURCE_CLAUSE_BOUNDARY.split(sentence)
        for segment in source_segments:
            for evidence_clause in split_into_clauses(segment):
                source_tokens = set(_tokens(evidence_clause))
                source_anchor = source_tokens - _number_tokens(list(source_tokens))
                shared_anchor = (claim_anchor & source_anchor) - _GENERIC_CONTRADICTION_TERMS
                if len(shared_anchor) < 2:
                    continue
                # Compare polarity and values only within the matching source clause.
                if _negated(clause) != _negated(evidence_clause):
                    return sentence
                source_numbers = _number_tokens(list(source_tokens))
                if claim_numbers and source_numbers and claim_numbers.isdisjoint(source_numbers):
                    # Numeric mismatch is treated as contradiction only with a shared relation.
                    return sentence
    return None


def verify_claim(claim: str, reference: str) -> VerificationResult:
    """Classify one claim using clause coverage and explicit conflict checks."""
    if not reference.strip():
        raise ValueError("reference text must not be empty")
    reference_sentences = extract_claims(reference)
    clauses = split_into_clauses(claim)
    supported_clauses: list[tuple[str, list[str]]] = []
    partial_clauses: list[tuple[str, list[str]]] = []

    for clause in clauses:
        candidates = _candidate_evidence(clause, reference_sentences)
        contradiction = _find_contradiction(clause, candidates)
        if contradiction:
            return VerificationResult(
                claim=claim,
                verdict=Verdict.CONTRADICTED,
                evidence=contradiction,
                explanation="The reference explicitly states a conflicting polarity or value.",
            )
        selected, coverage, covered_count = _select_evidence(clause, candidates)
        # A complete clause needs broad term coverage; lesser overlap is only partial
        # when at least two substantive claim terms are established.
        if coverage >= 0.70 and covered_count >= 2 and _has_anchor_phrase(clause, candidates):
            supported_clauses.append((clause, selected))
        elif (
            coverage >= 0.55
            and covered_count >= 2
            and _has_anchor_phrase(clause, candidates)
        ):
            partial_clauses.append((clause, selected))

    if clauses and len(supported_clauses) == len(clauses):
        evidence_sentences = _unique_in_order(
            sentence for _, selected in supported_clauses for sentence in selected
        )
        return VerificationResult(
            claim=claim,
            verdict=Verdict.SUPPORTED,
            evidence=" ".join(evidence_sentences) if evidence_sentences else None,
            explanation="The reference contains matching details for each extracted clause.",
        )

    established = supported_clauses + partial_clauses
    if established:
        evidence_sentences = _unique_in_order(
            sentence for _, selected in established for sentence in selected
        )
        return VerificationResult(
            claim=claim,
            verdict=Verdict.PARTIALLY_SUPPORTED,
            evidence=" ".join(evidence_sentences) if evidence_sentences else None,
            explanation=(
                "The reference supports some details, but at least one other detail is "
                "missing or not established."
            ),
        )

    return VerificationResult(
        claim=claim,
        verdict=Verdict.NOT_SUPPORTED,
        evidence=None,
        explanation="The claim could not be verified from the supplied reference; this is not a contradiction.",
    )


def _unique_in_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def verify_answer(answer: str, reference: str) -> list[VerificationResult]:
    """Extract and independently verify each sentence in an answer."""
    return [verify_claim(claim, reference) for claim in extract_claims(answer)]
