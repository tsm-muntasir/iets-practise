# Development Progress

Last updated: 2026-12-17

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | Done and merged |
| 4 IELTS examination | Done and merged. Never run against a real provider, browser microphone or examiner |
| 5 AI speaking tutor | Done and merged. Never run against a real provider |
| 6 Learning modules | Merged, but **only part of Phase 6**: the pronunciation lab and the study plan are not built |
| 7 Analytics | **Built, CI green, awaiting your review** (PR #8) |

## Phase 7: what was built

**Progress analytics, worked out fresh from the source tables on every request.** There is no stored snapshot that could disagree with the truth, and nothing to rebuild.

- **Estimated and measured are kept apart.** A band is an AI-generated estimate and carries the "AI-generated practice estimate — not an official IELTS score." label wherever it appears. Minutes spoken, sessions, days practised, words per minute and counts are measured. Every response has a `measured` section and an `estimated` section, and every chart says which it is.
- **No trend across a change of method.** Every score carries the rubric version and scoring method that made it. Scores are grouped into runs of the same method, each run is drawn as its own line, and the page says when the method changed and that scores on the two sides should not be compared. "Progress to target" uses only the newest run, so a method change cannot look like improvement. Comparing two mock tests made by different methods is refused with the reason, and no difference in bands is shown. Their measured changes (speaking speed, fillers, words) still are, because those are counts.
- **Overview:** streak, totals, the latest estimated band and its criteria, progress towards the target band, and up to four recommendations. **Each recommendation names the fact behind it** (for example "your lowest estimated band was 5.0, against 6.5 for your best"), and says when it rests on an estimate.
- **Six charts**, each with a plain-text summary and a table of the numbers: estimated overall band over time, estimated band by criterion against the target, minutes spoken each week, days practised each week, speaking speed in mock tests, and words in the notebook. They are drawn with plain SVG, with no charting library, and differ by dash and marker as well as colour. With no data a chart says "Nothing to show yet" and with one point it draws one point.
- **Weekly and monthly reports** compare a period with the one before, in the learner's own calendar days and time zone. **Practice History** lists every finished mock test and conversation, with filters, paging and a compare option.
- **Plan limits.** `history_days` (7 on Free) now limits everything analytics shows, and the pages say so. Older data is kept, not deleted. **`analytics_level` is not enforced, because nothing defines what basic, standard and advanced should contain.**

## Test results

| Suite | Result |
|---|---|
| Backend (unit, contract and integration, real PostgreSQL 16) | 616 passed, 1 skipped, 92 percent line coverage |
| Migrations `0001` to `0008` | Unchanged this phase, still clean |
| Backend lint, format and `mypy app` (128 files) | Clean |
| Frontend (Vitest, 39 files) | 353 passed |
| Frontend `tsc` strict, ESLint, production build, axe-core on both new pages and the charts | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

mypy found one variable reused with two types in the first push, which is fixed. Details: [TESTING.md](TESTING.md).

## What is not verified

- **No real data.** The tests use fixed fixtures and flows against scripted providers. Nobody has looked at these charts with a real learner's six weeks of practice.
- **The bands themselves.** Analytics faithfully draws estimates that have never been compared with an examiner's scores.
- **Colour contrast, screen readers and keyboard use of the charts.** Automated checks pass. Nobody has used them with assistive technology.
- **Speaking minutes** come from the time recorded per session. For a mock test that is the length of the recorded answers, and for a conversation, of the spoken turns. Typed turns count as zero minutes.
- Everything still unverified from Phases 3 to 6.

## Not built

- The home-page dashboard sections the PRD lists (recent reports, weakness analysis, weekly activity chart), points, achievements, notifications, and the `analytics_level` tiers.
- Anything on pronunciation, since the lab does not exist.

## Decisions for you

| Decision | Why it matters |
|---|---|
| What basic, standard and advanced analytics should include | The plan table promises three levels. Right now every plan gets everything, limited only by days of history |
| Is a 7-day history on the Free plan what you want? | With one mock test a month, a Free learner will almost never see a band chart |
| Approve the pronunciation lab (needs Azure Speech key and region, and your decision on en-GB phoneme feedback and reference voices) | Still the largest missing piece |
| Groq: language model, speech recognition, or not at all? | Not approved, so nothing uses it. Revoke the key you pasted in chat either way |

## Open decisions carried over

Where recordings live (disk or S3), an IELTS instructor for the question bank and calibration, whether the Free plan includes the tutor, tutor voice and accent, yearly and BDT prices, Bangladesh gateway, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, refund and tax policy.

## Risks

1. A chart of estimated bands looks more certain than it is. The labels, the method-change cuts and the "based on an estimate" marks reduce this and do not remove it.
2. Everything is computed per request. That is fine for a learner's own few hundred rows, and unmeasured under real load.
3. Several features depend on providers nobody has called: speech recognition, the AI model, speech output.
4. GitHub Actions are pinned by major version, not commit hash.
5. A commit pushed by the lock-file workflow does not trigger CI by itself.
