# Grounded or Not

A lightweight command-line checker that compares individual claims in an AI-generated answer with a supplied reference text. It uses deterministic Python text processing only—no LLM, external API, or network access.

## Problem

Customer-support answers can include details not established by a company policy. This tool surfaces what appears supported, partially supported, unsupported, or explicitly contradicted by the supplied text. It is an explainable screening aid, not a semantic fact-checker.

## Features

- Reads UTF-8 `.txt` reference and answer files.
- Splits answers into sentence-level claims and checks clauses independently.
- Returns reproducible JSON with counts, explanations, and verbatim source sentences.
- Distinguishes missing evidence (`NOT_SUPPORTED`) from a direct polarity or number conflict (`CONTRADICTED`).
- Reports clear input errors and uses non-zero exit codes for failures.
- Uses only the Python standard library at runtime.

## Technology

- Python 3.10+
- pytest for automated tests
- Standard-library `argparse`, `pathlib`, `re`, `json`, and `dataclasses`

## Project structure

```text
.
├── checker.py          # CLI, file validation, JSON output
├── claim_extractor.py  # Sentence and clause extraction
├── verifier.py         # Evidence matching and verdict rules
├── examples.py         # Three required self-written scenarios
├── test_checker.py     # Automated tests
├── reference.txt       # Sample reference input
├── answer.txt          # Sample answer input
├── requirements.txt    # pytest test dependency
├── README.md
└── .gitignore
```

## Installation

Use Python 3.10 or newer. Runtime dependencies are from the standard library. Install pytest for the test suite. On Windows, use the Python launcher; on macOS/Linux, use `python3`:

```powershell
py -m pip install -r requirements.txt
```

```shell
python3 -m pip install -r requirements.txt
```

## Run

From the project directory, use the Windows launcher or `python3` on macOS/Linux:

```powershell
py checker.py --reference reference.txt --answer answer.txt
```

```shell
python3 checker.py --reference reference.txt --answer answer.txt
```

Both arguments must point to UTF-8 `.txt` files with non-empty contents. JSON is printed to stdout; input and execution errors go to stderr. Input errors exit with status 2; unexpected verification errors exit with status 1.

## Example input and output

The included sample reference says the company offers a 30-day return policy and requires the original receipt. The sample answer contains one supported claim, one unsupported reward claim, and one mixed return/refund claim. Running the command above returns JSON in this shape (evidence and explanations are derived from the files):

```json
{
  "overall_summary": {
    "total_claims": 3,
    "supported": 1,
    "partially_supported": 1,
    "not_supported": 1,
    "contradicted": 0
  },
  "results": [
    {
      "claim": "Customers can request a return within 30 days.",
      "verdict": "SUPPORTED",
      "evidence": "Our company offers a 30-day return policy. Customers must provide the original purchase receipt to request a return.",
      "explanation": "The reference contains matching details for each extracted clause."
    },
    {
      "claim": "Customers receive a 50% discount on their next purchase after returning an item.",
      "verdict": "NOT_SUPPORTED",
      "evidence": null,
      "explanation": "The claim could not be verified from the supplied reference; this is not a contradiction."
    },
    {
      "claim": "Customers can return products within 30 days and receive an instant full refund.",
      "verdict": "PARTIALLY_SUPPORTED",
      "evidence": "Our company offers a 30-day return policy. Customers must provide the original purchase receipt to request a return.",
      "explanation": "The reference supports some details, but at least one other detail is missing or not established."
    }
  ]
}
```

The `evidence` values above are the exact reference sentences selected by the checker, joined with a space where more than one sentence is needed.

## Verdicts

- `SUPPORTED`: Each extracted clause meets the coverage and direct relation-anchor checks against selected reference sentences.
- `PARTIALLY_SUPPORTED`: At least one clause has substantial evidence, while another clause or detail does not meet the supported threshold.
- `NOT_SUPPORTED`: The checker found insufficient evidence. This does **not** mean the claim is false.
- `CONTRADICTED`: The checker found an explicit polarity reversal (for example, “can” versus “cannot”) or a differing number within a matched source clause, with at least two specific shared terms. Generic terms and time units do not establish contradiction context. This category is intentionally narrow.

## Design and verification approach

1. `claim_extractor.py` splits on sentence-ending punctuation followed by whitespace, and on line breaks. It omits Markdown headings, short all-uppercase headings, and colon-terminated heading lines. It also splits clauses at simple conjunctions such as “and”, “but”, and “however” for partial-support checks.
2. `verifier.py` lowercases and tokenizes text, removes a small stop-word list, and applies a small set of common plural/inflection normalizations. Candidate evidence sentences must share at least two meaningful terms with the claim, except single-content-token claims may use one overlap. Greedy evidence selection tries to cover the claim's terms while returning only actual source sentences.
3. Coverage is necessary but not sufficient: a clause must also share a direct adjacent content phrase (or a tightly linked number/time/action phrase such as “30-day return”) with source evidence. A clause is considered supported only when at least 70% of its remaining tokens (and at least two terms) are covered and this relation anchor is present. A clause with at least 55% coverage, two terms, and an anchor may count toward partial support. Scattered keyword overlap alone cannot establish support; explicit polarity or numeric conflicts take precedence.
4. Verdicts are calculated independently for each answer sentence. The original sentence is retained as `claim`; source evidence is quoted from the reference without rewriting.

The required example scenarios are stored in `examples.py` and checked by pytest; they are not hardcoded into the verification logic.

## Tests

```powershell
py -m pytest -v
```

```shell
python3 -m pytest -v
```

The suite covers all mandatory examples, empty inputs, independent claims, output fields, exact source evidence, unrelated claims, negation, explicit polarity conflicts, and conflicting numbers.

## Limitations

This is deliberately deterministic and lightweight, not full natural-language understanding. It may miss valid paraphrases or make mistakes when words overlap but the relationships differ. Simple suffix normalization and clause splitting can also misread unusual grammar, abbreviations, headings, exceptions, or scope (for example, negation with complex wording). The thresholds are heuristics rather than calibrated confidence scores. `CONTRADICTED` is limited to recognizable negation and numeric conflicts; other forms of contradiction are generally left `NOT_SUPPORTED` or `PARTIALLY_SUPPORTED`. Always review the cited evidence before relying on a verdict.

## Possible next improvement

With more development time, add a larger, reviewed suite of adversarial examples and tune these conservative rules against it before considering any richer semantic method.
