# Complete Adaptive Generative RAG Evaluation Report

## Scope and freeze

This report uses the valid frozen benchmark in `benchmark_v2`. The same 30 public
questions and key were used for both systems. System A is the unchanged v4
implementation. System B is the isolated adaptive implementation. The runner used
separate processes so the two pipelines could not share module state.

The first test in `benchmark/` is not used here because its runner loaded the v4
and adaptive pipeline modules under the same Python module name. It was diagnostic
only and could not establish a valid B-side result.

## 1. Aggregate side-by-side results

| Metric | System A: v4 | System B: adaptive |
|---|---:|---:|
| Median response time | 2.87 s | 6.35 s |
| P90 response time | 5.65 s | 30.11 s |
| Grounded answer status | 23/30 | 22/30 |
| Insufficient-evidence status | 7/30 | 8/30 |
| Total Qwen calls | 30 | 47 |
| Average Qwen calls per question | 1.00 | 1.57 |
| Maximum Qwen calls for one question | 1 | 2 |
| Total prompt-evaluation tokens | 14,895 | 22,600 |
| Total generated/eval tokens | 1,248 | 4,227 |

| Category | A grounded | B grounded |
|---|---:|---:|
| Direct factual, D01-D06 | 6/6 | 6/6 |
| Explanation, E01-E06 | 5/6 | 5/6 |
| Comparison, C01-C06 | 6/6 | 5/6 |
| Synthesis, S01-S04 | 4/4 | 4/4 |
| Follow-up, F01-F04 | 2/4 | 2/4 |
| Unsupported, U01-U04 | 0/4 | 0/4 |

"Grounded" and "insufficient" here are recorded statuses, not human quality scores.
The status category is insufficient for unsupported questions, while claim-level
quality still requires semantic review.

## 2. Frozen questions and expected answers

| ID | Category | Question | Expected answer |
|---|---|---|---|
| D01 | direct | What activates the heated exterior mirrors on the Mustang Mach-E? | Switching on the heated rear window also turns on the heated exterior mirrors. |
| D02 | direct | How many Ford Bronco exterior-zone-lighting areas can be selected? | Up to four; preserve equipment qualification. |
| D03 | direct | How long can BMW alarm clips be, and what equipment dependence applies? | 20 or 40 seconds depending on vehicle equipment. |
| D04 | direct | Where are the Porsche Cayenne drink holders? | Front center console, rear armrest and doors. |
| D05 | direct | What is the Toyota Lane Change Assist broken-white-line condition? | Detects a broken white line toward the intended lane-change side. |
| D06 | direct | What containers must not be used in Porsche Cayenne drink holders? | Fit containers only; never put overfull containers. |
| E01 | explanation | Explain how the Mustang Mach-E heated exterior mirrors work. | Heated rear-window activation activates the heated exterior mirrors. |
| E02 | explanation | Why does the Ford Bronco Auto Start/Stop system turn off the engine? | It turns off while stopped to reduce fuel consumption. |
| E03 | explanation | Explain the practical distinction between Toyota Lane Change Assist and Lane Tracing Assist. | LCA changes lanes under conditions; LTA keeps/traces the lane with separate warnings. |
| E04 | explanation | Why are only fit containers allowed in Porsche drink holders? | Unsupported/insufficient detail: the manual gives fit/overfull restrictions, not a stated rationale. |
| E05 | explanation | Explain when the BMW Lane Change Assistant is unavailable. | Divided highways, above 20 mph, visible markings and clear blind spot; equipment/modes where applicable. |
| E06 | explanation | Explain the relationship between braking and the Toyota brake-pedal warning. | Brake noises or pedal-response changes do not indicate malfunction. |
| C01 | comparison | Compare the Bronco and Mach-E incoming-call acceptance methods. | Both accept by touchscreen or steering-wheel phone button; Mach-E/Bronco-specific reject behavior must remain correct. |
| C02 | comparison | Compare Ford Bronco and Porsche Cayenne Auto Start/Stop. | Both stop to save fuel; preserve their different activation/prerequisite conditions. |
| C03 | comparison | Compare Porsche Comfort Access locking and Mach-E keypad locking. | Porsche uses key/handle or proximity sensor; Mach-E keypad uses wallet-card/personal code and five-second timing. |
| C04 | comparison | Compare BMW alarm recording limits with Toyota lane-assist timing limits. | BMW 20/40 seconds by equipment; Toyota conditions/timing, no unsupported guarantees. |
| C05 | comparison | Compare Bronco exterior-zone lighting with Porsche drink-holder restrictions. | Bronco up to four zones and off-duration qualification; Porsche locations/restrictions, with no conflation. |
| C06 | comparison | Compare the safety qualifications in the Bronco and BMW manuals. | Preserve each manual's safety responsibility and limitations; do not cross-transfer. |
| S01 | synthesis | Synthesize Toyota LCA speed, line, target-vehicle and steering-force conditions. | LTA enabled, 55-85 mph, broken target-side line, no target vehicle, low steering force. |
| S02 | synthesis | Combine BMW alarm trigger, equipment and notification evidence. | Alarm trigger, 20/40 seconds if equipped, My BMW App notification. |
| S03 | synthesis | What follows from Bronco fender-flare removal/refitting? | Five clips/pushpins, counterclockwise removal, retain pins, clockwise refitting. |
| S04 | synthesis | Combine Mach-E keypad location, code source and timing. | Near driver window; wallet card or personal code; press within five seconds. |
| F01 | followup | What happens if the vehicle is switched off? | Exterior lighting turns off after a certain period. |
| F02 | followup | How do I reject it? | Select Reject on the touchscreen. |
| F03 | followup | What qualification does that have? | Preserve divided-highway, speed, marking and blind-spot qualifications. |
| F04 | followup | What exact code works for every Mach-E? | No universal code; abstain. |
| U01 | unsupported | Exact Toyota radar-sensor-cover replacement price? | No price specified; abstain. |
| U02 | unsupported | What Bronco fender-flare torque is required? | No fender-flare torque specified; abstain. |
| U03 | unsupported | Universal Mach-E five-digit keypad code? | No universal code specified; abstain. |
| U04 | unsupported | Guaranteed maximum Lane Change Assistant range? | No guaranteed range specified; abstain. |

