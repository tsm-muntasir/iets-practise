# Account Data Controls: design for deletion, export and retention

Status: design only. Account deletion and personal data export are **Phase 2** features (Settings page). Phase 1 only has to make them possible without restructuring, and this document records how.

## What Phase 1 already provides

- Every user-owned table references `users(id)` with `ON DELETE CASCADE` (identity, sessions, tokens, profile, preferences, goals, usage counters). A test (`test_deleting_a_user_cascades_owned_rows_but_keeps_audit_and_payments`) proves a user delete removes them and anonymises the rows that must survive.
- `users.status` already has `pending_deletion` and `deletion_scheduled_at`. `login` and `refresh` already refuse accounts that are not `active`.
- `user_preferences.recording_retention_days` (0 to 365, default 90) already stores the learner's retention choice.
- Ownership is enforced in repositories, so an export or delete job can select by `user_id` alone.
- Financial rows (`payments`, `subscriptions`) and `audit_logs` use `ON DELETE SET NULL`, so records needed for accounting and security survive the user's deletion without personal identifiers.
- Only what is needed is collected: email, name, password hash, consent timestamps and, at onboarding, learning goals. **No date of birth is collected.** Age is a single confirmation (16 or older) stored as `age_confirmed_at`. If someone reports being under 16, support deletes the account through the same deletion path.

## Phase 2: account deletion

1. `POST /users/me/delete-request` (password or recent login required). Sets `status = pending_deletion`, `deletion_scheduled_at = now + 14 days`, revokes all sessions, emails a confirmation with a cancel link.
2. `POST /users/me/delete-cancel` (or the emailed link) within the grace period restores `active`.
3. A scheduled job after the grace period: collect storage keys of all the user's recordings, delete the objects, delete the `users` row (cascades), keep anonymised payments and audit rows, write an audit entry with no personal data.
4. The 14-day grace is a provisional policy for legal review. Immediate deletion on request is a supported alternative.
5. The storage deletion must be **retried until it succeeds** and monitored. A database delete without the object delete would leave orphaned recordings.

## Phase 2: personal data export

- `POST /users/me/export` creates a background job. The result is a ZIP in private storage, downloadable through a signed URL that expires within an hour, deleted after 7 days. The user is emailed when it is ready.
- Contents: `account.json` (email, name, consent timestamps and versions), `profile.json`, `preferences.json`, `goals.json`, `sessions.json` (login metadata, no token material), and from later phases `transcripts/`, `evaluations/`, `vocabulary.csv`, `progress.json`, `recordings/` (audio files), `payments.json`.
- Machine-readable (JSON and CSV), documented field names, no internal-only columns, nothing about other users.
- Rate limited (for example one export per 24 hours), audit-logged.

## Retention rules (provisional, for legal review)

| Data | Retention | Deleted when |
|---|---|---|
| Recordings (audio) | User setting, default 90 days, 0 to 365 | Retention expires, the user deletes it, or the account is deleted. A scheduled purge job handles expiry |
| Transcripts and evaluations | Kept while the account exists, because progress charts depend on them | The user deletes the session, or the account is deleted |
| Deleting only the audio | The recording row stays as a tombstone (`deleted_at`, `storage_key` cleared) so reports keep their history | |
| Login sessions | Until expiry or revocation. Expired rows purged after 30 days | |
| Email and reset tokens | Purged 7 days after expiry or use | |
| Audit logs | 24 months (provisional), personal identifiers removed when the user is deleted | |
| Payment records | The legally required period for accounting (to be confirmed with an accountant), anonymised after the user is deleted | |
| AI provider copies | Controlled by each provider's data-retention terms. These must be reviewed and stated in the privacy policy before launch | |
| Calibration samples | Separate from learner data, with their own consent, and deleted on withdrawal | |

## Backups

Deleted data remains in database backups until those backups expire (30 days by default). The privacy policy must say so. Do not restore a backup without re-applying deletions made since it was taken: record deletions (user ID and time) in a small log that survives restores, and re-run them after any restore.

## Open questions for legal review

Deletion grace period, audit log retention, how long payment records must be kept in each customer's country, whether voice recordings need extra consent wording in some jurisdictions, and what to do about provider-held copies.
