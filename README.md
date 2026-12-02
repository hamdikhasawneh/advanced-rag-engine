# Advanced RAG Engine

The grounded question-answering engine behind the [Automotive RAG API](https://github.com/hamdikhasawneh/automotive-rag-api). It covers requirement-aware retrieval, evidence validation, semantic recovery, controlled synthesis, NLI-verified natural generation, context-aware spelling correction and structured conversational state. This repository documents how that engine was built, version by version, and what each step measured.

---

## Problem statement

A first multi-document chatbot (Qwen2.5 3B selecting evidence over five vehicle manuals) worked on simple questions but failed in ways that matter for technical documentation:

- It moved facts between vehicles.
- It dropped equipment qualifiers and operating conditions.
- It answered price or duration questions with unrelated warnings.
- It produced fluent but unsupported prose whenever the model was allowed to write freely.

It also could not cope with imperfect user language, such as misspelled feature names, unknown abbreviations and follow-up questions. This engine is the sequence of changes that addressed those problems while keeping every displayed statement traceable to a manual page.

## Technical objectives

- Every requested part of a question is either answered from validated, source-owned evidence or reported as not established.
- Grounding is preferred over fluency. Model-written text is shown only if it passes verification; otherwise a deterministic grounded answer is shown.
- Latency fits CPU-only hardware: a direct answer needs no LLM call.
- The engine understands imperfect questions and multi-turn conversations without adding LLM calls.

---

## Architecture (engine as of v5)

```mermaid
flowchart LR
    Q[Question + session state] --> N[Query normalization]
    N --> CX[Conversation context]
    CX --> RT[Vehicle routing]
    RT --> RQ[Requirement identification<br/>feature ownership]
    RQ --> HR[Hybrid retrieval<br/>MiniLM + BM25 + RRF]
    HR --> RR[Cross-encoder reranking]
    RR --> EV[Evidence validation<br/>coverage, typed support,<br/>negative evidence]
    EV -->|gap| SR[Bounded semantic recovery]
    SR --> EV
    EV --> ST{Strategy}
    ST -->|Fast| CS[Controlled synthesis<br/>deterministic presentation]
    ST -->|Natural| NG[LLM draft] --> VF[Rule + NLI verification]
    VF -->|rejected| CS
    ST -->|Original v4| V4[Evidence selection<br/>extractive answer]
    CS --> A[Answer + citations]
    VF -->|accepted| A
    V4 --> A
```

## Methodology

### Retrieval and grounding

| Technique | Purpose |
|---|---|
| Layout-aware ingestion (columns, headings, PDF table cells, equipment footnotes) | Units that carry manual, vehicle, section and page provenance |
| Vehicle-specific routing and feature ownership from section headings | A statement is only ever attributed to the vehicle and feature whose section owns it |
| Requirement-aware retrieval | A question is split into per-vehicle requirements (feature, intent); coverage is checked per requirement |
| Typed evidence validation | A price, duration, distance or count question needs evidence of that type; a related warning is not an answer |
| Negative and conditional evidence handling | "Does not apply the brakes by itself" stays a negative; conditional statements are not counted as unconditional capabilities |
| Universal-scope checks | Vehicle-specific evidence is not presented as a rule for every vehicle |
| Bounded semantic recovery | One extra retrieval pass for an uncovered requirement, still subject to validation |

### Answer-generation strategies

| Strategy | Mechanism | Outcome in this project |
|---|---|---|
| Extractive (v1-v4) | Qwen selects evidence IDs; the answer is source text with Python-built citations | Most reliable early approach; verbose |
| Single-pass generation | Qwen writes cited claims in one call | Rejected: see [local-llm-benchmarks](https://github.com/hamdikhasawneh/local-llm-benchmarks) |
| Adaptive generation | Extractive for direct questions, extra synthesis call for explanations and comparisons | Higher latency (median 6.35 s vs 2.87 s) without better grounding; not adopted ([report](experiments/adaptive_generative_rag/COMPLETE_EVALUATION_REPORT.md)) |
| Controlled synthesis (Fast) | Validated facts arranged deterministically; optional LLM planning only orders fact IDs | Adopted as the default |
| Natural composition | LLM prose from validated facts, verified sentence by sentence (rules + MiniLM2 NLI, entailment >= 0.90, contradiction <= 0.05), fallback to Fast | Kept as an experimental mode; drafts were consistently rejected |

**Why controlled synthesis became the default.** Unrestricted generation by a 3B model on CPU repeatedly reversed operators, merged vehicles or dropped qualifiers. In the v5 acceptance work, none of the five targeted Natural drafts passed verification ([FINAL_V5_REPORT.md](benchmarks/v5_reports/FINAL_V5_REPORT.md)). Each draft also cost tens of seconds, or minutes with Transformers on CPU. Controlled synthesis gives up some fluency. In exchange, every sentence is provably sourced, and typical answers need no LLM call at all.

### Query intelligence

- **Domain vocabulary** is extracted from the corpus: vehicle names and aliases, abbreviation/expansion pairs written in the manuals ("LTA (Lane Tracing Assist)"), and feature-heading words. There is no hand-written typo map.
- **Damerau-Levenshtein distance** proposes spelling candidates, with an edit budget that scales with word length. Example: "BlueCruies" is corrected to "BlueCruise".
- **Contextual cross-encoder scoring** ranks candidates against the rest of the question when spelling alone cannot decide. "LSA" is one edit from LTA, LCA and LDA. In "How does LSA keep Toyota centered in its lane?" the context clearly selects LTA; "What is LSA in Toyota?" asks the user to choose.
- **Outcomes:** confident correction, conditional answer ("LTS": *"You may be referring to LTA (Lane Tracing Assist) — if so:"*), clarification, or unchanged. Conditional answers are withheld for operating or safety instructions and when the context points to a different feature.

### Conversational intelligence

- **Session state** tracks active vehicles and features, whether a feature identity is *assumed*, *confirmed* or *explicit*, pending clarifications and rejected interpretations.
- **Follow-up resolution** rewrites "its / it / this system / what happens if ..." into self-contained questions. Example: "Can it work without cruise control?" becomes "Can LTA (Lane Tracing Assist) work without cruise control in the Toyota Land Cruiser?".
- **Precedence** is explicit references first, then user selections, then pending clarification, then established context. Explicit topic switches override the context.
- **Rejected interpretations are never reused**, and assumed identities are never silently promoted to confirmed.

---

## Repository structure

```text
advanced-rag-engine/
├── engine/                     # the engine as it was immediately before API integration (portable copy)
│   ├── pipeline.py, query_normalization.py, conversation_context.py, requirements_grounding.py,
│   │   evidence_recovery.py, controlled_synthesis.py, answer_presentation.py,
│   │   natural_composition.py, semantic_verification.py, hf_generation.py, ...
│   ├── app.py                  # Gradio interface of that stage
│   ├── scripts/                # download_models.py, check_setup.py
│   └── tests/                  # 39 offline regression tests
├── versions/                   # historical snapshots, in order
│   ├── v0_five_manual_baseline/  # first five-manual Qwen assistant (selection + generation + NLI)
│   ├── v1/                     # verbatim extractive answers with deterministic citations
│   ├── v2/                     # claim-by-claim checks
│   ├── v3/                     # latency and selection improvements
│   └── v4/                     # verified v4 baseline: typed alignment, repairs, holdout keys
├── experiments/
│   ├── adaptive_generative_rag/    # adaptive extractive/synthesis routing, full A/B evaluation
│   └── claim_level_verification/   # rule-based claim-level verifier replay
└── benchmarks/
    ├── v5_reports/             # v5 diagnostics and acceptance reports
    └── evaluation_sets/        # frozen normalization, conditional-answer and context sets
```

**What is executable:**

- **`engine/`** runs after the same setup as the final application: manuals, pinned models, `python ingest.py` and Ollama. Its paths are configurable (`RAG_MANUALS_DIR`, `RAG_MODEL_CACHE`, `RAG_HF_LLM_DIR`).
- **`versions/` and `experiments/`** are historical snapshots, published unchanged except for path placeholders. Their `environment.py` assumes the original development workspace: sibling folders for the PDFs and the model cache. They document the progression and are not maintained as independently runnable packages. Their reports sometimes link to run records that are not published, because the raw records contain long verbatim manual extracts.

## Installation (engine)

```powershell
git clone https://github.com/hamdikhasawneh/advanced-rag-engine.git
cd advanced-rag-engine
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd engine
# place the five manuals in .\manuals (see the flagship repository's docs/MANUALS.md)
python scripts\download_models.py
ollama pull qwen2.5:3b
python ingest.py
python -m unittest discover -s tests -p "test_*.py"
python -B -u app.py --port 7867 --planner ollama
```

For the API, sessions and execution transparency, use the [Automotive RAG API](https://github.com/hamdikhasawneh/automotive-rag-api), which contains the final version of this engine.

## Example inputs and outputs

| Input | Behaviour |
|---|---|
| "What is the LTS feature?" | Conditional answer about LTA, labelled as an assumption |
| "What are its operating conditions?" (follow-up) | Resolved to LTA in the Toyota Land Cruiser; still labelled as assumed |
| "How do I turn off LTS in the Toyota?" | Clarification first: an operating instruction needs a confirmed feature |
| "No, that's not what I meant." | The assumption is withdrawn and will not be reused |
| "How does BlueCruies work in the Mustang Mach-E?" | Corrected to BlueCruise, answered from Mach-E p. 23 |
| "What is the towing capacity of the Porsche Cayenne?" | Abstains: not established by the supplied guide |

## Evaluation methodology

- Frozen question sets and keys are written before evaluation and never edited afterwards. Scoring compares saved outputs with the keys and the original PDF passages; there is no blinded external review.
- Development sets and independent sets are reported separately. Expectation errors are reported as such instead of being silently fixed.
- Latency is measured end to end on the CPU-only test laptop; individual observations are not presented as averages.

## Measured results

| Stage | Result | Source |
|---|---|---|
| v3 vs v4, 14 known cases | Fully acceptable answers 5/14 vs 10/14; median latency 11.11 s vs 5.93 s | [v4 report](versions/v4/FINAL_REPORT.md) |
| v4, five unseen cases | All keyed facts 4/4 answerable; fully acceptable 2/5 | [v4 report](versions/v4/FINAL_REPORT.md) |
| v4 vs adaptive generation, 30 questions | Median 2.87 s vs 6.35 s; P90 5.65 s vs 30.11 s; Qwen calls 30 vs 47; grounded answers 23/30 vs 22/30 | [adaptive evaluation](experiments/adaptive_generative_rag/COMPLETE_EVALUATION_REPORT.md) |
| v5 Natural composition, five targeted questions | 0/5 drafts passed verification; grounded fallback shown each time | [v5 report](benchmarks/v5_reports/FINAL_V5_REPORT.md) |
| Query normalization, 40-question set | 21/21 corrections correct; 15/15 left unchanged where expected | [set](benchmarks/evaluation_sets/norm_eval_set.json) |
| Conditional answering, 32 frozen scenarios (43 decisions) | 34/43 as expected; 8 mismatches were expectation errors, 1 unjustified assumption | [set](benchmarks/evaluation_sets/conv_final_frozen.json) |
| Conversational context, 12 frozen conversations (48 turns) | 43/48 context resolutions; 19/22 expected answer terms | [set](benchmarks/evaluation_sets/ctx_frozen.json) |

## Known limitations

- A 3B model on CPU cannot reliably write free prose that preserves every condition. Natural mode almost always falls back, and the fallback is reported.
- Retrieval completeness is limited by heuristic gates and by the documents: several are excerpts or quick-reference guides.
- The conditional-answer and context components still make occasional wrong assumptions; see the evaluation rows above.
- Historical versions are not independently runnable outside the original workspace layout.
- Evaluated for supervised local demonstration only. Not validated for production or safety-critical use.

## Related projects

1. [rag-retrieval-experiments](https://github.com/hamdikhasawneh/rag-retrieval-experiments): foundations (document processing, chunking, hybrid retrieval, reranking)
2. [local-llm-benchmarks](https://github.com/hamdikhasawneh/local-llm-benchmarks): research and evaluation of local LLMs and inference backends
3. **advanced-rag-engine** (this repository): intelligence and optimization
4. [automotive-rag-api](https://github.com/hamdikhasawneh/automotive-rag-api): the final integrated application (FastAPI + Gradio)

The vehicle manuals and model weights are not included. This is a personal portfolio project, not affiliated with or endorsed by any manufacturer or employer. No open-source license has been granted yet; all rights are reserved by the author.
