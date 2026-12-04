"""Self-written required examples for the three core verdict categories."""

EXAMPLES: list[dict[str, str]] = [
    {
        "name": "supported return window",
        "reference": (
            "Our company offers a 30-day return policy. Customers must provide the "
            "original purchase receipt to request a return."
        ),
        "answer": "Customers can request a return within 30 days.",
        "expected_verdict": "SUPPORTED",
    },
    {
        "name": "unsupported reward",
        "reference": (
            "Our company offers a 30-day return policy. Customers must provide the "
            "original purchase receipt to request a return."
        ),
        "answer": "Customers receive a 50% discount on their next purchase after returning an item.",
        "expected_verdict": "NOT_SUPPORTED",
    },
    {
        "name": "partly established refund promise",
        "reference": (
            "Our company offers a 30-day return policy. Customers must provide the "
            "original purchase receipt to request a return."
        ),
        "answer": "Customers can return products within 30 days and receive an instant full refund.",
        "expected_verdict": "PARTIALLY_SUPPORTED",
    },
]
