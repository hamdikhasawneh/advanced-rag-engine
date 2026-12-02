"""Local, per-manual evidence selector for saved retrieval candidates."""
from __future__ import annotations

import re
import time
import unicodedata
from typing import Any


_STOP = {
    "a", "about", "after", "all", "an", "and", "are", "as", "at", "be",
    "both", "by", "can", "compare", "could", "do", "does", "each", "for",
    "from", "how", "i", "in", "is", "it", "my", "of", "on", "or", "the",
    "then", "this", "to", "what", "when", "where", "which", "with", "you",
    "your",
}
_GROUPS = (
    {"activate", "activates", "turn", "turns", "switch", "switches"},
    {"brake", "brakes", "braking"},
    {"detect", "detects", "sense", "senses", "monitor", "monitors"},
    {"entry", "entries", "option", "options", "menu", "menus"},
    {"lock", "locks", "locked", "locking"},
    {"manual", "manually"},
    {"mirror", "mirrors"},
    {"passenger", "passengers", "occupant", "occupants"},
    {"press", "presses", "pressing", "push", "pushes"},
    {"rotary", "rotate", "rotates", "knob"},
    {"select", "selects", "selecting", "choose", "chooses"},
    {"temperature", "temperatures", "degree", "degrees"},
    {"visibility", "visible"},
)
_WORD = re.compile(r"[a-z0-9]+", re.I)


def _words(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    words = {item for item in _WORD.findall(text) if item not in _STOP}
    for group in _GROUPS:
        if words.intersection(group):
            words.update(group)
    return words


def _canonical_vehicle_tokens(evidence: dict[str, dict[str, Any]]) -> set[str]:
    result: set[str] = set()
    for unit in evidence.values():
        result.update(_words(unit.get("vehicle", "")))
    return result


def _intent_guard(question: str, unit: dict[str, Any]) -> bool:
    question_words = _words(question)
    text = (unit.get("section", "") + " " + unit.get("text", "")).casefold()
    if "cruise" in question_words and "cruise" not in text:
        return False
    if {"poor", "visibility"}.issubset(question_words):
        if not any(term in text for term in ("visibility", "manually", "steering wheel")):
            return False
    if {"temperature", "mirror"}.issubset(question_words):
        if "heated" not in text or "mirror" not in text:
            return False
    if {"instrument", "cluster"}.issubset(question_words) and "cluster" not in text:
        return False
    if {"tailgate", "touch"}.issubset(question_words) and "tailgate" in text:
        if "touch" not in text and "walk away" not in text:
            return False
    return True


def select_evidence(record: dict[str, Any]) -> dict[str, Any]:
    """Select relevant candidates without allowing a passage to change manual scope."""
    started = time.perf_counter()
    route = record["route"]
    route_ids = list(route["manual_ids"])
    evidence = record.get("retrieval", {}).get("evidence", {})
    vehicle_words = _canonical_vehicle_tokens(evidence)
    question_tokens = _words(route["query"]) - vehicle_words
    if not question_tokens:
        return {
            "manuals": {},
            "refused": route_ids,
            "seconds": time.perf_counter() - started,
            "reason": "No discriminative question terms.",
        }

    by_manual: dict[str, list[dict[str, Any]]] = {doc: [] for doc in route_ids}
    for source_id, unit in evidence.items():
        manual_id = unit.get("manual_id")
        if manual_id not in by_manual:
            continue
        if not _intent_guard(route["query"], unit):
            continue
        text = f"{unit.get('section', '')} {unit.get('text', '')}"
        passage_tokens = _words(text)
        matched = question_tokens.intersection(passage_tokens)
        coverage = len(matched) / max(1, len(question_tokens))
        section_matches = len(
            question_tokens.intersection(_words(unit.get("section", "")))
        )
        score = coverage + min(section_matches, 3) * 0.06
        if coverage >= 0.30 or section_matches >= 2:
            by_manual[manual_id].append({
                "source_id": source_id,
                "score": round(score, 4),
                "matched_terms": sorted(matched),
                "manual_id": manual_id,
            })

    manuals: dict[str, dict[str, Any]] = {}
    refused: list[str] = []
    for manual_id in route_ids:
        rows = sorted(
            by_manual[manual_id],
            key=lambda row: (-row["score"], row["source_id"]),
        )
        # A small cap retains cross-part evidence without flooding the next stage.
        selected = rows[:4]
        if selected:
            manuals[manual_id] = {
                "supported": True,
                "source_ids": [row["source_id"] for row in selected],
                "reason": "Passage anchors match this manual's question scope.",
                "scores": selected,
            }
        else:
            refused.append(manual_id)
            manuals[manual_id] = {
                "supported": False,
                "source_ids": [],
                "reason": "No retrieved passage passed the relevance and scope checks.",
                "scores": [],
            }
    return {
        "manuals": manuals,
        "refused": refused,
        "seconds": time.perf_counter() - started,
    }
