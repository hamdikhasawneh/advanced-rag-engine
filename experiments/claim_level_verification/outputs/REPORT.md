# Focused10 claim-level verification experiment

Offline replay of saved evidence and drafts. NLI is a signal only; every retained claim also passes lexical, manual-ownership, number/unit, negation, control-name, and qualifier checks. The experiment is not production certification.

## A/B/C summary

| Case | A original | B claim-only | C selector + claim verifier |
|---|---|---|---|
| 01 | insufficient_evidence: The selected passages do not establish an answer. Missing evidence is not a prohibition or proof of feature absence. | not_run_no_saved_draft:  | partial_coverage: **Porsche Cayenne** Turn the rotary knob on the right to switch among views. Press the rotary button to open the submenus. The guide says th |
| 02 | insufficient_evidence: I could not verify a complete answer from the available text. Control symbols or diagrams may require viewing the cited PDF. | verified: **BMW** After BMW Emergency Stop Assistant gives its pre-warning, braking begins after 5 seconds. The system will keep the vehicle in lane ( | verified: **BMW** After BMW Emergency Stop Assistant gives its pre-warning, braking begins after 5 seconds. The system will keep the vehicle in lane ( |
| 03 | insufficient_evidence: I could not verify a complete answer from the available text. Control symbols or diagrams may require viewing the cited PDF. | verified: **Ford Mustang Mach-E** The heated exterior mirrors on your Mach-E activate when you switch on the heated rear window. **Sources:** Ford Mus | verified: **Ford Mustang Mach-E** The heated exterior mirrors on your Mach-E activate when you switch on the heated rear window. **Sources:** Ford Mus |
| 04 | verified: **Ford Bronco** The system can be turned on and off using the touchscreen interface. **Sources:** Ford Bronco 2024 Quick Reference Guide - P | verified: **Ford Bronco** The rear occupant alert system in the Ford Bronco monitors vehicle conditions, specifically when the rear doors are opened a | verified: **Ford Bronco** The rear occupant alert system in the Ford Bronco monitors vehicle conditions, specifically when the rear doors are opened a |
| 05 | verified: **Toyota Land Cruiser** In such situations, the driver should ensure they have clear visibility of their surroundings. If the Traffic Jam As | partial_coverage: **Toyota Land Cruiser** The driver should ensure they have clear visibility of their surroundings. If the Traffic Jam Assist function displa | partial_coverage: **Toyota Land Cruiser** The driver should ensure they have clear visibility of their surroundings. If the Traffic Jam Assist function displa |
| 06 | verified: **Ford Bronco** You should touch the inside of the tailgate handle to unlock or the lock button on the top of the tailgate handle to lock. * | verified: **Ford Bronco** With the passive key within 3 ft (1 m) of the tailgate, touch the lock button on the top of the tailgate handle to lock. **S | verified: **Ford Bronco** With the passive key within 3 ft (1 m) of the tailgate, touch the lock button on the top of the tailgate handle to lock. **S |
| 07 | insufficient_evidence: I could not verify a complete answer from the available text. Control symbols or diagrams may require viewing the cited PDF. | verified: **BMW** Stepping on the brake will not interrupt the Emergency Stop Assistant. **Sources:** BMW Driver Assistance Guide (2024) - PDF page 17 | verified: **BMW** Stepping on the brake will not interrupt the Emergency Stop Assistant. **Sources:** BMW Driver Assistance Guide (2024) - PDF page 17 |
| 08 | insufficient_evidence: The selected passages do not establish an answer. Missing evidence is not a prohibition or proof of feature absence. | not_run_no_saved_draft:  | verified: **Ford Bronco** With the passive key within 3 ft (1 m) of the tailgate, touch the lock button on the top of the tailgate handle to lock. **S |
| 09 | insufficient_evidence: I could not verify a complete answer from the available text. Control symbols or diagrams may require viewing the cited PDF. | verified: **Ford Bronco** If equipped, the cruise speed setting result is displayed in the instrument cluster. The indicator, the current gap setting, | verified: **Ford Bronco** If equipped, the cruise speed setting result is displayed in the instrument cluster. The indicator, the current gap setting, |
| 10 | insufficient_evidence: The selected passages do not establish an answer. Missing evidence is not a prohibition or proof of feature absence. | not_run_no_saved_draft:  | insufficient_evidence: The retrieved evidence does not specify the target temperature. |

## Evidence audit

- B supported, relevant claims retained: 16.
- B relevant claims rejected as contradicted/insufficient: 7.
- C supported, relevant claims retained: 22.
- C relevant claims rejected as contradicted/insufficient: 14.
- C supported and relevant claims incorrectly removed: 0.
- C unsupported claims retained: 0.
- C false-refusal recoveries over A: 02, 03, 07, 08, 09.
- C partial recoveries over A: 01.
- Unsupported-claim removals and any supported-but-irrelevant claims are listed per claim in `focused10_comparison.json`.
- Citation ownership/page checks are recorded for B/C; citations are generated only from retained same-manual claims.
- C manual/page citation checks passed: 9/9 answers with citations.
- New Qwen generation was limited to: 01, 08.
- Case 10 remains an abstention test: no target mirror temperature is stated in its retrieved passages.

## Latency

- Local NLI model initialization: 7.364s.
- Targeted generation cases: 01, 08; final-prompt Qwen latency: 33.813s.
- Qwen calls across prompt iterations: 6; the final replay used isolated response caches.
- Median original/B/C verification latency, added latency, and selector latency are computed below.
- Per-case original and B/C verification, plus selector/generation times, are in `focused10_comparison.json` and `comparison.csv`.

## Limitations

- Cases 1 and 8 have no saved drafts; their C answers depend on targeted local Qwen generations and are verified claim by claim.
- The selector operates only over already-retrieved candidates. It cannot recover passages that retrieval omitted; case 5's poor-visibility warning remains absent.
- NLI and lexical overlap can still misread relations. Critical-detail guards reduce, but do not eliminate, that risk.
- Focused10 was used for diagnosis/tuning, not as evidence of generalization. A separate validation set is still needed before integration.

- Median per-case verifier across 7 matched cases: A 289.0 ms; B 539.7 ms; C 502.4 ms.
- Median added verifier latency: B +250.7 ms; C +213.4 ms.
- Median new selector latency: 0.136 ms.

## Integrity

- Original-project baseline: 170/170 files match SHA-256; 0 changed, 0 missing.
- Experimental code, caches, logs, and outputs are isolated under `experiments/claim_level/`.