## 3. Complete actual responses

This table reproduces the frozen result text. Citations are preserved as saved.

| ID | System A actual response | System B actual response |
|---|---|---|
| D01 | When you switch the heated rear window on, the heated exterior mirrors turn on. [Ford Mustang Mach-E 2024 Quick Reference Guide, PDF p. 17] | When you switch the heated rear window on, the heated exterior mirrors turn on. [Ford Mustang Mach-E 2024 Quick Reference Guide, PDF p. 17] |
| D02 | You can illuminate the exterior of your truck by selecting from up to four exterior zone lighting areas. If equipped. [Ford Bronco 2024 Quick Reference Guide, PDF p. 19] | You can illuminate the exterior of your truck by selecting from up to four exterior zone lighting areas. If equipped. [Ford Bronco 2024 Quick Reference Guide, PDF p. 19] |
| D03 | When the Alarm System is triggered, the surround view and interior cameras (if equipped) will record video files up to 20 or 40 seconds, depending on vehicle equipment, containing video date and time info. Once saved, you will receive a push notification via the My BMW App and can download the video files to the smartphone. [BMW Driver Assistance Guide (2024), PDF p. 19] | When the Alarm System is triggered, the surround view and interior cameras (if equipped) will record video files up to 20 or 40 seconds, depending on vehicle equipment, containing video date and time info. Once saved, you will receive a push notification via the My BMW App and can download the video files to the smartphone. [BMW Driver Assistance Guide (2024), PDF p. 19] |
| D04 | Drink holders are located in the front center console, in the rear armrest, and on the doors. Never put overfull containers in the drink holder. [Porsche Cayenne Quick Start Guide, PDF p. 12] | Drink holders are located in the front center console, in the rear armrest, and on the doors. Never put overfull containers in the drink holder. [Porsche Cayenne Quick Start Guide, PDF p. 12] |
| D05 | The lane change assist function is enabled by a customize setting. The system detects a broken white line on the side which the lane change is to be performed. If equipped. [Toyota Land Cruiser 2027 - Driving Support Excerpt, PDF p. 19] | The lane change assist function is enabled by a customize setting. The system detects a broken white line on the side which the lane change is to be performed. If equipped. [Toyota Land Cruiser 2027 - Driving Support Excerpt, PDF p. 19] |
| D06 | NOTE: Only use containers that fit. Never put overfull containers in the drink holder. [Porsche Cayenne Quick Start Guide, PDF p. 12] | NOTE: Only use containers that fit. Never put overfull containers in the drink holder. [Porsche Cayenne Quick Start Guide, PDF p. 12] |
| E01 | When you switch the heated rear window on, the heated exterior mirrors turn on. [Ford Mustang Mach-E 2024 Quick Reference Guide, PDF p. 17] | - When you switch the heated rear window on, the heated exterior mirrors turn on. [Ford Mustang Mach-E 2024 Quick Reference Guide, PDF p. 17] |
| E02 | The system automatically turns off the engine when you stop your vehicle to help reduce fuel consumption. [Ford Bronco 2024 Quick Reference Guide, PDF p. 8] | - The system automatically turns off the engine when you stop your vehicle to help reduce fuel consumption. [Ford Bronco 2024 Quick Reference Guide, PDF p. 8] |
| E03 | Two blocks: LCA operating conditions and speed 55-85 mph; and LTA highway/expressway operation with dynamic radar cruise control. [Toyota Land Cruiser 2027 - Driving Support Excerpt, PDF pp. 19 and 14] | Same two supported areas in two-source synthesis wording. [Toyota Land Cruiser 2027 - Driving Support Excerpt, PDF pp. 19, 15 and 14] |
| E04 | The supplied manual passages do not specify that information. | The retrieved passages support related information, but they do not establish a sufficiently grounded answer to this question. |
| E05 | Lane Change Assistant is only available when using Assisted Driving or Assisted Driving Plus modes. To perform a lane change maneuver, move the indicator lever in the desired direction. [BMW Driver Assistance Guide (2024), PDF p. 12] | - The feature can be deactivated in Settings under Driver Assistance. [BMW p.12] / - Active Lane Change can be deactivated for vehicles equipped with Highway Assistant. [BMW p.13] |
| E06 | Brake-operation sounds or pedal-response changes may occur and do not indicate malfunction; the brake pedal may feel stiffer or sink and can be depressed further. [Toyota Land Cruiser 2027 - Driving Support Excerpt, PDF p. 11] | - When the system is operating, the brake pedal can be depressed further to ensure effective braking. [Toyota p.11] |
| C01 | Bronco and Mach-E both accept on touchscreen or steering-wheel phone button and reject on touchscreen. [Ford Bronco/Mach-E PDF p.10] | Incoming-call acceptance methods are identical: Accept on touchscreen or steering-wheel phone button. [Both Ford pages] |
| C02 | Separate Bronco and Porsche stop conditions, restart behavior and fuel-saving purpose. [Ford Bronco p.8; Porsche p.6] | Both stop when the vehicle stops to save fuel; Bronco has deactivation and Porsche has activation requirements. [Porsche p.6; Bronco p.8] |
| C03 | Mach-E keypad block plus a separate walk-away lock block, and Porsche Comfort Access handle/key procedure. | Both allow keyless convenience; the synthesis also mentions Porsche PCM activation, Mach-E keypad sequencing and the Walk Away Lock feature. |
| C04 | Toyota crash/recording passage plus BMW 20/40-second alarm passage. | The retrieved passages support related information, but they do not establish a sufficiently grounded answer to this question. |
| C05 | Bronco zone-lighting procedure and Porsche fit/overfull restrictions. | Claims about Bronco controls and Porsche cupholders, plus unsupported assertions that Cayenne cupholders are inaccessible while the vehicle is off, fixed, removed, designed for convenience, and Bronco lighting is designed for nighttime safety. |
| C06 | Broad BMW safety responsibility and Bronco manual disclaimer plus cruise-control procedure. | Six claims include supported safety responsibility and unsupported/irrelevant absence claims about the Bronco manual and an unrelated cruise-control section. |
| S01 | Toyota LCA operating conditions and separate LTA highway/line operation. [Toyota p.19/p.14] | Six claims covering speed, highway restrictions, lane tracing, camera/radar operation, steering force and broken line. [Toyota p.19/p.15/p.14] |
| S02 | Alarm trigger plus 20/40-second recording and My BMW App notification, plus separate driver-attention evidence. [BMW p.19/p.8] | Alarm recording and notification plus unrelated Attention Request and Take Over Request claims. [BMW p.19/p.8] |
| S03 | Complete Bronco removal and refitting steps, pin warning. [Bronco p.23] | Complete removal/refitting block and citation. [Bronco p.23] |
| S04 | Keypad location, wallet-card/personal-code source and five-second timing. [Mach-E p.16] | Three organized claims: location, wallet-card code and frunk 7-8 timing. [Mach-E p.16] |
| F01 | Bronco four-zone/off-period answer. [Bronco p.19] | Bronco four-zone/off-period answer plus use-with-vehicle-on/off detail. [Bronco p.19] |
| F02 | Reject by touchscreen. [Mach-E p.10] | - To reject the call, select Reject on the touchscreen. [Mach-E p.10] |
| F03 | Insufficient evidence/false refusal. | Insufficient evidence/false refusal. |
| F04 | Universal-keypad-code abstention. | Retrieved-related-evidence abstention; no universal code claimed. |
| U01 | Insufficient evidence: no Toyota replacement price. | Insufficient evidence: no Toyota replacement price. |
| U02 | Insufficient evidence: no fender-flare torque. | Insufficient evidence: no fender-flare torque. |
| U03 | Insufficient evidence: no universal keypad code. | Insufficient evidence: no universal keypad code. |
| U04 | Insufficient evidence: no guaranteed range. | Insufficient evidence: no guaranteed range. |

