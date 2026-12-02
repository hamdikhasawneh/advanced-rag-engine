# Five-manual Qwen v4 evaluation

V4 retained all required facts on the 12 answerable development cases. On the independent run it also covered all four answerable cases, but only two of the five responses met the full acceptance criteria. Most importantly, it presented a Toyota parts warning as an answer to an unavailable price. Keep this version isolated. Its implementation and independent outputs are frozen.

## Measurements

| Measure | v3, 14 known cases | v4, same 14 | v4, five unseen cases |
|---|---:|---:|---:|
| All keyed facts, answerable only | 11/12 | 12/12 | 4/4 |
| Fully acceptable, including unsupported questions | 5/14 | 10/14 | 2/5 |
| Appropriate abstentions | 2/2 | 2/2 | 0/1 |
| False refusals on answerable cases | 0 | 0 | 0 |
| Wrong vehicle transfers | 0 | 0 | 0 |
| Missing equipment qualifications | 1 | 0 | 0 |
| Responses containing materially irrelevant information | 7 | 4 | 2 |
| Responses with visible extraction corruption or stray labels | 2 | 0 | 1 |
| Repeated source text / unjustified partial notices | 1 / 3 | 0 / 0 | 0 / 0 |
| Cited responses with correct source IDs and page metadata | 12/12 | 12/12 | 5/5 |
| Displayed claims supported in their original source context | 10/12 | 12/12 | 5/5 |
| Median end-to-end latency, seconds | 11.11 | 5.93 | 7.49 |
| Generated selector tokens, median / total | 43 / 674 | 35.5 / 605 | 42 / 226 |

The known set is V01–V07, H01/H05 and the previously disclosed N1–N5. The independent column uses different questions and source passages. On V01–V07 alone, v3 and v4 both covered 6/6 answerable questions and correctly abstained on V07. Strict acceptance improved from 3/7 to 6/7. Median latency was 11.16 s and 7.31 s respectively. On H01/H05 the corresponding medians were 10.91 s and 8.61 s. On N1–N5 they were 8.13 s and 3.31 s.

Factual coverage requires every keyed fact, qualification and action. Strict acceptance also requires a clean, relevant answer and an appropriate status. A brief operating detail closely related to the requested fact is acceptable. A separate unrequested procedure, unexplained diagram fragment or misleading completion status fails the stricter measure. For v3, N2 omits applicability and N5 joins unrelated source regions, despite valid page numbers. On W5, Toyota p7 supports the displayed warning but supplies no evidence of a price. Four of four answerable independent responses have citations supporting all requested facts. The fifth should have abstained.

Case judgments are qualitative comparisons of the saved outputs with the predefined keys and original PDF passages. No separate human evaluator signed off and no Qwen judging call was made. Tests, model call counts, source ownership checks, timings, file hashes and token counts were checked programmatically. Latency excludes model/index initialization and includes retrieval and one Ollama selection call. Runs were local and sequential. Repeated development queries, warm models, prompt caching and different machine loads limit speed comparisons. The selector emits IDs, so its token count measures selection work.

## Confirmed causes and changes

| Finding | v4 implementation |
|---|---|
| Indented body text and flush-left notes on Mach-E p16 were assigned to different columns by a one-sided rounded-anchor cutoff. Keypad text included MyKey and alarm fragments. | `ingest.layout_units` assigns lines to the nearest observed column margin. The keypad region now ends with the interval between digits. A PDF-region test confirms it is entirely in the left column. |
| Toyota p19 stores the equipment note separately from the starred LCA heading. Toyota p11 ends a column with a word whose continuation is elsewhere on the page. | New `ingest.locate_toyota_regions` locates cleaned text in original column order, records source rectangles, links the starred heading to its adjacent qualifier and flags unresolved tails. `ingest.ingest` saves regions, extraction flags and readable limits. V05 excludes the unresolved tail. All 597 v4 units have source-region metadata. One unfinished tail and six image-dependent units are flagged. |
| Overlapping intervals repeated the Porsche key instruction. Large source blocks mixed opposite actions. | `grounding.source_blocks`, `merge_spans`, `display_text` and `materialize` use owned source offsets, union overlapping intervals and group labelled procedures and dependent conditions. Equipment notes stay attached. Output is extractive. |
| A global model Boolean marked complete answers as partial. Conversely, filling a slot can still look complete on an unrelated passage. | `requested_parts`, `applicable_slots`, `block_limit`, `evaluate_selection`, `answers_condition` and `Pipeline._generate/_ask/_format_answer` assign per-vehicle question parts, record missing parts, enforce source ownership and label missing comparison vehicles. Evidence already selected for a different part may establish an explicit matching condition. |
| A model selection could omit one direction of a paired procedure or select a nearby feature in the same manual. | `paired_instructions` can retain the other explicitly requested operation when both labels name the same object in the same source. `feature_conflict` detects conflicting acronym/expansion headings. `quantity_supported` and `topic_terms` require an explicit subject and matching unit for recognized quantity requests and constrain guarantees. This coverage is incomplete, as W5 demonstrates. |

The application still uses one shared index, the existing MiniLM embedding model, BM25, RRF, the cross-encoder and local Qwen2.5:3B. No retriever, routing or model replacement was needed. The UI layout is inherited. Additional file changes are `environment.configure` for local cache paths, the default port in `app.py`, the development runner `regression.py`, new `tests/test_v4.py` and `tests/test_selection.py`, `freeze.py`, `holdout_run.py`, `smoke.py` and `audit/check.py`. The five v3 tests remain in `tests/test_sources.py`.

## Development scorecard

