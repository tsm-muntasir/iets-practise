# Development Progress

Last updated: 2026-12-15

## Status

| Phase | Status |
|---|---|
| 1 Foundation | **Done and merged** (PR #1) |
| 2 Public site, onboarding, dashboard, Settings, draft legal documents | **Done, CI green, awaiting your review** (PR #2) |
| 3 AI foundation | Not started |

## Phase 2: what was built

**Public site.** Landing, Features, IELTS preparation, Pricing, About, Contact, and the four legal documents. Every page carries the "AI-generated practice estimate, not an official IELTS score" disclaimer and an independence notice. Features that do not exist yet are labelled "Coming soon", and a test fails the build if any marketing text promises guaranteed results, unlimited AI use, accuracy figures, or calls the scores official. The Pricing page reads limits from the database through `GET /plans`, so it cannot disagree with what the service enforces. It shows "Price to be announced" and a "paid plans are not open yet" notice, because no prices exist and payments are not built.

**Onboarding.** A four-step wizard (about you, IELTS, goals, study time) that collects the nine required data points, validates each step, saves once, and doubles as the "edit your learning plan" screen. New learners are sent there first. Settings stays reachable.

**App shell and dashboard.** Sidebar with the eleven navigation items from the spec (a slide-over menu on small screens), skip link, keyboard-friendly. The dashboard shows only real facts: level, target band, daily goal, exam countdown, goals, and next steps taken from those goals. Sections that depend on practice (estimated band, reports, weaknesses, weekly activity) are honest empty states, with no sample data. Modules not built yet open a page that says so and lists what is coming. Subscription shows your real plan and limits.

**Settings.** Profile and preferences (accent, recording retention, reminders), change password (ends other sessions, emails a notice), confirmation email resend, a list of logged-in devices with log out, a personal data download, and account deletion with a 14-day grace period and an emailed cancel link. Deletion is carried out by an hourly scheduled job that also removes long-expired sessions and tokens.

**Legal.** Terms of Service, Privacy Policy, Cookie Policy and Data Retention Policy are drafted to match what the product actually does, shown with a "Draft, not in force" notice, and keep every fact only the business or a lawyer can supply as a visible `[PLACEHOLDER]`. `docs/legal/README.md` lists them.

**Backend additions.** `GET /plans`, `POST /contact`, `GET /users/me/plan`, `POST /auth/change-password`, `POST /users/me/delete-request`, `POST /auth/cancel-deletion`, `POST /users/me/export`, `has_password` on `/users/me`, a `beat` scheduler service, migration `0003`.

## Test results

| Suite | Result |
|---|---|
| Backend | 175 passed, coverage 75 percent, mypy and ruff clean, migrations round-trip |
| Frontend | 195 passed (26 files), strict type-check, lint and build clean |
| Accessibility (axe-core, automated) | No violations across 11 screens, every onboarding step, an error state and the dialog |
| Containers, Nginx, secret scan, dependency audits | Clean |

Details and gaps: [TESTING.md](TESTING.md).

## Not done, and why

- **No manual browser walk-through, no colour-contrast audit, no screen-reader test.** The build environment has no browser, and automated checks cannot cover these. They are needed before launch. The Phase 2 exit criteria asked for keyboard and screen-reader checks. Keyboard behaviour (focus order, dialog focus trap, Escape, tab arrow keys) is covered by tests, but a real assistive-technology pass is not done.
- **No responsive check at real widths.** The layout uses Bootstrap's grid and a slide-over menu, and its behaviour is tested, but I have not seen it render at phone, tablet and desktop widths.
- **Account deletion and export do not yet touch recordings.** None exist. The checklist for Phase 4 is in [DATA_CONTROLS.md](DATA_CONTROLS.md).
- **Google sign-in, real email and a real deployment** are still unverified outside tests.
- **Legal text is a draft.** It cannot be published until a lawyer completes and reviews it.

## Decisions that came up in this phase

| Decision | What I did | Needs your input |
|---|---|---|
| Export format | JSON returned directly, because there is little data. Becomes a background ZIP job with recordings | No |
| Deletion grace period | 14 days, configurable (`DELETION_GRACE_DAYS`), flagged for legal review | Confirm after legal advice |
| Contact form | Needs `SUPPORT_EMAIL`. Without it the form reports it is unavailable | Which inbox? |
| Password for Google-only accounts | They have none. Deletion skips the password prompt, and Settings explains how to add one | No |
| Colour contrast | Brand colours from the design tokens, not audited | Run an audit in a browser |

## Open decisions (none blocks Phase 3)

| Item | Needed by | Current handling |
|---|---|---|
| Yearly and BDT prices | Phase 8 | In the `plan_prices` table. None hardcoded. Pricing page says "to be announced" |
| Bangladesh gateway | Phase 8 | `PaymentProvider` interface only |
| Azure TTS for accent-specific reference audio | Phase 6 | TTS interface is extensible |
| Email provider and sender domain | First deploy | `EmailSender` interface, console and SMTP backends |
| Support inbox address | First deploy | `SUPPORT_EMAIL` setting |
| Company legal name, governing law, contact details | Before launch | `[PLACEHOLDER]`s in the legal drafts |
| VM provider and domain | First deploy | Portable Docker Compose |
| Qualified IELTS instructor for calibration | Phase 4 | Workflow and dataset format ready |
| Dispute and refund policy, taxes, invoicing | Phase 8 | Not decided |
| Legal review of all policies | Before launch | Required |

## Risks

1. Provisional policies awaiting legal review: age 16, 14-day deletion, retention periods.
2. GitHub Actions are pinned by major version, not commit hash.
3. A commit pushed by the lock-file workflow does not trigger CI by itself. Push your own commit afterwards.
4. Coverage is 75 percent. The Google OAuth error paths and the command-line admin tool are the main untested areas.
