# Five-manual Qwen assistant

Open **http://127.0.0.1:7862**. The interface searches the five supplied guides automatically; there is no vehicle selector. Name a vehicle to narrow the answer, or ask for a comparison.

This is a separate implementation under `multi_manual_qwen/`. The original Toyota Qwen application on port 7860 and Granite application on port 7861 remain unchanged. This new application uses the existing Ollama Qwen2.5:3b service and existing local MiniLM, cross-encoder and NLI model files; it does not replace either original application.

## Start

From the project directory, when port 7862 is free:

```powershell
& 'python' -B -u multi_manual_qwen/app.py --port 7862
```

Do not start a second copy while the interface is already running. The saved launch record in `results/ui-launch-20261119T105058Z.json` identifies the process started during implementation. Process IDs are historical and must be checked before any later process-management action.

The existing PDFs must remain on the Desktop with the filenames in `manuals.json`. Model snapshots are read locally from `granite_experiment/granite_rag_baseline/cache/huggingface/hub`; this folder is a runtime dependency. No models are downloaded. Changed PDF hashes cause startup to stop until ingestion is rebuilt. No original notebook is imported or executed.

## Implementation and evidence

- [Implementation report](reports/IMPLEMENTATION_REPORT.md): changes, validation, failures, latency and limitations.
- [Manual registry](manuals.json): stable document identifiers and document scope.
- `ingest.py`: extraction profiles, paragraph units, table rows and provenance.
- `retrieval.py`: shared MiniLM/BM25 index, RRF and document-aware reranking.
- `pipeline.py`: Qwen evidence selection, generation, cache and record persistence.
- `verification.py` and `legacy_rules.py`: same-manual NLI verification and inherited rules.
- `app.py`: Gradio interface, separate localhost port, one active inference request.
- `checkpoints.py`: stage-specific validation commands. These are development checks; do not rerun answer stages unless new inference is intended.

Raw model calls, source passages, drafts and final decisions are preserved in `results/question-*.json`. Reports are timestamped. An automated `verified` status means the implemented checks passed; it is not an independent accuracy certification.

## Current limits

These are excerpts and quick guides, not five complete owner manuals. BMW is a general equipment-dependent guide, and the Mustang document is specifically Mustang Mach-E. No OCR or visual understanding is implemented. Comparison answers can remain partial. The new pipeline has bounded smoke-test coverage, not production certification or statistical accuracy evidence. Read the implementation report before interpreting the results.
