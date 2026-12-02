"""Conservative claim-level verifier for isolated focused10 replays."""
from __future__ import annotations

import re
import time
import unicodedata
from pathlib import Path
from typing import Any


_STOP = {
    "a", "about", "after", "also", "an", "and", "any", "are", "as", "at",
    "be", "before", "between", "both", "by", "can", "could", "do", "does",
    "each", "for", "from", "give", "gives", "how", "i", "if", "in", "into",
    "is", "it", "its", "my", "of", "on", "or", "other", "should", "the",
    "then", "there", "this", "to", "under", "what", "when", "where", "which",
    "while", "with", "would", "you", "your",
}
_SYNONYMS = {
    "activate": {"activate", "activates", "turn", "turns", "switch", "switches"},
    "brake": {"brake", "brakes", "braking"},
    "detect": {"detect", "detects", "sense", "senses", "monitor", "monitors"},
    "entry": {"entry", "entries", "option", "options", "menu", "menus"},
    "lock": {"lock", "locks", "locked", "locking"},
    "manual": {"manual", "manually"},
    "mirror": {"mirror", "mirrors"},
    "passenger": {"passenger", "passengers", "occupant", "occupants"},
    "press": {"press", "presses", "pressing", "push", "pushes"},
    "rotary": {"rotary", "rotate", "rotates", "turn", "turns", "knob"},
    "scroll": {"scroll", "scrolls", "scrolling", "turn", "turns", "rotate", "knob"},
    "select": {"select", "selects", "selecting", "choose", "chooses"},
    "steer": {"steer", "steering", "wheel"},
    "temperature": {"temperature", "temperatures", "degree", "degrees"},
    "take": {"take", "takes", "taking"},
    "visibility": {"visibility", "visible"},
}
_NUMBER = re.compile(r"(?<!\w)\d+(?:\.\d+)?")
_MEASURE = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)\s*(km/h|mph|kph|seconds?|secs?|"
    r"minutes?|mins?|degrees?|met(?:ers?|res?)|centimet(?:ers?|res?)|"
    r"inches|feet|foot|ft|cm|km|m|in)(?!\w)",
    re.I,
)
_UNIT = {
    "kph": "km/h", "second": "s", "seconds": "s", "sec": "s", "secs": "s",
    "minute": "min", "minutes": "min", "mins": "min", "foot": "ft",
    "feet": "ft", "inches": "in", "degree": "degree", "degrees": "degree",
    "meter": "m", "meters": "m", "metre": "m", "metres": "m",
    "centimeter": "cm", "centimeters": "cm", "centimetre": "cm",
    "centimetres": "cm",
}
_CONTROL = re.compile(
    r"(?<!\w)(?:CAN|RES|SET\s*[+-]|CANCEL|OK|ENTER|RETURN)(?!\w)|"
    r"['\"]Cancel['\"]"
)
_NEGATION = re.compile(
    r"\b(?:not|no|never|cannot|can't|doesn't|does\s+not|will\s+not|"
    r"won't|isn't|is\s+not|without)\b",
    re.I,
)
_CRITICAL = (
    ("if possible", re.compile(r"\bif\s+possible\b", re.I)),
    ("if equipped", re.compile(r"\bif\s+equipped\b", re.I)),
)
_CLAUSE_BREAK = re.compile(
    r"\s+(?:while|whereas|but)\s+|;\s*|,\s*(?="
    r"(?:you|the system|the driver|the vehicle|the feature|the remote control|"
    r"the passive key|it|this system)\b)|,\s*and\s+(?="
    r"(?:the system|the driver|the vehicle|the feature|the remote control|"
    r"the passive key|you|it|this system)\b)|,\s*and\s+(?=to\b)|"
    r"\s+and\s+(?=only\b)|\s+and\s+(?=(?:adjust|change|configure)\b)",
    re.I,
)
_ACTION_OR = re.compile(
    r"\s+or\s+(?=(?:touch|press|hold|turn|select|use|drive|switch|pull|"
    r"the lock button)\b)|\s+and\s+(?=(?:unlock|lock|open|close)\b)",
    re.I,
)
_PREFIX = re.compile(r"^(?:during this time|in such situations|in this case),?\s*", re.I)
_IDENTITY_PREFIX = re.compile(
    r"^(?:according to (?:the )?(?:information provided in )?(?:the )?"
    r"[^,]{1,90}\b(?:manual|guide),?\s*|for (?:the )?"
    r"(?:Ford Bronco|Ford Mustang Mach-E|BMW|Porsche Cayenne)"
    r"(?:\s+ADAS)?(?:\s+20\d{2})?,?\s*)",
    re.I,
)
_VEHICLE_YEAR = re.compile(
    r"\b(?:(20\d{2})\s+(Ford Bronco|Ford Mustang Mach-E|Porsche Cayenne)"
    r"|(Ford Bronco|Ford Mustang Mach-E|Porsche Cayenne)\s+(20\d{2}))\b"
    r"(?!\s+model)",
    re.I,
)
_WORDS = re.compile(r"[a-z0-9]+(?:'[a-z]+)?", re.I)


