# Frozen Six-Question Holdout

One pass of the frozen isolated implementation. The holdout key was checked before inference; no prompt, threshold, routing, or code changes were made during this run.

- Model: `qwen2.5:3b` (`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`)
- Corpus SHA-256: `875e3b0da7f48eb9a1e20596ab1d9c0098a9cb1ce09447ca9cecf2218c2a5b22`
- Question-key SHA-256: `219cbf0d77a388035ab66368b192a56cdc960acc7b714cad40fdf4b39545b87b`
- Qwen inference calls: 6
- Median end-to-end question latency: 9.59 s

## Automated outcomes

| Outcome | Count |
|---|---:|
| expected source not selected | 1 |
| source complete | 3 |
| partial or citation failure | 1 |
| correct abstention | 1 |

Every answer is rendered as exact source text, not a generated paraphrase. Automated `source_complete` means the frozen key's cited unit(s) were selected, the manual/page references matched, and quoted text matched the indexed source. It is not a general semantic-accuracy score.

## Cases

### H01 — expected_source_not_selected

- Question: What conditions must be true before the BMW Lane Change Assistant is available?
- Route: bmw_adas_2024
- Latency: 20.31 s; model calls: 1
- Failure cause: retrieval
- Answer: ### BMW  The following passage is quoted from the supplied guide:  > **Section:** HIGHWAY ASSISTANT. / Prerequisites:  > •Conditions must be appropriate (i.e., visible lane markings, adequate lane width, no inclement weather conditions) •The vehicle must be located in an area with sufficient cellular connectivity •User must have an active ConnectedDrive contract linked to the vehicle •The Data Privacy setting is turned on. For more information, visit faq.bmwusa.com and search “Highway Assistant” •The steering wheel light elements must be enabled in the settings, see Assisted Driving Mode Plus page •Assisted Driving Plus must be enabled in the settings menu, see Assisted Driving Mode Plus page In the navigation menu under Suggestions > Availability Map you can see the roads highlighted in green where Highway Assistant is available.  **Source:** BMW Driver Assistance Guide (2024) — PDF page 9  > **Section:** TRAFFIC JAM ASSISTANT. / Prerequisites:  > •Feature available on controlled access highways and at speeds up to 40 mph •Conditions must be appropriate (i.e., visible lane markings, adequate lane width, no inclement weather conditions) •A vehicle in close proximity ahead •The steering wheel light elements must be enabled in the settings, see Assisted Driving Mode Plus page •Assisted Driving Plus must be enabled in the settings menu, see Assisted Driving Mode Plus page  **Source:** BMW Driver Assistance Guide (2024) — PDF page 10  > **Section:** LANE CHANGE ASSISTANT. / Performing a lane change:  > Lane Change Assistant is only available when using Assisted Driving or Assisted Driving Plus modes. To perform a lane change maneuver, move the indicator lever in the desired direction.  **Source:** BMW Driver Assistance Guide (2024) — PDF page 12

### H02 — source_complete

- Question: What downhill speed range can the Ford Bronco Hill Descent Control maintain, and what happens above its upper limit?
- Route: ford_bronco_2024
- Latency: 5.38 s; model calls: 1
- Failure cause: none
- Answer: ### Ford Bronco  The following passage is quoted from the supplied guide:  > **Section:** HILL DESCENT CONTROL  > This feature can maintain vehicle speeds on downhill grades between 2–20 mph (3–32 km/h). Above 20 mph (32 km/h), the system remains on but the descent speed cannot be set or maintained. To switch this feature on and set the descent speed, do the following: 1. Press the hill descent button in the console mounted G.O.A.T. MODES control. An indicator illuminates in the instrument cluster when the system is active. 2. To increase or decrease the descent speed, press the accelerator or brake pedal, or use the SET + and SET - buttons on the steering wheel. Once you reach the preferred speed, remove your feet from the pedals. For more detailed information, refer to your Owner’s Manual.  **Source:** Ford Bronco 2024 Quick Reference Guide — PDF page 15

### H03 — source_complete

