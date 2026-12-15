# Score Calibration Methodology

Status: design v0.2. No calibration data exists yet. Until the acceptance criteria in section 7 are met, every score in the product carries this label:

> **AI-generated practice estimate — not an official IELTS score.**

The label text is a single constant used by the API (`score_label` field in every evaluation response) and by the UI. We make no claim of official IELTS scoring accuracy.

## 1. Purpose

Measure how closely the AI's four-criterion band estimates agree with a qualified human rater, find systematic bias, adjust the evaluation logic, and confirm the improvement on data not used for tuning.

## 2. Raters

- At least one qualified IELTS Speaking instructor, as stated by the product owner.
- **Recommendation:** have a second rater score a subset (at least 20 percent) so that inter-rater agreement is known. Human raters differ by roughly half a band, and the AI cannot be expected to agree with one person better than humans agree with each other. If only one rater is available, the report states that rater reliability is unmeasured.
- Raters score from the **recording** (not the transcript) for all four criteria, and write short notes per criterion. They do not see the AI scores before scoring (blind).
- Bands are given per criterion in 0.5 steps, and the overall band is computed by the same rounding rule as the product.

## 3. Sample collection

| Requirement | Detail |
|---|---|
| Size | The product owner proposes 20-30 samples. **This is small.** With about 25 samples, band-agreement estimates have wide uncertainty (a 70 percent agreement result could plausibly be anywhere from about 50 to 85 percent). Treat the first round as a sanity check and detector of gross bias, not proof of accuracy. Target 60 or more samples before dropping the "rough estimate" wording. |
| Content | Full or partial IELTS Speaking responses across Parts 1, 2 and 3, with a spread of levels (about bands 4 to 8), native languages (including Bengali, Hindi/Urdu, Nepali, Southeast Asian languages), accents, ages and speaking styles. Avoid collecting only fluent speakers. |
| Consent | Written, informed consent that names the purpose (evaluating the scoring system), who hears the audio, how long it is kept and how to withdraw. Recorded in `calibration_samples.consent_reference`. The consent form needs lawyer review. |
| Anonymisation | No names, no contact details, and no identifying content in the audio. Raters review and trim identifying passages. The sample record has **no foreign key** to `users`. If a sample comes from a platform user who opted in, the link is dropped on import. |
| Minors | Not collected (age restriction; see PRD legal section). |

## 4. Data separation

Calibration data is stored in dedicated tables and a dedicated storage prefix, separate from learner data:

- `calibration_samples`: anonymised recording reference, transcript, declared level range, L1 group, accent group, consent reference, `split` (`tune`, `validate`), source, status.
- `human_ratings`: one row per sample, rater, and criterion band. **Human scores are never stored in `skill_scores` or `speaking_evaluations`** and are never overwritten by AI output.
- `calibration_runs`: one execution of the evaluator over a split, recording the `rubric_version`, `prompt_version`, `model`, `scoring_method`, code revision, and date.
- `calibration_run_scores`: the AI's bands per sample and criterion for that run.

Access is limited to a `calibration:manage` permission. Audio is retained only as long as the consent says, and is deleted on withdrawal.

## 5. Procedure

1. **Split once, before looking at any results.** Randomly assign samples, stratified by level and L1 group, into `tune` (about 70 percent) and `validate` (about 30 percent). The split is stored and frozen.
2. **Human scoring** of all samples, blind to AI output. Optionally double-score a subset.
3. **Baseline run** of the current evaluator on the `tune` split. Record the run.
4. **Analyse** (section 6) per criterion and overall, then break down by level band, L1 group, accent group and Part.
5. **Adjust** prompts, rubric text, the feature-to-band mapping, and (for pronunciation) the provider-score-to-band mapping, using only the `tune` split. Each change creates a new `rubric_version` or `prompt_version`.
6. **Re-run on `tune`** to confirm the change helps there.
7. **Validate once on the `validate` split** with the final version. Report the numbers whether good or bad. Do not tune on the validation split. If the result is poor, collect new validation samples before the next round, because the old ones are now contaminated by looking.
8. Publish the results in this repository (`docs/calibration/YYYY-MM-run.md`) with the sample count, raters, method, and limitations.
9. Repeat when the evaluator, model, or prompts change materially.

Pronunciation: the AI value is derived from the acoustic provider. The comparison is between the human pronunciation band (from audio) and the band produced by the provider-score mapping. Transcript-only evaluation is never used for this criterion.

## 6. Metrics

For each criterion and for overall band, with n and a confidence interval where computable:

| Metric | Meaning |
|---|---|
| Mean signed error (bias) | Mean of AI minus human. Positive = overestimates. The main safety metric, because overestimation misleads learners. |
| Mean absolute error | Typical size of error in bands |
| Agreement within 0.5 band | Share of samples where the absolute difference is at most 0.5 |
| Agreement within 1.0 band | Same for 1.0 |
| Exact agreement | Same band |
| Rank correlation (Spearman) | Whether the AI orders learners the same way |
| Weighted kappa | Chance-corrected agreement on ordinal bands |
| Bias by stratum | Same metrics split by level, L1 group, accent group, Part |
| Human-human agreement | Same metrics between the two raters, where available |

Report the confusion table (human band by AI band) for the overall score.

## 7. Acceptance criteria (proposed, owner to confirm)

The "rough estimate" wording can be reduced only if the `validate` split shows all of:
- absolute mean signed error at most 0.25 band overall and at most 0.5 band for each criterion,
- at least 70 percent of overall bands within 0.5 of the human score and at least 95 percent within 1.0,
- no stratum (level, L1 group or accent group, with at least 5 samples) with bias beyond 0.5 band,
- a minimum of 60 validation samples overall (so this cannot be met by the initial 20-30 alone).

Even if met, UI copy stays "AI-generated practice estimate" and never "official" or "accurate to IELTS".

## 8. Responding to bias

- If the AI **overestimates**, apply stricter rubric prompting and re-validate. Do not subtract a flat offset unless the data shows a constant bias, and any offset is a versioned mapping, recorded in the evaluation row.
- If error is concentrated in one stratum (for example a specific accent), investigate transcript quality (STT errors) before changing the scoring.
- If agreement cannot be reached for a criterion, show that criterion as lower-confidence or "indicative only" instead of hiding the uncertainty.

## 9. Reporting to users

- Every evaluation carries `score_label`, `rubric_version`, `scoring_method` and a calibration status (`uncalibrated` | `calibrated_on <date>, n=<samples>`).
- Analytics compare only evaluations that share `rubric_version` and `scoring_method`.
- The pricing, landing and report pages must not state accuracy figures until section 7 is satisfied and published.