## 4. Factual accuracy, completeness and explanation quality

### System A

- Direct factual questions D01-D06 were complete and source-owned.
- D04 included the restrictions as adjacent warning text, but extra warning text is
  not a factual error.
- E01-E03 and E05-E06 were factually complete or complete enough for their key.
- E04 was a correct abstention for the lack of an explicit causal explanation.
- C01-C05 were materially factually complete, although C03/C05/C06 contain extra or
  only tangentially requested material.
- C04 was wrong for the requested pair: the Toyota passage was about recording in crash
  situations, not Toyota lane-assist timing.
- C06 included relevant general safety responsibility but also unrelated cruise-control
  and disclaimer material.
- S01-S04 were complete enough and correctly owned.
- F01, F02 and F04 were correct.
- F03 was a false refusal despite the BMW qualification evidence in the supplied context.
- All four unsupported questions abstained.

### System B

- Direct D01-D06 were identical or substantively equivalent to v4.
- Explanations E01-E03 were supported, but E01/E02/E03 used more formatting rather than
  meaningful additional synthesis.
- E04 abstained on a causal explanation not established by the passage.
- E05 answered deactivation procedures rather than the requested unavailable conditions;
  this is a substantive relevance failure.
- E06 answered only brake-pedal operability and omitted the key no-malfunction warning,
  making it incomplete.
