# Draft section: Lieder case study

> Draft for the paper. Numbers come from `docs/results/lieder-all-64/` (commit on branch
> `smtpp-diagnosis-lieder-systems`); primary results are `systems/bootstrap-clean.json`.
> `[cite: …]` marks references still to be filled in.

## N. Case Study: Image Source and Input Scope on OpenScore Lieder

We study how three off-the-shelf OMR pipelines behave when the same piano music is presented as a scan of the original edition or as a clean engraving, and when it is cut from full pages into single systems. We treat each pipeline (model, native output encoding and converter to MusicXML) as one unit; differences between pipelines are therefore not attributed to the output encoding alone.

### N.1 Setup

**Data.** We use the OpenScore Lieder evaluation resource released with LEGATO [cite: LEGATO] (Hugging Face `guangyangmusic/OpenScore-Lieder`, revision `23aeec1`). It contains 64 pages from 15 compositions and 9 printed editions. Vocal staves are masked, so only the piano accompaniment is transcribed. Each page comes in two image sources: a scan derived from the original IMSLP edition (*scan*) and a re-engraving of the same transcription (*typeset*). Both use the line breaks of the original edition. The scans are of printed editions, not camera captures.

**System cutting.** To evaluate system-level input on the same material, we cut each page into piano systems. The measures of each system come from the layout breaks in the reference MusicXML, which OpenScore transcriptions keep from the source edition. The image region comes from staff-line detection with a small deskew search. A page is cut only when the number of detected systems equals the number of layout breaks; otherwise it is excluded and logged. This yields 456 systems from 120 of the 128 page images; 8 scans were excluded. Because the system boundaries come from the reference, this is a shared evaluation crop, not a deployable page pipeline. All pipelines receive identical crops.

**Pipelines.**
- *LEGATO* [cite] (ABC output, `guangyangmusic/legato` rev. `0a3e974`): greedy decoding with repetition penalty 1.1, fp16, at most 2048 tokens, converted with the authors' ABC converter.
- *Zeus* [cite: OLiMPiC / Zeus] (Linearized MusicXML, OLiMPiC 1.0 checkpoint of 2024-02-12): official inference and the official LMX-to-MusicXML decoder. It runs on CPU, so we do not compare runtimes.
- *SMT++* [cite: SMT] (Kern output, `PRAIG/smt-fp-grandstaff` rev. `6f8d5c0`): official greedy decoding. The checkpoint was trained on full pages of 2100×2970 px, and at native crop resolution it mostly fails, so inputs are scaled to the checkpoint's maximum size. The fixed `**kern` header omitted in training is restored before strict parsing.

No model output is repaired. Inference, conversion, rendering and scoring failures are recorded separately and kept.

**Metrics.** We report OMR-NED computed with musicdiff 5.2 [cite: musicdiff, OMR-NED]. We also report a note-level F1 in which each note is matched on written pitch, duration and *onset within its measure* (`measure_f1`), with measures paired by their order. The more common F1 on absolute onsets collapses after a single early rhythm error. On the SMT++ checkpoint's own test domain, pages with almost all notes correct scored 0.03–0.07 under absolute onsets. `measure_f1` limits the damage of such an error to one measure; a missing or extra measure still shifts the rest of its part. Because failures are frequent, we report each metric over scored samples (*success-only*) together with the scored rate. For OMR-NED we also report a *failure-as-1* variant that counts every unscored sample as maximal error. This is our convention, not part of the OMR-NED definition.

**Training overlap.** We matched every test song by identity against the training data of each model: MuseScore id, IMSLP edition and movement title, falling back to all songs of an edition when titles disagree. OLiMPiC, Zeus's training corpus, is built from OpenScore Lieder. 3 of our 15 compositions are in its training split; the other 12 are in its test split. LEGATO's training set (PDMX-Synth) contains 537 of the 1295 OpenScore Lieder songs, among them 1 of our compositions. Identity matching cannot detect other users' uploads of the same song, so this is a lower bound. SMT++ is trained on solo piano music from KernScores. **All results below use the 11 compositions with no detected overlap** (374 systems); results on all 15 compositions lead to the same conclusions.

**Statistics.** Systems of one composition share engraving, key and style, so we resample compositions, not systems. All intervals are 95% percentile intervals from 10,000 composition-level bootstrap resamples, with each statistic computed as a ratio of per-composition sums. Model contrasts and image-source contrasts are paired on identical systems.

### N.2 Results

**Table N.1.** Systems from the 11 compositions without training overlap. Success-only statistics are computed over scored systems. 95% composition-bootstrap intervals in brackets.

