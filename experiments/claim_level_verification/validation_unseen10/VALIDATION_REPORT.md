# Independent Validation — Claim-Level Qwen RAG

## Protocol and scoring

Exactly 10 frozen unseen questions were evaluated. The saved question inventory excluded 105 prior question texts. A ran once; B reused A drafts/evidence with the claim verifier and made no new model calls; C used the frozen selector/verifier and generated only where an A draft could not be reused. No tuning or post-freeze question changes were made.

Model: `qwen2.5:3b` (`357c53fb659c5076…`); A made 19 calls, B made 0, and C made 3 additional generations (U06, U09, U10).

The automated fields are the recorded pipeline/verifier statuses, claim decisions, citations and timings; they are not semantic accuracy scores. The outcome counts below are an independent manual comparison against the frozen answer key and retrieved source passages. `Correct abstention` applies only to U09/U10. B/U09 is separately marked not run because A produced no draft.

## Side-by-side metrics

| Metric | Original A | Claim-level only B | Selector + claim-level C |
|---|---:|---:|---:|
| Correct and complete answers | 1 | 1 | 1 |
| Partially correct answers | 5 | 4 | 3 |
| Incorrect answers | 0 | 0 | 1 |
| Correct abstentions | 2 | 1 | 2 |
| False refusals | 2 | 3 | 3 |
| Not run (no A draft) | 0 | 1 | 0 |
| Unsupported claims retained in final | 0 | 0 | 1 |
| Supported key-fact items removed by verification | 13 | 13 | 12 |
| Manual/page citation accuracy | 8/8 | 6/6 | 8/8 |
| Median verification latency | 0.43s | 0.54s | 0.75s |
| Median total response latency | 23.94s measured | 24.04s estimated | 10.91s estimated |

B/C verification latency is offline replay time for the saved drafts. C's total is a reconstruction with deterministic selection and the 3 actual additional generation times; it is not a second live end-to-end pass. Median verification cost rose by about 0.11s for B and 0.33s for C versus A. C's three extra generations took 35.16s in total.

Citation accuracy is manual/page-reference accuracy among issued citations. It does not mean every cited passage supports every clause; notably, C's U06 LTA expansion is not supported by the cited text.

## Case-by-case findings

