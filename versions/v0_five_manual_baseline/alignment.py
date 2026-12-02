"""Recover complete source spans for bounded requests, preserving source order."""
import re


def tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def requested_parts(query):
    current = query.partition(" (previous user topic:")[0].lower()
    parts = []
    for kind, pattern in (
        ("distance", r"\bhow far\b"),
        ("count", r"\bnumber of\b"),
        ("control", r"\bcontrols?\b"),
        ("deactivation", r"\bdeactivate\b"),
        ("resumption", r"\b(?:resume|restore|restart)\b|\bget\b.*\bback after\b"),
        ("procedure", r"\bhow (?:do|can) i\b|\bwalk me through\b"),
    ):
        if re.search(pattern, current):
            parts.append(kind)
    return parts


def aligned_answer(query, draft, units, parts):
    if not parts:
        return None
    candidates = []
    for index, unit in enumerate(units, 1):
        body, section = unit["text"], unit["section"]
        spans = re.split(r"(?<=[.!?])\s+", body.strip())
        anchor = ""
        # Only rejoin a question-heading continuation when both halves show a broken sentence.
        tail = section.rsplit("?", 1)[-1].strip()
        if "?" in section and re.match(r"^(Move|Press|Pull|Push|Turn)\b", tail) and body[:1].islower():
            anchor = tail
            spans[0] = tail + " " + spans[0]
        chosen = []
        if parts == ["procedure"]:
            if len(units) != 1 or len(spans) > 5 or len(body) > 650 or re.search(r"[•●■]|\bNOTE:", body):
                continue
            if len(tokens(query) & tokens(section + " " + body) - {"how","the","do","i","in","to","a","my","and","from","of","both","can","on","back","it","is"}) < 2:
                continue
            chosen = spans
        else:
            for span in spans:
                s = span.lower()
                checks = {
                    "distance": bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:in|inches|ft|feet|cm|m|km|miles)\b", s)),
                    "count": bool(re.search(r"\b(?:one|two|three|four|five|six|\d+)\b.*\b(?:settings|choices|options|levels)\b", s)),
                    "control": bool(re.search(r"\b(?:press\w*|button|switch|lever)\b", s)),
                    "deactivation": "deactivat" in s,
                    "resumption": bool(re.search(r"\b(?:resume\w*|restor\w*|operating again)\b", s)),
                    "procedure": bool(re.search(r"\b(?:if|when|press|pull|move|grip\w*)\b", s)),
                }
                if all(checks[p] for p in parts) and len(tokens(query) & tokens(section+" "+span) - {"the","it","in","to","a","i","is","and","of","how","can","do","on","from","back"}) >= 2:
                    chosen.append(span)
            if len(chosen) != 1:
                continue
            if "*" in section and spans[-1].lower() == "if equipped.":
                chosen.append(spans[-1])
        if chosen:
            # Prefer evidence whose topic is the user's feature, including follow-up context.
            context = query.partition("previous user topic:")[2] or query
            score = len(tokens(context) & tokens(section+" "+spans[0]))
            candidates.append((score,index,chosen,anchor))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    if len(candidates)>1 and candidates[0][0] == candidates[1][0]:
        return None
    _,index,spans,anchor = candidates[0]
    unit=units[index-1]
    mappings=[dict(claim=s,source_span=s,unit_id=unit["unit_id"],pdf_pages=unit["pdf_pages"],
                   manual_id=unit["manual_id"]) for s in spans]
    if anchor:
        mappings[0]["section_span"]=anchor
        mappings[0]["source_span"]=spans[0][len(anchor):].strip()
    return " ".join(spans),index,mappings
