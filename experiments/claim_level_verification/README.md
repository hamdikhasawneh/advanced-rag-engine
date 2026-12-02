# Claim-level verification experiment

This is an isolated, offline replay of saved `focused10` records. It does not modify
the application, prompts, model configuration, indexes, or saved benchmark records.
The only new model calls are targeted generation replays for cases 1 and 8, which
have no saved drafts. All experiment outputs, logs, and caches stay in this folder.

Run from the project directory with the existing Python 3.14 interpreter:

```powershell
& 'python' -B -u multi_manual_qwen\experiments\claim_level\run_replay.py
```

The verifier is deliberately conservative and rule-based: it atomizes draft clauses,
checks textual evidence from the correct manual, and guards numbers, units, negation,
qualifiers, and control names. It does not treat an NLI score as proof. Its case results
are diagnostic, not a general accuracy claim or production certification.