| Pipeline | Image | Scored | OMR-NED ↓ (success-only) | OMR-NED ↓ (failure-as-1) | measure_f1 ↑ (success-only) |
|---|---|---|---|---|---|
| LEGATO | typeset | 1.00 (194/194) | 0.302 [0.240, 0.352] | 0.302 [0.240, 0.352] | 0.506 [0.376, 0.640] |
| LEGATO | scan | 0.98 (177/180) | 0.438 [0.343, 0.518] | 0.447 [0.345, 0.533] | 0.276 [0.168, 0.408] |
| Zeus | typeset | 0.72 (139/194) | 0.201 [0.132, 0.292] | 0.427 [0.307, 0.565] | 0.521 [0.277, 0.729] |
| Zeus | scan | 0.67 (121/180) | 0.208 [0.142, 0.264] | 0.468 [0.365, 0.576] | 0.440 [0.299, 0.620] |
| SMT++ (scaled) | typeset | 0.43 (83/194) | 0.336 [0.276, 0.403] | 0.716 [0.633, 0.798] | 0.633 [0.451, 0.748] |
| SMT++ (scaled) | scan | 0.38 (68/180) | 0.366 [0.283, 0.449] | 0.760 [0.690, 0.821] | 0.589 [0.454, 0.677] |

**Table N.2.** Paired contrasts on identical systems: difference in OMR-NED, A − B (negative favours A).

| Image | A − B | Both scored | All systems, failure-as-1 |
|---|---|---|---|
| typeset | LEGATO − Zeus | +0.086 [−0.019, 0.176] (n=139) | −0.125 [−0.244, 0.005] (n=194) |
| scan | LEGATO − Zeus | +0.200 [0.164, 0.234] (n=120) | −0.020 [−0.080, 0.036] (n=180) |
| typeset | LEGATO − SMT++ | −0.064 [−0.136, −0.004] (n=83) | −0.414 [−0.498, −0.333] (n=194) |

**Table N.3.** Image source, paired on identical systems scored in both conditions: typeset − scan.

| Pipeline | Pairs | Δ note F1 (absolute onsets) | Δ measure_f1 | Δ OMR-NED |
|---|---|---|---|---|
| LEGATO | 177 | +0.178 [0.131, 0.233] | +0.235 [0.173, 0.298] | −0.138 [−0.176, −0.093] |
| Zeus | 99 | +0.083 [−0.244, 0.384] | +0.076 [−0.274, 0.397] | −0.009 [−0.095, 0.083] |
| SMT++ (scaled) | 51 | −0.002 [−0.072, 0.102] | +0.030 [−0.040, 0.101] | −0.011 [−0.063, 0.048] |

### N.3 Analysis

**Output quality and reliability rank the pipelines differently.** On systems that both pipelines transcribe, Zeus has clearly lower OMR-NED than LEGATO on scans (difference 0.200 [0.164, 0.234]); the typeset advantage is smaller and its interval includes zero. However, the official LMX decoder rejects 28–33% of Zeus's outputs, 19 of 20 with `Onset must be non-negative` in a manual pilot inspection. LEGATO's outputs almost always parse. Once failures count as errors, Zeus's advantage disappears: the point estimates favour LEGATO, but both intervals include zero. Averages over successful outputs alone, as commonly reported, would therefore overstate Zeus's usefulness for this material. We recommend reporting quality and parse rate jointly.

**Scans mainly hurt LEGATO.** On identical systems, LEGATO's note F1 drops by 0.18 [0.13, 0.23] from typeset to scan, and its OMR-NED rises by 0.14. For Zeus and SMT++ we see no reliable difference. Zeus's interval is wide, reflecting large differences between compositions, so we cannot claim it is robust either. Typeset and scan differ in engraving as well as in degradation, so this contrast describes the two image sources, not the effect of scan noise alone.

**Input scope matters most for the weakest fit.** For LEGATO, cutting pages into systems brings no gain: full typeset pages reach OMR-NED 0.257 [0.193, 0.299] versus 0.302 on systems. The references differ in length, so this comparison is descriptive. For SMT++, scope and resolution decide whether the pipeline is usable at all. On full Lieder pages almost no output parses. On systems at native resolution 30 of 66 pilot systems ran into the length limit. Scaled systems parse in 38–43% of cases with no length-limit hits. The remaining failures are malformed Kern spine structure: the number of columns on a line does not match the spines left after a split or merge. This happens even on the checkpoint's in-domain test pages (4 of 10).

**Absolute-onset F1 understates local errors.** `measure_f1` exceeds the absolute-onset F1 for every pipeline; the gap is largest for SMT++ (0.633 vs. 0.273 on typeset). This indicates that its errors are mostly local rhythm mistakes that shift every later onset, not wholesale misrecognition. Rankings based on absolute-onset F1 alone penalise such pipelines disproportionately.

### N.4 Limitations

The study covers piano accompaniment from 11–15 compositions and 9 editions, so intervals are wide and the results do not generalise to other textures. System crops depend on reference layout breaks. Each pipeline confounds model, encoding and converter, so we make no claim about encodings. LEGATO overlap is a lower bound. Two LEGATO systems failed inside the scoring library, not at parsing, and are counted as failures. `measure_f1` has not yet been validated against human judgements. The blind review interface is in place but no ratings have been collected.

---

*Note for authors:* consider moving the `measure_f1` motivation (in-domain SMT++ pages scoring 0.03–0.07 despite near-correct transcriptions) into the metrics section of the paper and citing `docs/SMTPP_DIAGNOSIS.md` numbers there.
