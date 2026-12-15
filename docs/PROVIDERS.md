# Provider Integrations

Status: design v0.2. No provider has been called yet (no credentials, and the build sandbox has no network). Items marked **[Verify]** must be checked against vendor documentation when keys are available.

## 1. Approved initial providers

| Capability | Provider | Interface | Env prefix |
|---|---|---|---|
| LLM and evaluation | OpenAI | `LLMProvider` | `OPENAI_` |
| Text-to-speech (tutor voice) | OpenAI | `TextToSpeechProvider` | `OPENAI_` |
| Speech-to-text | Deepgram | `SpeechToTextProvider` | `DEEPGRAM_` |
| Pronunciation assessment | Azure AI Speech | `PronunciationAssessmentProvider` | `AZURE_SPEECH_` |

Credentials come only from server environment variables. The frontend receives no provider keys, and provider hostnames are not exposed to it. There are no browser-direct provider connections.

## 2. Configuration

Selection and models are configuration, not code. Model IDs and voice names are deliberately **not defaulted** in the repository, because vendor model names change and I will not guess them. A provider counts as `configured` only when its key and every required model setting are present. Otherwise its status is `not_configured`, features that need it report that state, and nothing is fabricated.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | OpenAI credential |
| `OPENAI_MODEL_FAST` / `OPENAI_MODEL_QUALITY` | Model IDs for short turns vs. evaluation |
| `OPENAI_TTS_MODEL`, `OPENAI_TTS_VOICE` | TTS model and default voice |
| `DEEPGRAM_API_KEY`, `DEEPGRAM_MODEL` | STT credential and model |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Pronunciation assessment credential and region |
| `LLM_PROVIDER`, `STT_PROVIDER`, `TTS_PROVIDER`, `PRONUNCIATION_PROVIDER` | Which implementation to use (`openai`, `deepgram`, `azure`, `none`) |
| `*_FALLBACK_PROVIDER` | Optional secondary implementation per capability |
| `AI_TIMEOUT_SECONDS_*`, `AI_MAX_RETRIES` | Per-capability timeout and retry budget |

Voices and accents are user-facing settings: `user_preferences.accent` (`en-GB` or `en-US`) and `tts_voice`.

## 3. Resilience

- **Timeouts:** every outbound call has a connect and total timeout. There are no unbounded waits.
- **Retries:** at most `AI_MAX_RETRIES` (default 2) with exponential backoff and jitter, only for idempotent calls and only on timeouts, connection errors, HTTP 429 and 5xx. 4xx errors other than 429 are never retried. `Retry-After` is honoured.
- **Circuit breaker:** after N consecutive failures a provider is marked `degraded` for a cool-down. Calls fail fast during the cool-down and the status shows in `/api/v1/system/providers` and the admin panel.
- **Error mapping:** vendor errors become `ProviderUnavailable`, `ProviderRateLimited`, `ProviderBadRequest`, `ProviderAuthError` or `ProviderTimeout`. Raw vendor responses are logged with secrets redacted and are never returned to clients.
- **Logging:** every call writes `ai_usage_logs` (also for failures) with request ID, provider, model, latency, status and error code.

### Fallback behaviour (graceful degradation, never fake output)

| Failure | Behaviour |
|---|---|
| LLM unavailable | Retry, then the configured fallback LLM if any, else a typed `503 provider_unavailable`. In an exam the phase deadline keeps running, the user is told, and the test can be resumed or the quota refunded. Evaluation jobs stay `processing` and retry with backoff, then `failed` with quota refunded. |
| STT unavailable | Retry, then fallback STT if any. The audio is kept and transcription stays `pending`, so the user can retry later. The tutor offers text input. |
| TTS unavailable | The reply is shown as text with a "voice unavailable" notice. A browser speech-synthesis voice may be offered only if clearly labelled as a device voice. |
| Pronunciation unavailable or locale unsupported | Pronunciation is `not_assessed` (see ARCHITECTURE.md section 7). The overall band is computed from the other criteria and labelled accordingly. |
| Provider not configured | Feature reports `not_configured`. A development-only fallback provider may exist and is labelled `"provider": "dev-fallback"` in API responses and in the UI. It is refused when `APP_ENV` is `staging` or `production`. |

## 4. Usage and cost tracking