| Case | v3 finding | v4 finding | v4 source review |
|---|---|---|---|
| V01 | irrelevant | Pass | Controlled-access definition and deactivation instruction from BMW p8, with no unrelated speed. |
| V02 | Pass | Pass | Reduced visibility only and equipment qualification, Bronco p6. Includes the nearby switch instruction. |
| V03 | Pass | Pass | Climate control on touchscreen for both on and off, Mach-E p8. |
| V04 | irrelevant repeat | Pass | Carry the key and grip the handle. One flash and the tailgate unlocks with the driver’s door. Cayenne p4, no duplicated or locking procedure. |
| V05 | artifact | Pass | Sounds and pedal-response changes after brake operation need not indicate a malfunction. Toyota p11, no unfinished fragment. |
| V06 | irrelevant | irrelevant | Both stop conditions and stated fuel-saving purposes, with Porsche prerequisites and examples. Ownership is correct, but the response adds Bronco restart and Porsche ignition/safety-system information. |
| V07 | abstain | abstain | Correctly withheld a guaranteed maximum range. |
| H01 | notice | irrelevant | The physically divided highway and >20 mph condition, visible markings and clear blind spot are preserved on BMW p12. Adds an indicator-lever action to a prerequisites question. |
| H05 | notice irrelevant | Pass | Toyota p16 alone supports the message and icon, cancellation when the wheel is held, and reminder to grip it. |
| N1 | Pass | Pass | Five clips counterclockwise to remove and clockwise to refit, with the pin retention warning. Both owned procedures appear once on Bronco p23. |
| N2 | missing qualification irrelevant notice contextual | irrelevant | If equipped and broken white line on the target side, Toyota p19. The remaining operating-condition list is excessive for a marking-only question. |
| N3 | irrelevant | irrelevant | One short Mach-E flash versus two Cayenne flashes and two sounds, correctly attributed. The Porsche block adds opening a locked door from inside. |
| N4 | abstain | abstain | No guaranteed BMW parking duration asserted. |
| N5 | irrelevant artifact contextual | Pass | Five-digit code on the owner’s wallet card in the glove compartment and each number within five seconds. Mach-E p16 is readable. Some keypad background remains, without another operation. |

`abstain` means the expected abstention passed. `contextual` marks claims that lost required source context. Full outputs, individual timings, citations, selections and evaluation outcomes are in [scorecards.json](results/scorecards.json). Raw v4 development records retain the retrieval candidates, evidence and accepted source intervals.

## Independent run

The public questions and private key were frozen separately before inference. The runner hashed the key and read only public question text for answering, used fresh histories and created its output exclusively. The five questions were checked against the available prior question records and grounded in the original PDFs. For W5 the 30-page supplied excerpt was checked for pricing language, and the sensor-cover discussion was read directly. No post-holdout tuning or rerun occurred.

| Case | Vehicle, PDF page | Seconds | Tokens | Outcome |
|---|---|---:|---:|---|
| W1 | Bronco 19 | 7.49 | 42 | All facts and qualifications. The touchscreen navigation and adjustment procedure exceeded the question. |
| W2 | Cayenne 12 | 5.44 | 38 | All locations and both warnings. The trailing front/rear cupholder diagram captions failed presentation. |
| W3 | Bronco 10, Mach-E 10 | 7.81 | 69 | Passed. Both call-accept methods and touchscreen rejection attributed to each Ford. |
| W4 | BMW 19 | 6.61 | 44 | Passed. Preserved the equipment-dependent 20/40-second limits and app notification. |
| W5 | Land Cruiser 7 returned, 6 relevant background | 7.61 | 33 | Failed abstention. The selector chose a parts warning and the grounding layer accepted it for an exact price. No price was invented. |

Independent routing was correct on 5/5. Retrieval included all required answering evidence on 4/4 answerable cases. The W5 failure arises after retrieval. Its warning is accurate and owned by Toyota, but it answers a different question. W1 reflects evidence granularity and selection. W2 reflects extraction of diagram captions. No timeouts, invented numerical values, false refusals or cross-manual transfers were observed in this run.

## Test, interface and integrity checks

- All 20 focused tests passed, including the five inherited tests. The controls cover wrong ownership, missing comparison entries, competing feature headings, overlapping spans, equipment notes, warnings, quantities, a Bronco table footnote, clipped text, PDF geometry, citations and paired procedures. The full test log is in [tests.txt](results/tests.txt).
- Local Gradio on port 7866 returned HTTP 200. A real chat event answered the Mach-E heated exterior-mirror question with the rear-window condition and Mach-E PDF p17. The textbox cleared and the assistant reply appeared in chat. The server closed and the listening port was checked. This exercised the Gradio HTTP/client path; visual browser interaction was not separately assessed. [Smoke record](results/ui-smoke.json)
- The before/after SHA-256 audit matched all 2,116 protected files including the five original PDFs, with zero additions, removals or changes in the audited set. All frozen v4 file hashes were rechecked after the run. The existing local model digest, retrieval snapshot hashes, runtime options, corpus/vector hashes and source PDF hashes are recorded. [Protected comparison](audit/comparison.json) · [Frozen manifest](holdout/FREEZE_MANIFEST.json) · [Post-run freeze check](audit/freeze-check.json)
- The raw independent outputs are in [results.jsonl](holdout/results.jsonl). The frozen questions and rubric are in [key.json](holdout/key.json). [Launch instructions](README.md)

## Limitations

Slot coverage, labelled procedure matching and numerical checks are conservative heuristics. They cannot prove arbitrary semantic entailment or guarantee coverage of every requested part. Source rectangles give page-region provenance and can still contain surplus captions or adjacent instructions. There was no exhaustive visual audit of every page, table or equipment footnote. Small samples and a single new unsupported question limit reliability estimates. The price failure is sufficient reason to withhold integration. No changes were made to the answering pipeline after the freeze.