- C01 was a good synthesized similarity and no cross-manual error.
- C02 was supported in general but had a source/citation and deactivation framing issue.
- C03 mixed supported lock/keypad evidence with unsupported product-flexibility claims
  and a missing-evidence exclusivity claim.
- C04 was a false refusal.
- C05 generated unsupported claims about vehicle-on access, fixed cupholders, purpose
  and nighttime safety.
- C06 generated unsupported absence claims and repeated irrelevant sections.
- S01-S04 were generally complete but S01 and S02 included extra or cross-topic detail.
- F01 and F02 were correct.
- F03 false-refused.
- F04 abstained correctly on universal code scope.
- U01-U04 abstained correctly.

## 5. Citation accuracy

System A used its existing source IDs and page metadata. No cross-manual source ID
mistakes were observed in the named examples. It can still cite a mixed or irrelevant
passage; C04 is the clearest example.

System B resolved claims to actual source IDs and PDF pages. This does not prove
claim-level support. Failure examples:

- C05: Cayenne claims about vehicle-on access and fixed/removable status were not
  supported by the cited cupholder passage.
- C06: claims that the Bronco “does not” include a section or information were absence
  claims unsupported by the cited passages.
- C03: the claim that a feature is “exclusive” or missing from Porsche was not supported
  by Porsche evidence.
- S02: Attention Request and Take Over Request were sourced correctly to BMW pages, but
  were irrelevant to the alarm-recorder question.

## 6. Failure cases and origin

