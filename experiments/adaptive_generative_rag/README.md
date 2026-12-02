# Adaptive grounded generative RAG experiment

Start the isolated application from PowerShell with the existing Ollama service running.

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\adaptive_generative_rag'
& 'python' -B .\app.py --port 7870
```

Open http://127.0.0.1:7870 and select **Ask Vehicle Assistant**. Ctrl+C stops this instance. If the port is occupied, supply another local port.

The five original PDFs, local MiniLM and cross-encoder snapshots, and Ollama's installed Qwen2.5:3B are inputs. The corpus, shared vectors, temp directories and question logs belong to this experiment. Each claim in a saved answer record has a manual ID, a unit ID via its citation, PDF pages, and offsets into the ingested unit. Source regions and equipment footnote locations are recorded in the corpus where available.

Adaptive intent routing preserves the existing extractive path for direct factual questions.
Explanatory, comparison and synthesis questions use a second grounded claim-generation call.
Claims are checked for source ownership, source IDs, unsupported numbers and unsupported negations.
The existing v4 code and PDFs remain unchanged.

For offline unit tests, run the same Python executable with `-B -m unittest discover -s tests -v` in this directory. The local corpus and installed packages are required.
