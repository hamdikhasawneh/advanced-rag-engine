# Adaptive Grounded Generative RAG Report

## Implementation location

The isolated implementation is at `experiments/adaptive_generative_rag`.
The original v4, original PDFs, v1-v3, main project and Granite experiment were not modified.

## Architecture

```mermaid
flowchart LR
    Q[User question] --> C[Conversation context resolution]
    C --> R[Vehicle-aware routing]
    R --> I[Deterministic intent routing]
    I --> H[Hybrid MiniLM + BM25 retrieval]
    H --> X[Cross-encoder reranking]
    X --> S[Qwen evidence selection]
    S --> V[Evidence sufficiency and claim validation]
    V -->|direct| D[Existing grounded extractive answer]
    V -->|explanation/comparison/synthesis| G[Qwen claim synthesis]
    G --> F[Claim ownership, number and negation checks]
    D --> P[Citations and answer]
    F --> P
```

Direct factual questions remain on the existing v4 extractive path. Explanatory,
comparison and synthesis questions use one additional grounded claim-generation call.
The implementation does not add a separate intent model or external framework.

## Generation strategy

The strategy is adaptive and minimal:

- Direct factual questions use evidence selection plus deterministic materialization.
- Explanatory, comparison and synthesis questions use Qwen to generate concise claims
  associated with source IDs.
- A Python validator rejects wrong source ownership, unsupported invented numbers,
  unsupported negations and claims with insufficient subject overlap.
- The existing source-page/citation metadata is resolved by Python.
- Unsupported explanations retain the abstention or accepted-source fallback behavior.

## Main code changes

- `adaptive_answer.py`: intent classification and claim validation.
- `pipeline.py`: adaptive synthesis branch and claim formatting.
- `app.py`: isolated application title.
- `adaptive_smoke.py`: real Gradio six-scenario smoke test.
- `benchmark_v2/run_system.py` and `run_ab.py`: isolated A/B execution.
- `benchmark_v2/questions.json`: frozen 30-case benchmark.
- `benchmark_v2/key.json`: source-supported expected answers.
- `PROTECTED_BEFORE.json` and `integrity_audit.py`: protected integrity snapshots.

## Unit verification

**43/43 unit tests passed**, including 39 inherited v4 repair tests and 4 adaptive tests.

## Frozen 30-question A/B benchmark

The valid frozen benchmark was stored in `benchmark_v2`. The first A/B runner was
discarded because it loaded the v4 pipeline twice under the same module name. The
valid benchmark uses separate processes for System A and System B.

### Aggregate metrics

| Metric | System A v4 | System B adaptive |
|---|---:|---:|
| Median latency | 2.87 s | 6.35 s |
| 90th percentile latency | 5.65 s | 30.11 s |
| Grounded answers | 23/30 | 22/30 |
| Insufficient/evidence abstentions | 7/30 | 8/30 |
| Average LLM calls | 1.00 | 1.57 |
| Maximum LLM calls | 1 | 2 |

### Category status

| Category | A grounded | B grounded |
|---|---:|---:|
| Direct factual | 6/6 | 6/6 |
| Explanation | 5/6 | 5/6 |
| Comparison | 6/6 | 5/6 |
| Synthesis | 4/4 | 4/4 |
| Follow-up | 2/4 | 2/4 |
| Unsupported | 0/4 | 0/4 |

Both systems abstained on the unsupported set; status counts alone do not establish
answer quality. The System B category loss was in comparison C04, not in direct,
synthesis or unsupported handling.

## Representative responses

Representative System A and System B responses are retained in:

- `benchmark_v2/system_a_results.jsonl`
- `benchmark_v2/system_b_results.jsonl`

Example:

- Direct D01 remained identical in substance and gained no meaningful benefit from
  synthesis.
- Explanatory E01 was grounded and concise in both systems; System B used two calls.
- Synthesis S01 was more organized in System B but used six claims and had a larger
  latency cost.
- Universal F04 was an abstention in both systems.

## Grounding and quality observations

The adaptive synthesis output can be more conversational and organized, but the 30-case
run showed:

- Explanation and direct quality were broadly similar.
- Comparison quality did not improve consistently.
- System B lost one comparison grounding case and was slower.
- Synthesis latency was substantially higher.
- Unsupported handling did not degrade, and no unsupported price or universal code
  was invented.
- The deterministic claim validator can false-refuse valid paraphrases and should not
  be treated as full semantic entailment.

## Gradio verification

The isolated adaptive smoke test passed:

- Greeting.
- Direct factual question.
- Explanatory question.
- Cross-vehicle comparison.
- Universal keypad claim.
- Unsupported Toyota price question.
- Server shutdown.

## Protected integrity

Before implementation, 1,891 protected file hashes were captured in
`PROTECTED_BEFORE.json`.
The final audit reported:

- Changed: none.
- Missing: none.
- Bad original PDF hashes: none.

The original v4, original PDFs, v1-v3, main project and Granite experiment were preserved.

## Launch command

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\adaptive_generative_rag'
& 'python' -B .\app.py --port 7870
```

Use a free port instead if 7870 is occupied.

## Recommendation

**Do not replace v4 with the adaptive implementation in its current state.**

Although System B demonstrated a functioning synthesis workflow and preserved
unsupported-question behavior, it was slower, produced fewer grounded top-level
results, and showed a comparison regression. v4 remains the safer default for deployment.
Further work should focus on a smaller comparison/synthesis call budget or a
post-freeze repair using a fresh independent benchmark, not tuning against this run.
