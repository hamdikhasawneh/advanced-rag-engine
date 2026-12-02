# Isolated five-manual chatbot v3

From this directory, run the existing project Python interpreter with `-B app.py --port 7865` and open http://127.0.0.1:7865. Requires local Ollama with qwen2.5:3b, the existing PDF files, and pinned local embedding and cross-encoder snapshots. Answers use Qwen-selected source blocks and Python-generated PDF citations. The model may select irrelevant or incomplete blocks. Its completeness flag is advisory.

Run focused tests with `-B -m unittest discover -s tests`. Frozen holdout results belong to a single run.
