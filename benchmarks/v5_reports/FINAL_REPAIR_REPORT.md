# Final Repair Report

## Bugs identified

- **Unsupported answer types:** evidence could fill a request slot even when it did not contain the requested price, duration, distance, count, location, condition or action.
- **Excessive presentation:** whole source blocks could add unrequested procedures or secondary operating details.
- **Diagram artifacts:** trailing front/rear caption-like text could be returned as ordinary answer text.
- **Pipeline identity:** the repair needed a distinct version identifier so repaired behavior was traceable.

## Files and functions modified

- `answer_support.py`: added typed evidence alignment and tighter text/caption boundaries.
- `pipeline.py`: changed `Pipeline.VERSION` to `qwen-source-spans-5-repaired`.
- `tests/test_final_repair.py`: added supported answer-type, unrelated procedure and caption tests.
- `final_repair/run_development.py`: existing development runner used for live regression.
- `final_repair/run_independent.py`: one-run independent evaluation runner.
- `final_repair/independent_questions.json` and `independent_key.json`: separate frozen 20-question evaluation set.

Core repair logic remains in `answer_support.align`, `grounding.evaluate_selection`, `grounding.materialize`, and `Pipeline._format_answer`.

## Repairs

1. Deterministic alignment now requires the requested relation and answer type to be present in the selected source sentence or valid heading context.
2. Missing typed evidence produces an explicit no-information response instead of showing related passages.
3. Sentence spans and source blocks are bounded to the selected answer and necessary qualifications or warnings.
4. Diagram captions are excluded for ordinary questions and remain available only for explicitly caption/diagram requests.
5. The repair retains source ownership, page provenance, safety and equipment-qualification checks.

## Test results

- Existing 20 focused tests: passed.
- Expanded repair suite: **31/31 passed**.
- Live development regressions: **19/19 returned the expected pass or abstention status**:
  V01-V07, H01, H05, N1-N5, and W1-W5.
- Independent frozen evaluation: **20 questions run once**.
- Independent strict review identified remaining failures:
  - I05 included an unnecessary locations block despite an container-restriction-only question.
  - I11 still included unrequested acceptance details in a decline-only question.
  - I15 selected a traffic-jam/preceding-vehicle passage instead of the broken-white-line condition.
  - I20 did not clearly abstain from a universal keypad-code claim; it returned relevant lookup details instead.
- Unsupported I02, I07, I18, and I20: I02, I07 and I18 were clear abstentions. I20 was an incorrect strict result.
- Independent median latency: **5.85 seconds**.

The independent set was frozen before inference in `independent_freeze_manifest.json`. Its questions and key hashes, plus the results file, remain separate from the original W1-W5 holdout.

## Development latency

The live 19-case run median was approximately 4.25 seconds. This is a limited local sequential sample, not a throughput benchmark.

## Gradio verification

- HTTP 200 passed on alternate port `7871`.
- A separate real chat smoke test passed on port `7867`.
- The smoke test confirmed the page, chatbot event, Mach-E citation, updated conversation and clean server teardown.
- Port `7866` was occupied by an existing server and was not interfered with.

## Launch command

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\working_chatbot_v4'
& 'python' -B .\app.py --port 7866
```

Do not launch on 7866 if an existing server is using it; use a free port instead.

## Integrity and backup

- Pre-repair backup: `<desktop>\Chatbot Backups\v4-before-final-repair-20261124-135623`.
- Protected before/after audit: **2116 files before, 2116 after, zero changed, zero added, zero missing**.
- The original five PDFs, v1-v3, the main project outside v4, original frozen questions, key and holdout results were not modified.
- The original `holdout/FREEZE_MANIFEST.json` and W1-W5 results remain intact.

## Remaining limitations

- Semantic entailment is not guaranteed by deterministic checks or Qwen selection.
- I05, I11, I15 and I20 remain strict-acceptance defects in the independent set.
- Caption handling is conservative and may miss some unusual PDF layout labels.
- This is limited to the five supplied manuals and 30-question development/independent samples.
- The independent result was not rerun or tuned after scoring.

## Readiness

The price failure and core W5 abstention are fixed; development status coverage improved, source ownership is preserved, and unit/HTTP/smoke checks pass. However, independent strict review still found four defects and this chatbot should **not yet be certified for regular or safety-critical vehicle use**. It is ready for continued supervised local testing, but not deployment as an authoritative vehicle assistant.
## Completion review, 25 November 2026

The later targeted repair supersedes the earlier 31-test result. All 37 tests passed on the current checkout. The 20-question independent run and the subsequent 16-question targeted evaluation were already saved. Neither was rerun. The targeted questions and key match their freeze hashes. That manifest does not hash the complete executable implementation, so these saved measurements cannot establish exact runtime reproducibility.

The median over the 16 saved targeted responses was 7.18 seconds. T06, T08, T11 and T13 returned the requested instructions cleanly. T01, T07 and T16 contained extra material. T03 and T09 omitted operating prerequisites, T04 lost its control label, T12 withheld a supported zone count, T14 omitted removal, and T15 substituted code-lookup information for a universal-code question. T02 was the release blocker: the question concerned fender flares, but the answer quoted door-hinge bolt torque from the same manual. A correct page citation does not make that value applicable. T05 also has a question/key mismatch: it asks for a number of clips while the key discusses clip duration. Exclude it from any duration accuracy claim. No tuning followed this review.

Live checks on port 7867 confirmed both conversational replies and the Mach-E mirror activation answer with page 17. The older listener on 7866 was left in place. Launch the current source with the command above using port 7867 when free. Release decision: supervised local testing only. The next repair requiring approval is to bind a numerical specification to its named component and operation before display.
Integrity review matched all 2,116 protected hashes and every backed-up v4 file. The later run had overwritten results/ui-smoke.json. Its output is now preserved separately in final_repair/later-ui-smoke.json, and the historical smoke record was restored and hash-verified against the backup.