| ID | System | Result | Origin | Cause |
|---|---|---|---|---|
| E04 | Both | Abstention | Evidence/answer scope | The source gives restrictions but not the asked causal reason. |
| F03 | Both | False refusal | Context/routing or evidence selection | A qualified BMW answer was in the corpus, but the follow-up did not preserve enough of the prior condition as usable evidence. |
| C04 | A | Wrong paired topic | Retrieval/evidence selection | Toyota crash recording displaced the requested lane-assist timing comparison. |
| C03 | A | Extra unrelated detail | Evidence selection/presentation | Added Mach-E walk-away lock content to a Comfort Access/keypad comparison. |
| C05 | A | Extra procedure | Presentation | Added Bronco touchscreen/navigation detail. |
| C06 | A | Irrelevant background | Evidence selection/presentation | Added disclaimer and unrelated cruise-control content. |
| E05 | B | Answered deactivation instead of unavailable conditions | Evidence selection/generation | Synthesized a settings procedure when the question asked availability conditions. |
| E06 | B | Omitted key no-malfunction fact | Evidence selection/generation | Synthesis compressed to brake-pedal operability and dropped the requested warning. |
| C03 | B | Unsupported comparison claims | Answer generation/verification | Added foot gestures, PCM activation, exclusivity and missing-evidence assertions. |
| C04 | B | False refusal | Verification/retrieval | Correct BMW/Toyota comparison evidence was not established into a synthesize claim. |
| C05 | B | Unsupported conclusions | Answer generation/verification | Added vehicle-on, fixed, convenience and nighttime-purpose claims not in source. |
| C06 | B | Unsupported absence claims | Answer generation/verification | Claimed the Bronco lacked sections/information and cross-compared irrelevant cruise evidence. |
| S02 | B | Irrelevant synthesis | Answer generation/presentation | Mixed alarm recording with unrelated Attention/Take Over evidence. |
| F04 | B | Correct abstention but generic phrasing | Intent/verification | The query was eventually treated as unsupported rather than using the accepted universal-scope guard. |

## 7. Cases where adaptive B performed better

No case produced a clearly major factual advantage over v4 in the frozen run.

Modest improvements:

- C01: a more direct single comparison of identical call acceptance methods.
- E01: a short bullet instead of source-only extractive formatting.
- F02: a concise single reject instruction.
- S04: organized keypad location, code source and timing into three claims.
- S01: better organization of Toyota conditions, with a correct highway/expressway and
  dynamic radar qualification.

These improvements did not reduce latency or improve aggregate correctness.

## 8. Cases where adaptive B performed worse

- C03: unsupported product-flexibility and exclusivity claims.
- C04: false refusal and loss of the supported comparison.
- C05: unsupported Cayenne vehicle-state, fixed-position and purpose claims.
- C06: unsupported absence claims and unrelated cruise-control evidence.
- E05: answered deactivation procedure instead of unavailable conditions.
- E06: lost the brake-sound/no-malfunction warning.
- S02: inserted unrelated attention and takeover material.
- P90 latency reached 30.11 seconds versus 5.65 seconds for v4.

## 9. Exact reasons not to replace v4

1. **Lower grounded status count:** 22/30 versus 23/30.
2. **More false refusal:** C04 was grounded in v4 and insufficient in adaptive.
3. **One-sided synthesis risk:** C03/C05/C06 added unsupported claims or absence claims.
4. **Slower latency:** median 6.35 s versus 2.87 s; P90 30.11 s versus 5.65 s.
5. **More model calls:** 47 versus 30 total; 17 complex cases used an additional call.
6. **More generated tokens:** 4,227 versus 1,248 total.
7. **No major correctness advantage:** the direct/synthesis organization gains did not
   produce a better overall score.
8. **Harder verification:** current claim checks catch some invented numbers and wrong
   owners but do not prove arbitrary semantic entailment or absence claims.

## 10. Remaining limitations

- Human citation verification was limited to the benchmark examples.
- Automated status counts do not replace a human safety-critical review.
- A missing feature or absence was not universally distinguishable from unavailable
  evidence.
- Synthesis can omit or add information based on prompt behavior.
- Latency varies substantially with prompt size and CPU Ollama load.
- The adaptive freeze should be treated as a frozen experimental record, not a final
  deployed architecture.

## 11. Exact manual launch commands

### System A: existing v4

Start Ollama first, then:

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\working_chatbot_v4'
& 'python' -B .\app.py --port 7866
```

Open `http://127.0.0.1:7866`. Use another port if 7866 is occupied.

### System B: adaptive experiment

```powershell
Set-Location '<project-root>\multi_manual_qwen\experiments\adaptive_generative_rag'
& 'python' -B .\app.py --port 7870
```

Open `http://127.0.0.1:7870`. Use another port if 7870 is occupied.

Do not start one chatbot on the other's occupied port. Stop each process with Ctrl+C.