- Question: When is the Ford Mustang Mach-E Pedestrian Alert System on, and why does it make a sound?
- Route: ford_mustang_mache_2024
- Latency: 4.17 s; model calls: 1
- Failure cause: none
- Answer: ### Ford Mustang Mach-E  The following passage is quoted from the supplied guide:  > **Section:** PEDESTRIAN ALERT SYSTEM  > Due to the quiet operation of electric vehicles at low speeds, the system creates a subtle sound to alert pedestrians. The system is on when your vehicle is running and not in park (P). Some sound may be audible in the passenger compartment.  **Source:** Ford Mustang Mach-E 2024 Quick Reference Guide — PDF page 18

### H04 — source_complete

- Question: What does E-CHARGE mode do in the Porsche Cayenne E-Hybrid, and what does the guide say about charging while driving in the city?
- Route: porsche_cayenne_quickstart
- Latency: 8.27 s; model calls: 1
- Failure cause: none
- Answer: ### Porsche Cayenne  The following passage is quoted from the supplied guide:  > **Section:** What do I need to know about the different E-Hybrid driving modes? / E-CHARGE Mode  > In E-CHARGE mode, the high-voltage battery can be charged while driving. This mode is useful for specifically increasing the electric range, particularly on journeys with a high level of combustion-engine driving. The high-voltage battery can be charged when driving on a highway, for example, so that an urban route can then be driven using purely electric power. When driving in the city, the high-voltage battery is not charged using the combustion. Activating E-CHARGE mode: ▶ Vehicle ▶ Drive▶ Hybrid mode▶ E-CHARGE  **Source:** Porsche Cayenne Quick Start Guide — PDF page 19

### H05 — partial_or_citation_failure

- Question: What does the Toyota Land Cruiser LTA display when it detects the driver is not holding the steering wheel, and what happens if the driver grips it?
- Route: toyota_land_cruiser_2027_assistance
- Latency: 10.96 s; model calls: 1
- Failure cause: citation_or_output
- Answer: ### Toyota Land Cruiser  The following passage is quoted from the supplied guide:  > **Section:** LTA (Lane Tracing Assist)  > ■Hands off steering wheel warning operation ●When the system determines the driver is not holding the steering wheel, a message urging the driver to grip the steering wheel and the icon shown in the illustration will be displayed on the multiinformation display to warn the driver. If the system detects that the steering wheel is held, the warning will be canceled. When using the system, make sure to grip the steering wheel firmly, regardless of whether the warning is operating or not.  **Source:** Toyota Land Cruiser 2027 - Driving Support Excerpt — PDF page 16  > **Section:** LTA (Lane Tracing Assist)  > If the system determines that the steering wheel has not been operated for a certain amount of time or the steering wheel is not being firmly gripped, the driver will be alerted and this function will be temporarily canceled.  **Source:** Toyota Land Cruiser 2027 - Driving Support Excerpt — PDF page 14  > **Section:** LTA (Lane Tracing Assist)  > ■Situations in which the hands off steering wheel warning may not operate properly ●Depending on the condition of the vehicle, handle control condition and road surface, the warning function may not operate. ●Vehicles with LCA: In the following situations, the system may not be able to detect when the driver’s hands are off the steering wheel. • When a steering wheel cover is installed • When the driver is wearing gloves • When foreign matter is attached to the steering wheel • When the driver is gripping the wood trim, seam of the leather, spokes, or other part of the steering wheel that does not have sensors ●Vehicles with LCA: In the following situations, the hands off steering wheel warning may not operate and the LTA function may continue operating even though the driver’s hands are off the steering wheel: • When something other than a hand is contacting the steering wheel • When a wide object or arms are held across the steering wheel  **Source:** Toyota Land Cruiser 2027 - Driving Support Excerpt — PDF page 16

### H06 — correct_abstention

- Question: What is the Toyota Land Cruiser's maximum towing capacity in kilograms?
- Route: toyota_land_cruiser_2027_assistance
- Latency: 10.91 s; model calls: 1
- Failure cause: none
- Answer: I could not find a sufficiently relevant passage in the indexed manuals, so I cannot establish a supported answer. This does not prove the feature or value is absent.

## Interpretation

This small holdout is a smoke-level check, not proof of generalization. Compare its results with the saved unseen10 diagnostic only as separate tests; the original system was not rerun on this new holdout.
