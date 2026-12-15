# Calibration dataset format and human rating workflow

Companion to [../CALIBRATION.md](../CALIBRATION.md). This defines the files and fields so that rating can start the day a qualified IELTS instructor is identified. No samples, raters or results exist yet. Tables for this data arrive in Phase 4 (`calibration_samples`, `human_ratings`, `calibration_runs`, `calibration_run_scores`), and until then the format works as plain files.

## Folder layout

```
calibration/
  manifest.csv              one row per sample (see below)
  audio/<sample_id>.wav     16 kHz or higher, mono, no identifying content
  transcripts/<sample_id>.txt   optional reference transcript (human-corrected)
  ratings/<rater_label>.csv one file per rater
  consent/<sample_id>.pdf   kept outside the repository, referenced by consent_reference
```

Audio, ratings and consent forms are **never committed to Git**. `calibration/` is git-ignored.

## manifest.csv

| Column | Type | Rules |
|---|---|---|
| sample_id | string | Random ID like `cal_7f3a91`, no personal information |
| part | enum | `1`, `2`, `3` or `full` |
| duration_seconds | number | Measured from the audio file |
| level_hint | string | Collector's rough band range, for example `5.5-6.5`. Hidden from the rater |
| l1_group | enum | `bengali`, `hindi_urdu`, `nepali`, `southeast_asian`, `arabic`, `other`, `unknown` |
| accent_group | string | Free label such as `south_asian`, `southeast_asian`, `other` |
| consent_reference | string | ID of the signed consent form held outside the repo |
| split | enum | `tune` or `validate`, assigned once, stratified by level and L1, then frozen |
| source | enum | `volunteer`, `opt_in_import` |
| status | enum | `active`, `withdrawn` (withdrawn samples are deleted from disk, and the row stays with the audio gone) |

## ratings/<rater_label>.csv

One row per sample. The rater listens to the audio and does not see AI scores, `level_hint` or another rater's scores.

| Column | Type | Rules |
|---|---|---|
| sample_id | string | Must exist in manifest |
| fluency_coherence | number | 0 to 9 in 0.5 steps |
| lexical_resource | number | 0 to 9 in 0.5 steps |
| grammar_range_accuracy | number | 0 to 9 in 0.5 steps |
| pronunciation | number | 0 to 9 in 0.5 steps |
| overall | number | Rater's own overall, 0 to 9 in 0.5 steps |
| confidence | enum | `high`, `medium`, `low` |
| notes | string | Short reasons per criterion, optional |
| rated_at | ISO date | |
| blind | boolean | `true` if the rater had no access to AI output |

`rater_label` is a pseudonym (`rater_a`, `rater_b`). Real names are kept outside the repository.

## AI run output (written by the evaluator, stored separately from human scores)

`runs/<run_id>/scores.csv` with `sample_id, criterion, band, assessment_status` (`assessed` or `not_assessed`), and `runs/<run_id>/run.json` with `rubric_version, prompt_version, model, scoring_method, code_revision, split, run_at`. Human and AI files are never merged into one table, and neither is edited after it is written.

## Validation checks (run before analysis)

Every `sample_id` in ratings exists in the manifest and is `active`. Bands are in 0.5 steps within 0 to 9. No sample has two `blind=false` ratings. `tune` and `validate` splits do not overlap and did not change after the first run. At least 20 percent of samples have two raters, if a second rater exists. A small script (`tools/validate_calibration.py`, to be written with the Phase 4 tooling) enforces these.

## Rater workflow

1. Receive a folder with `audio/` and an empty `ratings/<label>.csv` template, plus the public IELTS band descriptors for Speaking.
2. Rate each sample in a random order, per criterion, from the audio. Write short notes.
3. Return the CSV. The analyst validates it and records `rated_at`.
4. A second rater, if available, rates a subset independently.
5. Analysis follows the procedure in CALIBRATION.md section 5.