- **U01 — A=false_refusal, B=complete, C=complete.** The spot-lamp passage was retrieved as E1 and selected by A. The raw draft states both required illuminated areas; only A's final verifier refused it. A/B/C causes: A: Whole-answer verification rejected a supported complete draft.; B: Both requested illuminated areas are present.; C: Both requested illuminated areas are present.
- **U02 — A=complete, B=false_refusal, C=false_refusal.** The retrieved and selected Mach-E passage exactly says to use the switch on the end of the lever. A retained it; B/C rejected the same correct draft as insufficient despite the direct match. A/B/C causes: A: Correct control and operation are stated.; B: Claim verifier rejected the exact supported control instruction.; C: Same verifier rejection; selector retained the relevant E1.
- **U03 — A=partial, B=partial, C=partial.** The complete BMW page-16 passage was retrieved and selected. The raw draft gives both strict thresholds, but overgeneralizes the acute-warning trigger: the source conditions that warning on a turn-indicator action or lane change. The compound claim also contains the supported nonresponse/intervention condition, which B/C discard with it. A/B/C causes: A: A keeps only >40 mph and omits the >12 mph warning threshold and intervention conditions.; B: Both >12 mph and >40 mph remain correct; the required intervention condition is dropped with the compound claim.; C: Same supported thresholds remain, but the compound claim rejection loses the intervention condition.
- **U04 — A=partial, B=partial, C=partial.** The selected page-3 unit's body contains the unlock/open effect, while its section metadata contains 'Press button C ... approx. 1 second.' A keeps the effect but drops control/duration; B/C keep control/duration but call the requested effect irrelevant. The answer key also requires that the tailgate opens, which A's draft does not state. A/B/C causes: A: The final omits button C and approximately 1 second; the draft also omits that the tailgate will open.; B: Control and duration are correct; the verifier wrongly drops the asked-for unlock/open effect.; C: Control and duration are correct; the verifier wrongly drops the asked-for unlock/open effect.
- **U05 — A=partial, B=false_refusal, C=false_refusal.** All four conditions were in retrieved and selected E1. A removes the ignition condition. B/C turn the bullet-form draft into a false refusal: ignition is labeled insufficient and engine/position claims are labeled not responsive despite being explicitly asked. A/B/C causes: A: Engine-off, visual-contact and receiver-range conditions remain; ignition-on is lost.; B: Every required condition is removed or rejected as irrelevant/insufficient.; C: Same relevance and bullet-segmentation failure as B.
- **U06 — A=partial, B=partial, C=incorrect.** Correct E1 (highways/expressways) and E2 (not junctions) were retrieved and selected. A/B omit both. The claim verifier marks the E1 highway fact contradicted by unrelated E4 lane restrictions; B also drops the junction fact. C retains the junction restriction but adds the unsupported expansion 'LTA (Lane Departure Warning)'—the cited passage only says LTA. A/B/C causes: A: Keeps the LTA link but misses highways/expressways and the junction restriction.; B: Keeps only the LTA link; verifier selects contradictory E4 over supporting E1 for the road-type claim.; C: Correctly states the junction restriction but omits highway/expressway use and retains an unsupported LTA expansion.
- **U07 — A=false_refusal, B=partial, C=partial.** Both correct charger passages were retrieved and selected. A falsely refuses the complete two-manual raw answer. B/C retain some Qi/device description but mark the requested one-device limits and power-state conditions irrelevant or insufficient, leaving the comparison incomplete. A/B/C causes: A: Original whole-answer verifier refuses both supported manual answers.; B: Both manual-specific answers are partial; required limits/conditions are removed.; C: Same saved drafts and verifier behavior as B; selector chose the correct evidence.
- **U08 — A=partial, B=false_refusal, C=false_refusal.** Both pairing passages were retrieved and selected. A's final truncates the steps. B/C split numbered procedures into standalone numerals and short fragments, then label the requested actions irrelevant/contradicted and refuse both manuals. A/B/C causes: A: Keeps only fragments of the Bronco and Mach-E initial pairing sequences.; B: Numbered-procedure segmentation prevents preservation of supported steps.; C: Same reused drafts and claim-splitting failure as B.
- **U09 — A=correct_abstention, B=not_run, C=correct_abstention.** The retrieved E1/E2 passages concern Traffic Jam Assist, not Emergency Driving Stop. The required stopping-distance evidence is absent from retrieval. A abstains; B has no A draft and was not run; C selects the related wrong-system passages, generates unsupported EDSS claims from them, then rejects them and abstains. A/B/C causes: A: Correct abstention; relevant EDSS evidence was not retrieved.; B: No A draft existed, so B verification was not run; this is not evidence of verifier performance.; C: Final abstains after rejecting the wrong-system generation; expected outcome is abstention.
- **U10 — A=correct_abstention, B=correct_abstention, C=correct_abstention.** The supplied Porsche guide has no MHz frequency; retrieved HomeLink setup passages do not establish one. A/B/C all abstain. A's draft asserts the absence without retrieved support; C additionally misreads QR/video setup text as a signal property. The unsupported additions do not survive. A/B/C causes: A: Correct abstention on an unsupported frequency request; raw absence claim is not retained.; B: Correct abstention after rejecting claims not grounded in retrieved passages.; C: Correct abstention; the generated QR/signal inference is rejected.

Raw A drafts, selected/retrieved passage text, B/C claim decisions (including source IDs and rejection reasons), final answers, and citation checks are retained per case in [VALIDATION_RESULTS.json](./VALIDATION_RESULTS.json). The frozen keys and page excerpts are in [QUESTIONS_AND_ANSWER_KEY.json](./QUESTIONS_AND_ANSWER_KEY.json).

## Recommendation

**Option 2 — Needs further improvement.** C had three false refusals (U02, U05, U08), compared with A's two (U01, U07), and it retained an unsupported LTA expansion in U06. Claim-level verification often removed supported details, while structured procedures and compound claims still trigger rejection. The unseen results do not justify integration.

No integration was performed. Original-project integrity: 170/170 baseline files unchanged; protected prior experiment and source-PDF checks: passed. See [INTEGRITY_REPORT.json](./INTEGRITY_REPORT.json).
