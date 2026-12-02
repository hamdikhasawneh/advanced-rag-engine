# Isolated Five-Manual Qwen Chatbot — Results

## What is delivered

The Gradio app uses one shared retrieval index over the five saved PDF-derived corpora.
Qwen selects evidence; the app returns source passages verbatim with deterministic
manual/page citations instead of paraphrasing them. It refuses to give numeric values
when the selected source does not establish the requested unit. Temporary files, caches,
logs, and outputs are isolated under this directory.

Launch instructions are in [README.md](./README.md).

## Accuracy checks

| Evaluation | Result |
|---|---|
| Original A on saved unseen10 | 1 complete; 5 partial; 2 correct abstentions; 2 false refusals |
| Isolated pipeline on saved unseen10, offline fallback replay | 8/8 answerable key-source units selected; 2/2 unsupported cases abstained; 0 Qwen calls |
| New frozen live holdout | 3 source-complete; 1 key-complete but over-selected; 1 retrieval miss; 1 correct abstention |

These are not a head-to-head comparison: the unseen10 replay used ranked-evidence fallback
with a simulated selector refusal, while the six new questions used one real local Qwen
selection call each. Original A was not run on the new holdout.

### Holdout failures

- **H01 — BMW Lane Change Assistant:** the required page-12 prerequisites were ranked by
  the cross-encoder but excluded from the final evidence set. The answer instead quoted
  Highway Assistant and Traffic Jam Assistant prerequisites. This is a retrieval
  shortlisting failure, not missing PDF content.
- **H05 — Toyota LTA hands-off warning:** the requested page-16 passage was present and
  complete, but Qwen also selected related passages from pages 14 and 16. Those quotations
  and citations are source-accurate, but the response is longer than needed; the automated
  key marks this partial because it expects only page 16.
- **H06:** correctly abstained on towing capacity; the supplied Toyota excerpt has no
  indexed weight/capacity value.

All included factual text is quoted from retrieved PDF-derived units; no free-form factual
claims were generated. All citations use the corresponding unit's manual and PDF page.
The new holdout's automated result is therefore not a general semantic-accuracy score.

## Coverage and limitations

The existing unseen10 replay routed all ten questions to the keyed manual(s) and found
expected answer passages for all five manuals. The new holdout shows that passage ranking
can still omit a relevant unit even when it appears in the reranker candidates. Responses
can also include related passages. Source text extraction may preserve OCR/layout artifacts,
and diagrams are not interpreted. The Toyota PDF is only a driving-support excerpt, not a
full owner manual.

The app and local Gradio endpoints were smoke-tested at `127.0.0.1:7863`; the test server
was stopped afterward. Eight isolated unit tests pass. No model or package was downloaded.

## Integrity

All 170 files listed in the pre-existing original-project integrity baseline retain their
SHA-256 hashes. Source PDF hashes match the frozen ingestion corpus. The original chatbot,
previous experiments, and Granite experiment were not edited; the new application remains
isolated under `experiments/working_chatbot/`.

**Recommendation:** keep this isolated version for review, but do not integrate it yet.
The BMW retrieval miss and Toyota over-selection need to be resolved and independently
validated before an integration trial.
