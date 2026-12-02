"""Shared semantic/BM25 retrieval with topic-aware evidence retention."""
from __future__ import annotations

import collections
import copy
import re
import time
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from environment import ROOT, model_path
import legacy_rules


def words(text: str) -> list[str]:
    return re.findall(r"\b\w+\b", text.casefold())


def _phrase(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def section_matches_topic(section: str, query: str) -> bool:
    query_phrase = _phrase(query)
    parts = section.split("/")
    headings = parts[:-1] if len(parts) > 1 else parts
    for heading in headings:
        heading_phrase = _phrase(re.sub(r"^\d+\s+", "", heading))
        if len(heading_phrase.split()) >= 2 and re.search(
            r"(?<!\w)" + re.escape(heading_phrase) + r"(?!\w)",
            query_phrase,
        ):
            return True
    return any(
        len(alias.split()) >= 2
        and re.search(
            r"(?<!\w)" + re.escape(_phrase(alias)) + r"(?!\w)",
            query_phrase,
        )
        for alias in legacy_rules.section_aliases(section)
    )


def is_requested_prerequisite(section: str, query: str) -> bool:
    if not re.search(r"\b(?:prerequisite|condition|requirements?|before)\b", query, re.I):
        return False
    parts = section.split("/")
    if len(parts) < 2 or not section_matches_topic(section, query):
        return False
    return bool(
        re.search(r"\b(?:prerequisites?|conditions?|requirements?)\b", parts[-1], re.I)
    )


def distinctive_terms(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "from", "with", "what", "when", "where", "how",
        "does", "does", "does", "can", "could", "should", "would", "about",
        "according", "supplied", "manual", "vehicle", "vehicles",
    }
    return {
        word for word in words(text)
        if len(word) >= 4 and word not in stop
    }


def exact_condition_priority(unit: dict[str, Any], query: str) -> bool:
    query_terms = distinctive_terms(query)
    text_terms = distinctive_terms(unit["text"] + " " + unit["section"])
    overlap = query_terms & text_terms
    return len(overlap) >= 3


class SharedIndex:
    def __init__(self, corpus: dict[str, Any]) -> None:
        started = time.perf_counter()
        self.corpus = corpus
        self.units = corpus["units"]
        self.manuals = corpus["manuals"]
        self.cache: collections.OrderedDict[tuple, dict[str, Any]] = collections.OrderedDict()
        self.embedder = SentenceTransformer(
            model_path("sentence-transformers/all-MiniLM-L6-v2"),
            device="cpu",
            local_files_only=True,
        )
        self.reranker = CrossEncoder(
            model_path("cross-encoder/ms-marco-MiniLM-L-6-v2"),
            device="cpu",
            local_files_only=True,
        )
        texts = [
            f"{unit['vehicle']} | {unit['section']}: {unit['text']}"
            for unit in self.units
        ]
        target = ROOT / "cache" / f"vectors-{corpus['corpus_sha256']}.npy"
        if target.exists():
            self.vectors = np.load(target, allow_pickle=False)
            if self.vectors.shape != (len(self.units), 384):
                raise ValueError("Cached vector shape mismatch")
        else:
            self.vectors = self.embedder.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                batch_size=32,
                show_progress_bar=False,
            )
            with target.open("xb") as stream:
                np.save(stream, self.vectors, allow_pickle=False)
        self.bm25 = BM25Okapi([words(text) for text in texts])
        self.initialization_seconds = time.perf_counter() - started

    def retrieve(self, route: dict[str, Any]) -> dict[str, Any]:
        query = route["query"]
        scopes = route["manual_ids"]
        key = (
            self.corpus["corpus_sha256"],
            query.casefold(),
            tuple(scopes),
            route["comparison"],
        )
        if key in self.cache:
            self.cache.move_to_end(key)
            result = copy.deepcopy(self.cache[key])
            result["cache_hit"] = True
            return result

        started = time.perf_counter()
        query_vector = self.embedder.encode(
            [query], normalize_embeddings=True, convert_to_numpy=True
        )[0]
        semantic = self.vectors @ query_vector
        lexical = np.asarray(self.bm25.get_scores(words(query)))
        rrf = np.zeros(len(self.units))
        for scores in (semantic, lexical):
            order = np.argsort(scores)[::-1]
            rrf[order] += 1 / (60 + np.arange(1, len(order) + 1))
        ranked_indices = np.argsort(rrf)[::-1]
        single = len(scopes) == 1

        candidates: list[int] = []
        for manual_id in scopes:
            indices = [
                int(index) for index in ranked_indices
                if self.units[index]["manual_id"] == manual_id
            ]
            exact_indices = [
                index for index in indices
                if exact_condition_priority(self.units[index], query)
            ]
            topic_indices = [
                index for index in indices
                if section_matches_topic(self.units[index]["section"], query)
            ]
            if exact_indices:
                limit = 12 if single else 4
                exact_ids = set(exact_indices)
                candidates.extend(
                    exact_indices[:limit]
                    + [i for i in indices if i not in exact_ids][:max(0, limit-len(exact_indices))]
                )
                continue
            if topic_indices:
                limit = 12 if single else 4
                preferred = topic_indices[:limit - 1]
                candidates.extend(preferred + [i for i in indices if i not in preferred][:limit-len(preferred)])
            else:
                candidates.extend(indices[:12] if single else indices[:4])

        candidates = list(dict.fromkeys(candidates))
        if not candidates:
            return {
                "evidence": {},
                "searched_manuals": list(scopes),
                "seconds": time.perf_counter() - started,
                "cache_hit": False,
            }

        pairs = [
            (
                query,
                f"{self.units[index]['vehicle']} | "
                f"{self.units[index]['section']}: {self.units[index]['text']}",
            )
            for index in candidates
        ]
        scores = self.reranker.predict(
            pairs, batch_size=8, show_progress_bar=False
        )
        ranked = sorted(
            zip(candidates, map(float, scores)),
            key=lambda item: item[1],
            reverse=True,
        )

        per_manual_limit = 4
        groups: dict[str, list[tuple[int, float]]] = {}
        for manual_id in scopes:
            rows = [
                (index, score)
                for index, score in ranked
                if self.units[index]["manual_id"] == manual_id
            ]
            if not rows:
                continue
            top_score = rows[0][1]
            priority = [
                (index, score)
                for index, score in rows
                if is_requested_prerequisite(self.units[index]["section"], query)
                or exact_condition_priority(self.units[index], query)
            ]
            priority_ids = {index for index, _ in priority}
            ordered_rows = priority + [
                (index, score)
                for index, score in rows
                if index not in priority_ids and score >= top_score - 3
            ]

            kept: list[tuple[int, float]] = []
            for index, score in ordered_rows:
                unit = self.units[index]
                tokens = set(words(unit["text"]))
                duplicate = any(
                    unit["pdf_page"] == self.units[prior_index]["pdf_page"]
                    and unit["section"] == self.units[prior_index]["section"]
                    and unit["text"] == self.units[prior_index]["text"]
                    for prior_index, _ in kept
                )
                if duplicate:
                    continue
                kept.append((index, score))
                if len(kept) >= per_manual_limit:
                    break
            groups[manual_id] = kept

        chosen: list[int] = []
        omitted: list[str] = []
        budget = 0
        total_limit = 4 if single else 12
        char_limit = 6000 if single else 11000
        documents = sorted(
            groups,
            key=lambda manual_id: groups[manual_id][0][1],
            reverse=True,
        )
        for rank in range(per_manual_limit):
            for manual_id in documents:
                if rank >= len(groups[manual_id]):
                    continue
                index, _ = groups[manual_id][rank]
                unit = self.units[index]
                if len(chosen) >= total_limit or budget + len(unit["text"]) > char_limit:
                    omitted.append(unit["unit_id"])
                    continue
                chosen.append(index)
                budget += len(unit["text"])

        result = {
            "evidence": {
                f"E{rank + 1}": copy.deepcopy(self.units[index])
                for rank, index in enumerate(chosen)
            },
            "searched_manuals": list(scopes),
            "candidate_scores": [
                {
                    "unit_id": self.units[index]["unit_id"],
                    "manual_id": self.units[index]["manual_id"],
                    "score": score,
                }
                for index, score in ranked
            ],
            "budget_omissions": omitted,
            "seconds": time.perf_counter() - started,
            "cache_hit": False,
        }
        self.cache[key] = copy.deepcopy(result)
        while len(self.cache) > 128:
            self.cache.popitem(last=False)
        return result
