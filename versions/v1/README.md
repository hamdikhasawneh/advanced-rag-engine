# Isolated Five-Manual Qwen Chatbot

This copy provides a local Gradio chat interface over the existing five-manual PDF corpus.
The application reuses the saved ingestion corpus and locally cached embedding/reranking
models. It uses the existing local `qwen2.5:3b` Ollama model only to choose relevant
passages. The user-facing response quotes those PDF-derived passages verbatim and attaches
their manual-specific PDF page citations; Qwen does not compose factual prose.

The Toyota source is a driving-support excerpt, not a complete owner manual. A missing
passage means the supplied indexed text does not establish an answer; it does not prove a
feature is absent.

## Launch

1. Start the already-installed local Ollama service and confirm `qwen2.5:3b` is present.
   The application makes no model downloads and does not change Ollama settings.
2. From the `multi_manual_qwen` project directory, run:

   ```powershell
   $py = "python"
   & $py .\experiments\working_chatbot\app.py --port 7863
   ```

3. Open `http://127.0.0.1:7863`.

The isolated runtime writes temporary data, Hugging Face/Torch cache settings, and answer
records only under `experiments/working_chatbot/`. It reads source PDFs from the project
parent and uses local model snapshots under the existing Granite experiment as read-only
inputs. It binds to loopback and does not enable Gradio sharing.

## Indexed manuals

- BMW Driver Assistance Guide (2024)
- Ford Bronco 2024 Quick Reference Guide
- Ford Mustang Mach-E 2024 Quick Reference Guide
- Porsche Cayenne Quick Start Guide
- Toyota Land Cruiser 2027 Driving Support Excerpt

At startup the application checks the five expected manual IDs and validates the current
PDF SHA-256 values against the saved ingestion corpus. It uses one shared semantic/BM25
retriever, document-aware reranking, and per-manual evidence selection. Explicitly named
manuals are kept in scope; comparison evidence remains separated by manual.

## Validation

Run the isolated tests from this directory:

```powershell
$py = "python"
& $py -m unittest discover -s .\tests -v
```

The previous unseen10 cases are also replayed offline by `run_regression.py` using their
saved question wording and answer keys. That replay tests routing, retrieval, evidence
selection gates, and citation provenance without Qwen inference. A separate frozen
holdout is run once and reported separately; neither regression nor holdout results are
independent evidence of generalization beyond those small sets.

Run the offline regression from this directory:

```powershell
$py = "python"
& $py .\run_regression.py
```
