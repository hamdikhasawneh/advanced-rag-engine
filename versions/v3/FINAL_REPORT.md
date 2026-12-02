# Isolated v3 evaluation

Five focused tests passed. The prior seven questions were development regressions. The final live regression recovered the required facts for all six answerable questions, and V07 abstained. V01 included a second cited but unnecessary speed passage, V04 repeated prerequisites and included locking steps, and V05 retained a trailing extraction fragment. V06 kept Bronco and Porsche attribution separate. H01 and H05 contained their previously requested facts but carried unnecessary incompleteness notices. H05 included an extra page.

On V01-V07, median end-to-end latency was 11.16 s, compared with 19.51 s in the saved v2 run. Median Ollama time was 10.57 s versus 19.28 s; median generated tokens 43 versus 168. Retrieval medians were 0.58 s versus 0.38 s. Runs occurred at different times; these are observations rather than a hardware-controlled speed test.

## Independent frozen evaluation
| Case | Result | Seconds |
|---|---|---:|
| N1 | Correct five clips, directions, and retention warning; Bronco p. 23. | 7.98 |
| N2 | Correct broken white line on target side; Toyota p. 19. Missing equipment qualification, unnecessary cancellation material and partial notice. | 14.04 |
| N3 | Correct one short Mach-E flash versus two Cayenne flashes and tones; pp. 16 and 4 respectively. Excess unrelated operations. | 16.30 |
| N4 | Appropriate abstention on guaranteed BMW parking duration. | 8.13 |
| N5 | Correct Mach-E code location and interval, p. 16; serious presentation defect from interleaved source columns and unrelated fragments. | 7.86 |

Median latency 8.13 s. Three of four answerable questions contained all frozen facts, plus one appropriate abstention. This counts factual coverage only: N5 is not a clean user-facing answer. No observed transferred vehicle claims or false refusals. Source quotation constrains authorship but does not guarantee that selection, extraction, or context is correct. No post-holdout tuning. Local Gradio page and real chat event passed via port 7865, then the smoke server closed.
