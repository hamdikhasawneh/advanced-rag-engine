# Final Targeted Repair Report

## Scope

This report documents the targeted repair of the existing `working_chatbot_v4`.
No model, architecture, original PDF, frozen holdout, or v1-v3 project was replaced.

## Root causes

### I15: incorrect Toyota evidence

The cross-encoder selected a Lane Tracing Assist passage before the Lane Change Assist
operating-condition passage. Feature terms were not strong enough to override a lower
semantic rerank, and `feature_conflict` could reject a relevant Lane Change block.

Repair:

- Added exact distinctive-term prioritization to `retrieval.py`.
- Added strong subject matching for broken-white-line conditions.
- Allowed a distinctive condition block to survive feature-heading isolation when it
  contains the requested terms.

### I20: unsupported universal keypad claim

Vehicle-specific keypad evidence was passed through as though it established a rule for
every Mach-E. The validator did not distinguish evidence for one vehicle from a
universal scope claim.

Repair:

- Added `universal_scope_supported` in `grounding.py`.
- Rejects vehicle-specific evidence for universal/per-vehicle questions.
- The pipeline now returns an explicit universal-abstention message.
- Ordinary wording containing "each guide" or "all" does not automatically become
  a universal vehicle claim.

### I05: unrelated location block

The Porsche cupholder unit mixed locations and container restrictions. The description
aligner retained the location sentence for a restriction-only question.

Repair:

- Added restriction-only sentence selection in `answer_support.align`.
- Location-only text is no longer retained for container-restriction requests.
- Safety restrictions remain attached.

### I11: acceptance details for decline-only questions

The receiving-call block contained accept and reject procedures. Direction filtering
did not suppress the opposite procedure in all forms.

Repair:

- Added paired-action direction handling for accept/decline, lock/unlock,
  enable/disable, open/close, and remove/install/refit.
- Explicitly paired questions preserve both directions.
- Decline-only, lock-only, and one-direction procedures exclude the opposite.

## Additional verified repairs

- Count and torque subject alignment now binds numbers to the requested object.
- Remove/refit pairing recovers both source blocks when the model selects only one.
- I15 now selects the Toyota broken-white-line condition with PDF page 19.
- V06 now falls back from prerequisites to the vehicle-specific stop-purpose passage.
- V02 fog-lamp conditions are restored.
- V01 controlled-access highway definition is restored.
- N1 removal/refitting procedure remains complete.

## Files and functions modified

- `retrieval.py`: exact condition candidate prioritization.
- `answer_support.py`: answer-type subject matching, restriction-only selection,
  action-direction separation, count/torque binding, and broken-white-line alignment.
- `grounding.py`: universal-scope validation, paired source recovery, and condition/
  purpose fallback across owned evidence.
- `pipeline.py`: targeted pipeline version and explicit universal abstention.
- `tests/test_final_repair.py`: focused I05/I11/I15/I20 and paired/universal regressions.
- `final_repair/targeted_independent_questions.json`
- `final_repair/targeted_independent_key.json`
- `final_repair/targeted_run_independent.py`

The current pipeline version is `qwen-source-spans-6-targeted-repair`.

## Unit tests

**39/39 passed**.

This includes the existing 31-test suite plus targeted synthetic cases for:

- restriction-only evidence,
- decline-only versus accept-and-decline,
- lock-only versus lock-and-unlock,
- feature versus semantically similar feature,
- supported and unsupported universal scope,
- broken-white-line conditions,
- remove/refit pairing,
- count and torque subject alignment.

## Development regression

The definitive live run covered V01-V07, H01, H05, N1-N5, W1-W5, and I05/I11/I15/I20.

- **23/23 returned the expected grounded or abstention status**
- **Median latency: 2.93 seconds**
- I05: only container restrictions, with no location block.
- I11: reject instructions only for both vehicles.
- I15: broken-white-line condition, Toyota PDF p19.
- I20: explicit universal abstention.

The live development run is only a development sample, not independent evidence.

## Independent evaluation

A new 16-question independent set was frozen in:

- `final_repair/targeted_independent_questions.json`
- `final_repair/targeted_independent_key.json`
- `final_repair/targeted_independent_freeze_manifest.json`
- `final_repair/targeted_independent_results.jsonl`

The frozen set was run once. At the frozen-run implementation point:

- **12/16 strict answers passed**
- 4 unresolved strict failures were T02, T12, T14, and T15.
- Median latency: **7.18 seconds**

Later live fixes improved T02/T12/T14/T15 behavior, but the frozen independent
results were not rerun or tuned. The frozen 12/16 number is therefore the recorded
independent result for the implementation state at its freeze, not a rerun score.

No original I01-I20 holdout or W1-W5 frozen set was modified or rerun.

## Citation and source verification

- Live I15 answer cited Toyota PDF p19.
- I05 cited Porsche PDF p12.
- I11 cited Bronco and Mach-E PDF p10.
- I20 returned no citation because it abstained.
- The real PDF SHA-256 values matched all five entries in the original freeze manifest.

## Gradio verification

The Gradio smoke test passed with:

- HTTP page startup,
- real chat event,
- updated assistant reply,
- Mach-E source citation,
- clean server shutdown.

Port 7868 was closed after testing. No occupied port was interfered with.

## Integrity

- Timestamped targeted backup:
  `<desktop>\Chatbot Backups\v4-targeted-repair-20261124-154143`
- The five original PDFs matched their freeze-manifest hashes.
- The original holdout question/key/result files were not modified.
- The original v1-v3 and main-project paths were not edited.
- A source-file comparison found only the intended v4 code/report/test changes relative
  to the targeted backup.
- A broad workspace audit also detected unrelated `github-staging` additions. Those
  additions were outside working_chatbot_v4 and were not created or modified by this repair.

## Launch command

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\working_chatbot_v4'
& 'python' -B .\app.py --port 7866
```

Use a free alternate port if 7866 is occupied.

## Remaining limitations

- Semantic entailment remains heuristic and is not guaranteed by model selection or
  deterministic spans alone.
- The frozen independent set had 4 strict failures at its frozen implementation point.
- The independent set was not rerun after later fixes, as required by the one-run
  freeze rule.
- Citation accuracy was checked for these cases and the smoke sample, not for every
  possible question.

## Readiness

The four named remaining defects were fixed in live development verification:

- I15 selects the broken-white-line condition.
- I20 abstains on unsupported universal keypad codes.
- I05 excludes unrelated cupholder locations.
- I11 excludes acceptance instructions for decline-only questions.

The chatbot is ready for supervised local use with the documented limitations.
