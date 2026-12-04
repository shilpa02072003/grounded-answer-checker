"""Reproducible tests for extraction, verification, and the CLI output contract."""

import json

import pytest

from checker import InputError, _read_text_file, build_output
from claim_extractor import extract_claims
from examples import EXAMPLES
from verifier import Verdict, verify_answer, verify_claim


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda item: item["name"])
def test_required_examples(example: dict[str, str]) -> None:
    result = verify_claim(example["answer"], example["reference"])
    assert result.verdict.value == example["expected_verdict"]


def test_negated_claim_is_contradicted_by_positive_reference() -> None:
    result = verify_claim(
        "Customers do not need a receipt to request a return.",
        "Customers must provide the original purchase receipt to request a return.",
    )
    assert result.verdict is Verdict.CONTRADICTED
    assert result.evidence == "Customers must provide the original purchase receipt to request a return."


def test_positive_claim_is_contradicted_by_explicit_negative_reference() -> None:
    result = verify_claim(
        "Customers can receive a refund.",
        "Customers cannot receive a refund.",
    )
    assert result.verdict is Verdict.CONTRADICTED


def test_negation_in_an_unrelated_clause_is_not_a_contradiction() -> None:
    result = verify_claim(
        "Customers can request returns.",
        "Customers can request returns, but refunds are not guaranteed.",
    )
    assert result.verdict is Verdict.SUPPORTED


def test_negation_in_a_comma_separated_clause_is_not_a_contradiction() -> None:
    result = verify_claim(
        "Customers can request returns.",
        "Customers can request returns, refunds are not guaranteed.",
    )
    assert result.verdict is Verdict.SUPPORTED


def test_number_in_an_unrelated_clause_is_not_a_contradiction() -> None:
    result = verify_claim(
        "Refunds may take 60 days.",
        "Returns take 30 days, but refunds may take 60 days.",
    )
    assert result.verdict is Verdict.SUPPORTED


def test_same_negated_claim_is_not_reported_as_contradicted() -> None:
    result = verify_claim(
        "Customers cannot receive a refund.",
        "Customers cannot receive a refund.",
    )
    assert result.verdict is Verdict.SUPPORTED


def test_explicitly_conflicting_number_is_contradicted() -> None:
    result = verify_claim(
        "Customers can return products within 60 days.",
        "Customers can return products within 30 days.",
    )
    assert result.verdict is Verdict.CONTRADICTED


def test_unrelated_claim_is_not_supported() -> None:
    result = verify_claim(
        "The company provides free airport parking.",
        "Our company offers a 30-day return policy.",
    )
    assert result.verdict is Verdict.NOT_SUPPORTED
    assert result.evidence is None


def test_scattered_keyword_overlap_without_a_shared_relation_is_not_supported() -> None:
    result = verify_claim(
        "Customers request refunds.",
        "Customers discuss requests. Refund requests concern processing.",
    )
    assert result.verdict is Verdict.NOT_SUPPORTED


def test_empty_reference_is_rejected_by_verifier() -> None:
    with pytest.raises(ValueError, match="reference"):
        verify_claim("Customers may request a return.", " ")


def test_empty_answer_produces_no_claims() -> None:
    assert verify_answer(" \n ", "A 30-day return policy is available.") == []


def test_multiple_claims_are_processed_independently() -> None:
    results = verify_answer(
        "Customers can request a return within 30 days. Customers receive a 50% discount.",
        "Our company offers a 30-day return policy. Customers must provide a receipt to request a return.",
    )
    assert [result.verdict for result in results] == [
        Verdict.SUPPORTED,
        Verdict.NOT_SUPPORTED,
    ]


def test_claim_extraction_skips_heading_and_preserves_claim_text() -> None:
    assert extract_claims("# Policy summary\nReturns are accepted.\n\nDETAILS") == [
        "Returns are accepted."
    ]


def test_evidence_is_an_exact_reference_sentence() -> None:
    reference = "Our company offers a 30-day return policy. Customers must provide the original purchase receipt to request a return."
    result = verify_claim("Customers can request a return within 30 days.", reference)
    assert result.verdict is Verdict.SUPPORTED
    assert result.evidence is not None
    assert all(sentence in reference for sentence in result.evidence.split(". ") if sentence)


def test_output_contains_required_json_fields_and_counts() -> None:
    output = build_output(
        "Our company offers a 30-day return policy. Customers may request a return.",
        "Customers may request a return within 30 days.",
    )
    encoded = json.dumps(output)
    decoded = json.loads(encoded)
    assert set(decoded) == {"overall_summary", "results"}
    assert decoded["overall_summary"]["total_claims"] == 1
    assert decoded["overall_summary"]["supported"] == 1
    assert set(decoded["results"][0]) == {"claim", "verdict", "evidence", "explanation"}


def test_empty_file_is_rejected(tmp_path) -> None:
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text(" \n", encoding="utf-8")
    with pytest.raises(InputError, match="empty"):
        _read_text_file(str(empty_file), "Reference")


def test_missing_or_unsupported_file_is_rejected(tmp_path) -> None:
    with pytest.raises(InputError, match="does not exist"):
        _read_text_file(str(tmp_path / "missing.txt"), "Reference")
    unsupported = tmp_path / "reference.md"
    unsupported.write_text("not supported", encoding="utf-8")
    with pytest.raises(InputError, match=".txt"):
        _read_text_file(str(unsupported), "Reference")