Every call records the units the vendor bills on: input and output tokens (LLM), audio seconds (STT, pronunciation), characters (TTS).

Cost is computed at log time from a **pricing table stored in `system_settings`** (per provider, model, and unit, with an `effective_from` date). The repository ships with **no price numbers**, since I have not verified current vendor prices. If no price is configured, `cost_micro_usd` is stored as `NULL` and the admin dashboard shows "cost unknown" instead of zero. Per-user monthly cost ceilings only take effect once prices are configured, and the admin panel warns when they are not.

## 5. Interface contract (summary)

See ARCHITECTURE.md section 4 for signatures. Each implementation must pass a shared contract test suite (`backend/tests/contract/`) using recorded vendor responses and fault injection (timeout, 429, 5xx, malformed body). Live tests are opt-in (`RUN_LIVE_PROVIDER_TESTS=1`) and are skipped when keys are absent.

## 6. Provider-specific notes

### OpenAI (LLM)
- Structured output: request JSON conforming to the Pydantic-derived schema, validate on return, one repair retry (ARCHITECTURE.md section 6). **[Verify]** the structured-output mechanism available for the chosen model.
- Two tiers: `fast` (tutor turns, follow-up questions) and `quality` (evaluation reports, study plans).
- Data handling: confirm the vendor's current API data-retention and training terms before launch and reflect them in the privacy policy. **[Verify]**

### OpenAI (TTS)
- Used for tutor speech and generated prompts.
- Accent caveat: the vendor's voices are not labelled by British or American accent in a way I can rely on. OpenAI TTS is therefore **not** used for accent-labelled reference pronunciation until its accent is verified by listening. **[Verify]**

### Deepgram (STT)
- Needs: punctuation, word timestamps, word confidence, language and accent hints (`en-GB`, `en-US`) where the chosen model supports them. **[Verify]** model and language support.
- Batch (pre-recorded) transcription is used first. Streaming is added with the real-time module.
- Word timestamps feed the fluency signals (pauses, rate). If the response lacks timestamps, fluency signals that depend on them are marked unavailable instead of estimated.

### Azure AI Speech (pronunciation assessment)
- Per-locale capability declared in code from verified results, not assumed. Working assumption from public documentation: phoneme-level and prosody assessment for en-US, with en-GB support less complete. **[Verify]** with a live key and record the result in this file with the date.
- Accent policy is in section 7.
- Same Azure credentials can also drive Azure text-to-speech for accent-labelled reference audio. Proposed, **not yet approved**: add an `azure` TTS implementation used only for reference pronunciation (en-GB and en-US neural voices), keeping OpenAI for the tutor voice. Decision needed before Phase 6.

## 7. Accent and pronunciation policy

1. The learner chooses a preferred learning accent: British English (`en-GB`) or American English (`en-US`). It is stored in `user_preferences.accent`.
2. **Reference audio** is labelled with the accent actually used. It is shown as "Reference: British English" only if the voice was verified as British. Otherwise it is shown as "Reference voice (accent not verified)".
3. **Phoneme-level feedback** is produced only for locales where the provider returns phoneme data. If the user prefers `en-GB` and en-GB phoneme data is unavailable:
   - word-level feedback is shown with the `en-GB` label, and
   - phoneme-level feedback, if shown, comes from the `en-US` model and is labelled "Phoneme feedback uses the American English model". It is never presented as British phoneme feedback.
4. **No penalty for valid variants.** The assessed word list is compared against accepted pronunciations for both accents where the provider allows it. Known valid variants (for example rhotic vs. non-rhotic /r/, /t/ flapping, the TRAP-BATH split) are not reported as errors on that basis alone. When the locale model flags a feature that is a valid variant in the other accent, the UI says "may be a valid variant in British/American English" instead of marking it wrong. The variant list is data, reviewed by a qualified phonetics or ELT specialist.
5. IELTS Pronunciation scoring rewards intelligibility, not a particular native accent. Provider accuracy scores are mapped to bands by a versioned mapping that is part of the calibration work (CALIBRATION.md), and the report states the mapping is provisional.
6. `pronunciation_evaluations` stores `requested_accent`, `assessed_locale`, `capability_level` and `reference_accent` so labels can always be derived from stored facts.
7. The architecture keeps assessment locale-driven. When en-GB phoneme assessment becomes available, only the capability table changes.
