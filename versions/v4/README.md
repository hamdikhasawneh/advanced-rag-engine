# Five-manual local Qwen chatbot v4

Start the isolated application from PowerShell with the existing Ollama service running.

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\working_chatbot_v4'
& 'python' -B .\app.py --port 7866
```

Open http://127.0.0.1:7866 and select **Ask Vehicle Assistant**. Ctrl+C stops this instance. If the port is occupied, supply another local port.

The five original PDFs, local MiniLM and cross-encoder snapshots, and Ollama's installed Qwen2.5:3B are inputs. The corpus, shared vectors, temp directories and question logs belong to this experiment. Each claim in a saved answer record has a manual ID, a unit ID via its citation, PDF pages, and offsets into the ingested unit. Source regions and equipment footnote locations are recorded in the corpus where available.

The baseline is in BASELINE.md, the evaluation in FINAL_REPORT.md and the complete development records in results/. The independent test uses holdout/questions.json, with the rubric and answers in holdout/key.json. The frozen runner refuses to overwrite holdout/results.jsonl. Use the app for new conversations. No previous chatbot needs to be started.

For offline unit tests, run the same Python executable with `-B -m unittest discover -s tests -v` in this directory. The local corpus and installed packages are required.
