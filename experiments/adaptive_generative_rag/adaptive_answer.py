"""Adaptive intent and grounded claim validation for the isolated RAG experiment."""
from __future__ import annotations

import re
from typing import Iterable


def answer_intent(question: str) -> str:
    text = " ".join(str(question or "").split()).lower()
    if re.search(r"\b(?:every|each|all (?:models?|vehicles?)|universally)\b", text):
        return "direct"
    if re.search(r"\b(?:compare|comparison|versus|vs\.?|difference|similarities|which .* (?:better|safer|different))\b", text):
        return "comparison"
    if re.search(r"\b(?:explain|how (?:does|do|would)|why|meaning|works?|work|relationship|significance|practical)\b", text):
        return "explanation"
    if re.search(r"\b(?:synthesize|combine|combining|based on both|from multiple|together)\b", text):
        return "synthesis"
    return "direct"


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\b\d+(?:[.,]\d+)?(?:\s*(?:mph|km/h|seconds?|minutes?|hours?|days?|years?|miles?|km|metres?|meters?|feet|ft|lb\.?\s*ft|n[ .]?m))?\b", text.lower()))


def validate_claim(
    claim: dict,
    evidence: dict,
    manual_by_id: dict,
    allowed_manual_ids: Iterable[str],
) -> dict | None:
    text = str(claim.get("text") or "").strip()
    source_ids = claim.get("source_ids")
    if not text or not isinstance(source_ids, list) or not source_ids:
        return None
    valid_ids = []
    source_text = []
    allowed = set(allowed_manual_ids)
    for source_id in dict.fromkeys(source_ids):
        source = evidence.get(source_id)
        if not source or source["manual_id"] not in allowed:
            return None
        valid_ids.append(source_id)
        source_text.append(source["text"])
    combined_source = "\n".join(source_text)

    claim_numbers = numbers(text)
    source_numbers = numbers(combined_source)
    if claim_numbers - source_numbers:
        return None

    negation_claim = re.search(r"\b(?:does not|do not|cannot|can not|never|no longer|not)\b", text, re.I)
    if negation_claim and not re.search(r"\b(?:does not|do not|cannot|can not|never|no longer|not)\b", combined_source, re.I):
        return None

    claim_terms = set(re.findall(r"[a-z]{4,}", text.lower()))
    source_terms = set(re.findall(r"[a-z]{4,}", combined_source.lower()))
    if claim_terms and len(claim_terms & source_terms) < 2:
        return None
    return {"text": text, "source_ids": valid_ids}