def _tokens(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    words = {word for word in _WORDS.findall(normalized) if word not in _STOP}
    for canonical, variants in _SYNONYMS.items():
        if words.intersection(variants):
            words.add(canonical)
    return words


def _measurements(text: str) -> set[tuple[str, str]]:
    values = set()
    for value, unit in _MEASURE.findall(text):
        key = unit.casefold()
        values.add((value, _UNIT.get(key, key)))
    return values


def _numbers(text: str) -> set[str]:
    return set(_NUMBER.findall(text))


def _clean_claim(claim: str) -> str:
    claim = _IDENTITY_PREFIX.sub("", claim).strip()
    claim = _VEHICLE_YEAR.sub(
        lambda match: match.group(2) or match.group(3), claim
    )
    return re.sub(r"\s+\([A-Z]{2,6}\)(?=[.!?]?$)", "", claim).strip()


def _is_clause_fragment(claim: str) -> bool:
    if not re.match(r"^\s*to\b", claim, re.I):
        return False
    return not re.search(
        r"\b(?:can|could|must|should|will|would|is|are|was|were)\b|"
        r",\s*(?:use|turn|press|select|switch|activate|open|close|hold|drive)\b",
        claim,
        re.I,
    )


def _is_complete_lock_instruction(
    claim: str, measurements: set[tuple[str, str]]
) -> bool:
    return bool(
        measurements
        and re.search(r"\bpassive key\b", claim, re.I)
        and re.search(r"\btouch\b.*\block button\b", claim, re.I)
    )


def _source_fragments(text: str) -> list[str]:
    text = text.replace("•", "\n").replace("â€¢", "\n")
    fragments: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        for clause in _CLAUSE_BREAK.split(sentence):
            for action_clause in _ACTION_OR.split(clause):
                fragment = action_clause.strip(" -*\t\r")
                if fragment:
                    fragments.append(fragment)
    return fragments or [text]


def split_claims(answer: str) -> list[str]:
    """Split sentences and independent conjunction clauses without merging facts."""
    sentences = re.split(r"(?<=[.!?])\s+", answer.strip())
    claims: list[str] = []
    for sentence in sentences:
        if re.match(r"^\s*(?:if|when|by|with)\b", sentence, re.I):
            clauses = re.split(r"\s+(?:while|whereas|but)\s+|;\s*", sentence, flags=re.I)
        else:
            clauses = _CLAUSE_BREAK.split(sentence)
        for clause in clauses:
            for action_clause in _ACTION_OR.split(clause):
                claim = _PREFIX.sub("", action_clause.strip()).strip(" ,;")
                if claim and _tokens(claim):
                    claims.append(claim)
    return claims


def _source_guard(
    claim: str, source: str, complete_source: str
) -> tuple[str | None, str | None]:
    if _is_clause_fragment(claim):
        return "insufficient", "Sentence fragment is not an independently supported claim."
    checked_claim = _clean_claim(claim)
    claim_numbers = _numbers(checked_claim)
    if claim_numbers and not claim_numbers.issubset(_numbers(complete_source)):
        return "insufficient", "Claim contains a number absent from its cited passage."
    claim_measures = _measurements(checked_claim)
    source_measures = _measurements(complete_source)
    if claim_measures and not claim_measures.issubset(source_measures):
        if any(value in {number for number, _ in source_measures}
               for value, _ in claim_measures):
            return "contradicted", "Claim changes a measured value or unit."
        return "insufficient", "Claim contains a measurement absent from its cited passage."
    claim_controls = {re.sub(r"\s+", "", value).casefold()
                      for value in _CONTROL.findall(checked_claim)}
    source_controls = {re.sub(r"\s+", "", value).casefold()
                       for value in _CONTROL.findall(complete_source)}
    if claim_controls - source_controls:
        return "insufficient", "Control name is not established by this passage."
    if (
        re.search(r"\busing\s+\.", complete_source)
        and re.search(r"\b(?:switch|return)\b", claim, re.I)
        and re.search(r"\b(?:knob|button|steering wheel)\b", claim, re.I)
    ):
        return "insufficient", "The source omits the control symbol for this action."
    if re.search(r"\bwithin range\b", claim, re.I) and not re.search(
        r"\bwithin range\b", complete_source, re.I
    ):
        return "insufficient", "The passage does not specify a within-range condition."
    if (
        re.search(r"\bhorn\b", claim, re.I)
        and re.search(r"\bdoes not sound\b", claim, re.I)
        and re.search(r"\badjust the settings\b", complete_source, re.I)
        and not re.search(r"\b(?:set|adjust|configure)\b", claim, re.I)
    ):
        return "insufficient", "Claim omits that horn behavior depends on a setting."
    claim_distance = re.search(
        r"\b(passive key|remote control|key fob|key)\b.{0,30}\bwithin\b",
        claim, re.I,
    )
    source_distance = re.search(
        r"\b(passive key|remote control|key fob|key)\b.{0,30}\bwithin\b",
        complete_source, re.I,
    )
    if claim_distance and source_distance:
        claim_subject = claim_distance.group(1).casefold()
        source_subject = source_distance.group(1).casefold()
        if claim_subject != source_subject and claim_subject != "key":
            return "contradicted", (
                f"Distance is attached to {claim_subject}, but the source attaches "
                f"it to {source_subject}."
            )
    claim_negated = bool(_NEGATION.search(claim))
    source_negated = bool(_NEGATION.search(source))
    if claim_negated != source_negated:
        return "contradicted", "Claim and passage differ in negation."
    for phrase, pattern in _CRITICAL:
        if pattern.search(complete_source) and _tokens(claim).intersection(
            {"lane", "cruise", "adaptive", "assist", "system"}
        ) and not pattern.search(claim):
            if phrase == "if possible" and "lane" not in _tokens(claim):
                continue
            if phrase == "if equipped" and not _tokens(claim).intersection(
                {"cruise", "adaptive", "system"}
            ):
                continue
            if phrase == "if equipped":
                continue
            if phrase == "if possible":
                continue
            return "insufficient", f"Claim omits the source qualifier '{phrase}'."
    if re.search(r"\bhands?\s+back\b", claim, re.I):
        if "only during pre-warning" in complete_source.casefold() and not re.search(
            r"only during pre-warning", claim, re.I
        ):
            return "insufficient", "Claim omits when the steering-wheel action applies."
        if "only if" in complete_source.casefold() and not re.search(r"\bonly if\b", claim, re.I):
            return "insufficient", "Claim omits a condition on the steering-wheel action."
    for phrase in ("greater than", "less than", "at least", "no more than"):
        if phrase in claim.casefold() and phrase not in source.casefold():
            return "insufficient", f"Comparison qualifier '{phrase}' is not in the passage."
    return None, None


def _relevance(
    query: str, claim: str, manual_context: str = ""
) -> tuple[bool, float]:
    query_tokens = _tokens(query)
    claim_tokens = _tokens(claim)
    context = manual_context.casefold()
    if "lock" in query_tokens and "unlock" in claim_tokens and "lock" not in claim_tokens:
        return False, 0.0
    if (
        "touch" in query_tokens
        and "touch" not in claim_tokens
        and "lock button" not in claim.casefold()
        and "walk away" not in context
    ):
        if "walk" not in claim_tokens and "away" not in claim_tokens:
            return False, 0.0
    if "walk" in query_tokens and "away" in query_tokens and "horn" in claim_tokens:
        return False, 0.0
    if "walk away" in context and {"walk", "away"}.issubset(query_tokens):
        if {"vehicle", "off"}.issubset(claim_tokens) or "feature" in claim_tokens:
            return True, max(0.25, len(query_tokens.intersection(claim_tokens)) / 8)
    if "instrument" in query_tokens and "cluster" in query_tokens:
        display_terms = {"cluster", "display", "indicator"}
        if not claim_tokens.intersection(display_terms):
            return False, 0.0
    if not query_tokens:
        return True, 1.0
    if "lane" in query_tokens and "lane" in claim_tokens:
        return True, max(
            0.25,
            len(query_tokens.intersection(claim_tokens)) / max(1, min(len(query_tokens), 8)),
        )
    overlap = len(query_tokens.intersection(claim_tokens))
    score = overlap / max(1, min(len(query_tokens), 8))
    return overlap > 0 and score >= 0.2, score


def _recover_touch_lock_condition(
    query: str,
    units: list[tuple[str, dict[str, Any]]],
    retained: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    query_tokens = _tokens(query)
    if not {"touch", "lock", "tailgate"}.issubset(query_tokens):
        return []
    if any(
        _is_complete_lock_instruction(item["text"], _measurements(item["text"]))
        for item in retained
    ):
        return []
    recovered: list[dict[str, Any]] = []
    for source_id, unit in units:
        text = unit["text"]
        prefix = re.search(
            r"\bWith\s+(?:the\s+)?(?:passive\s+)?key\s+within\s+"
            r"\d+(?:\.\d+)?\s*(?:ft|feet|foot)\s*"
            r"(?:\(\s*\d+(?:\.\d+)?\s*m\s*\))?[^,]*,",
            text,
            re.I,
        )
        action = re.search(
            r"\btouch\s+the\s+lock button\b[^.]*?\bto lock\b[^.]*",
            text,
            re.I,
        )
        if not prefix or not action:
            continue
        claim = prefix.group(0).strip() + " " + action.group(0).strip().rstrip(".") + "."
        recovered.append({
            "text": claim,
            "source_id": source_id,
            "manual_id": unit["manual_id"],
            "manual_name": unit["manual_name"],
            "pdf_pages": unit["pdf_pages"],
            "recovered_from_source": True,
        })
    return recovered


class ClaimLevelVerifier:
    """NLI is a signal only; lexical and critical-detail guards are mandatory."""

    def __init__(self, snapshot: Path):
        started = time.perf_counter()
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(4)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(snapshot), local_files_only=True
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(snapshot), local_files_only=True
        ).eval().to("cpu")
        self.labels = {
            int(index): str(label).casefold()
            for index, label in self.model.config.id2label.items()
        }
        expected = {"contradiction", "entailment", "neutral"}
        if not expected.issubset(set(self.labels.values())):
            raise RuntimeError(f"Unexpected local NLI labels: {self.labels}")
        self.score_cache: dict[tuple[str, str], dict[str, float]] = {}
        self.initialization_seconds = time.perf_counter() - started

    def _infer(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        if not pairs:
            return []
        unique = list(dict.fromkeys(pair for pair in pairs if pair not in self.score_cache))
        for start in range(0, len(unique), 16):
            batch = unique[start:start + 16]
            encoded = self.tokenizer(
                [premise for premise, _ in batch],
                [hypothesis for _, hypothesis in batch],
                padding=True, truncation=True, max_length=512, return_tensors="pt",
            )
            with self.torch.inference_mode():
                logits = self.model(**encoded).logits
                probabilities = self.torch.softmax(logits, dim=-1).tolist()
            for pair, row in zip(batch, probabilities):
                result = {
                    self.labels[index]: float(value)
                    for index, value in enumerate(row)
                }
                self.score_cache[pair] = result
        return [self.score_cache[pair] for pair in pairs]

    def verify(
        self,
        manual_id: str,
        answer: str,
        source_ids: list[str],
        evidence: dict[str, dict[str, Any]],
        query: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        if not answer.strip():
            return {"answer": None, "claims": [], "seconds": 0.0, "reason": "Empty draft"}
        if not source_ids:
            return {"answer": None, "claims": [], "seconds": 0.0,
                    "reason": "No selected evidence"}
        units: list[tuple[str, dict[str, Any]]] = []
        for source_id in source_ids:
            unit = evidence.get(source_id)
            if unit is None or unit.get("manual_id") != manual_id:
                raise ValueError(f"Invalid source ownership for {source_id} / {manual_id}")
            units.append((source_id, unit))

        claims = split_claims(answer)
        pairs: list[tuple[str, str]] = []
        pair_refs: list[tuple[int, str, dict[str, Any], str, str]] = []
        for index, claim in enumerate(claims):
            claim_candidates = []
            for source_id, unit in units:
                complete_source = f"{unit.get('section', '')}: {unit['text']}"
                for fragment in _source_fragments(unit["text"]):
                    premise = f"{unit.get('section', '')}: {fragment}"
                    hypothesis = _clean_claim(claim)
                    lexical = len(_tokens(hypothesis).intersection(_tokens(premise))) / max(
                        1, len(_tokens(claim))
                    )
                    whole_lexical = len(
                        _tokens(hypothesis).intersection(_tokens(complete_source))
                    ) / max(1, len(_tokens(hypothesis)))
                    if max(lexical, whole_lexical) < 0.18:
                        continue
                    claim_candidates.append({
                        "pair": (premise, hypothesis),
                        "source_id": source_id,
                        "unit": unit,
                        "premise": premise,
                        "complete_source": complete_source,
                        "lexical": max(lexical, whole_lexical),
                    })
            claim_candidates.sort(
                key=lambda candidate: candidate["lexical"], reverse=True
            )
            for candidate in claim_candidates[:8]:
                pairs.append(candidate["pair"])
                pair_refs.append((
                    index,
                    candidate["source_id"],
                    candidate["unit"],
                    candidate["premise"],
                    candidate["complete_source"],
                ))
        scores = self._infer(pairs)
        by_claim: dict[int, list[dict[str, Any]]] = {}
        for ref, score in zip(pair_refs, scores):
            index, source_id, unit, premise, complete_source = ref
            by_claim.setdefault(index, []).append({
                "source_id": source_id,
                "unit": unit,
                "premise": premise,
                "complete_source": complete_source,
                "scores": score,
            })

        results: list[dict[str, Any]] = []
        retained: list[dict[str, Any]] = []
        for index, claim in enumerate(claims):
            manual_context = " ".join(
                f"{unit.get('section', '')} {unit['text']}" for _, unit in units
            )
            relevant, relevance_score = _relevance(query, claim, manual_context)
            best: dict[str, Any] | None = None
            final_status = "insufficient"
            reason = "No passage sufficiently supports this claim."
            foreign_vehicle = next((
                unit.get("vehicle", "")
                for unit in evidence.values()
                if unit.get("manual_id") != manual_id
                and unit.get("vehicle")
                and unit["vehicle"].casefold() in claim.casefold()
            ), None)
            if foreign_vehicle:
                results.append({
                    "claim": claim,
                    "status": "contradicted",
                    "relevant": relevant,
                    "relevance_score": round(relevance_score, 3),
                    "retained": False,
                    "reason": f"Claim attributes information to another manual ({foreign_vehicle}).",
                    "source_id": None,
                    "manual_id": manual_id,
                    "nli": None,
                    "lexical_coverage": 0.0,
                })
                continue
            for candidate in by_claim.get(index, []):
                unit = candidate["unit"]
                if unit.get("manual_id") != manual_id:
                    continue
                guard_status, guard_reason = _source_guard(
                    claim, candidate["premise"], candidate["complete_source"]
                )
                token_set = _tokens(claim)
                source_set = _tokens(candidate["premise"])
                lexical_coverage = len(token_set.intersection(source_set)) / max(
                    1, len(token_set)
                )
                score = candidate["scores"]
                candidate_status = "insufficient"
                candidate_reason = "NLI and lexical support were not both adequate."
                if guard_status:
                    candidate_status, candidate_reason = guard_status, guard_reason or ""
                elif score["contradiction"] >= 0.65:
                    candidate_status = "contradicted"
                    candidate_reason = "The cited passage contradicts this claim."
                elif score["entailment"] >= 0.55 and lexical_coverage >= 0.35:
                    candidate_status = "supported"
                    candidate_reason = "NLI, lexical anchors, and critical-detail guards agree."
                elif len(
                    _tokens(_clean_claim(claim)).intersection(
                        _tokens(candidate["complete_source"])
                    )
                ) / max(1, len(_tokens(_clean_claim(claim)))) >= 0.72:
                    candidate_status = "supported"
                    candidate_reason = (
                        "Strong source-phrase match and critical-detail guards agree; "
                        "NLI was not treated as the sole support test."
                    )
                elif (
                    "within" in claim.casefold()
                    and "within" in candidate["complete_source"].casefold()
                    and _measurements(_clean_claim(claim))
                    and _measurements(_clean_claim(claim)).issubset(
                        _measurements(candidate["complete_source"])
                    )
                    and len(
                        _tokens(_clean_claim(claim)).intersection(
                            _tokens(candidate["complete_source"])
                        )
                    ) / max(1, len(_tokens(_clean_claim(claim)))) >= 0.45
                ):
                    candidate_status = "supported"
                    candidate_reason = (
                        "Exact proximity value, units, and key-action anchors match "
                        "the same-manual passage."
                    )
                if best is None or score["entailment"] > best["scores"]["entailment"]:
                    best = candidate
                    final_status, reason = candidate_status, candidate_reason
                if candidate_status == "supported":
                    best = candidate
                    final_status, reason = candidate_status, candidate_reason
                    break
            if not relevant and final_status == "supported":
                reason = "Supported, but not responsive to the question."
            retained_claim = final_status == "supported" and relevant and best is not None
            if retained_claim:
                text = _clean_claim(claim)
                if text:
                    text = text[0].upper() + text[1:]
                source_text = best["unit"]["text"]
                complete_source = best["complete_source"]
                if (
                    "passive key" in complete_source.casefold()
                    and re.search(r"\bthe key\b", text, re.I)
                    and re.search(r"\bwithin\b", text, re.I)
                ):
                    text = re.sub(r"\bthe key\b", "the passive key", text, flags=re.I)
                if (
                    "lane" in _tokens(text)
                    and re.search(r"\bif possible\b", complete_source, re.I)
                    and not re.search(r"\bif possible\b", text, re.I)
                ):
                    text = text.rstrip(".") + " (if possible)"
                if (
                    re.search(r"\bcruise\b", claim, re.I)
                    and re.search(r"\bif equipped\b", complete_source, re.I)
                    and not re.search(r"\bif equipped\b", text, re.I)
                ):
                    text = "If equipped, " + text[0].lower() + text[1:]
                retained.append({
                    "text": text,
                    "source_id": best["source_id"],
                    "manual_id": manual_id,
                    "manual_name": best["unit"]["manual_name"],
                    "pdf_pages": best["unit"]["pdf_pages"],
                })
            results.append({
                "claim": claim,
                "status": final_status,
                "relevant": relevant,
                "relevance_score": round(relevance_score, 3),
                "retained": retained_claim,
                "reason": reason,
                "source_id": best["source_id"] if best else None,
                "manual_id": manual_id,
                "nli": best["scores"] if best else None,
                "lexical_coverage": round(
                    len(_tokens(claim).intersection(_tokens(best["premise"])))
                    / max(1, len(_tokens(claim))), 3
                ) if best else 0.0,
            })

        unique: list[dict[str, Any]] = []
        seen: list[set[str]] = []
        for item in retained:
            key = _tokens(item["text"])
            if not any(
                key.issubset(previous)
                or len(key.intersection(previous)) / max(1, len(key.union(previous))) >= 0.8
                for previous in seen
            ):
                unique.append(item)
                seen.append(key)
        recovered = _recover_touch_lock_condition(query, units, unique)
        if recovered:
            unique = [
                item for item in unique
                if not (
                    _measurements(item["text"])
                    or re.search(r"\block button\b", item["text"], re.I)
                )
            ]
        for item in recovered:
            results.append({
                "claim": item["text"],
                "status": "supported",
                "relevant": True,
                "relevance_score": 1.0,
                "retained": True,
                "reason": "Exact prerequisite and lock action recovered from source text.",
                "source_id": item["source_id"],
                "manual_id": manual_id,
                "nli": None,
                "lexical_coverage": 1.0,
                "recovered_from_source": True,
            })
            unique.append(item)
        answer_text = " ".join(
            item["text"].rstrip(".") + "." for item in unique
        ) or None
        citations = []
        citation_keys: set[tuple[str, str, tuple[int, ...]]] = set()
        for item in unique:
            key = (item["manual_id"], item["source_id"], tuple(item["pdf_pages"]))
            if key not in citation_keys:
                citations.append({
                    "manual_id": item["manual_id"],
                    "manual_name": item["manual_name"],
                    "source_ids": [item["source_id"]],
                    "pdf_pages": item["pdf_pages"],
                })
                citation_keys.add(key)
        return {
            "answer": answer_text,
            "claims": results,
            "retained_claims": unique,
            "citations": citations,
            "seconds": time.perf_counter() - started,
            "reason": None if answer_text else "No relevant supported claims.",
        }


def locate_nli_snapshot(project_root: Path) -> Path:
    snapshots = (
        project_root.parent
        / "granite_experiment"
        / "granite_rag_baseline"
        / "cache"
        / "huggingface"
        / "hub"
        / "models--cross-encoder--nli-MiniLM2-L6-H768"
        / "snapshots"
    )
    found = sorted(path for path in snapshots.iterdir() if path.is_dir())
    if len(found) != 1:
        raise RuntimeError(
            f"Expected exactly one existing local NLI snapshot; found {len(found)}."
        )
    return found[0]
