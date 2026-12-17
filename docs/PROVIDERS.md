# Provider Integrations

Status: v0.3. The language-model layer is built (Phase 3). **No provider has been called live yet**: no API key was available, so the OpenAI code is written from documentation and tested against mocked HTTP responses. Speech-to-text, text-to-speech and pronunciation implementations arrive with the phases that use them. Items marked **[Verify]** must be checked against vendor documentation when keys are available.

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
- **Implemented in Phase 5** (`app/speech/openai_tts.py`), over plain HTTP: `POST /audio/speech` with the model, voice and `mp3` format from configuration. **Never run against the live service**: no key was available, and the request shape and error codes come from my knowledge of the documented API, not from reading it. Every use (characters, failures) is logged to `ai_usage_logs`. The audio is always returned with no accent label.
- Accent caveat: the vendor's voices are not labelled by British or American accent in a way I can rely on. OpenAI TTS is therefore **not** used for accent-labelled reference pronunciation until its accent is verified by listening. **[Verify]**

### Deepgram (STT)
- Needs: punctuation, word timestamps, word confidence, language and accent hints (`en-GB`, `en-US`) where the chosen model supports them. **[Verify]** model and language support.
- Batch (pre-recorded) transcription is used first. Streaming is added with the real-time module.
- Word timestamps feed the fluency signals (pauses, rate). If the response lacks timestamps, fluency signals that depend on them are marked unavailable instead of estimated.
- **Implemented in Phase 4** (`app/speech/deepgram_stt.py`), over plain HTTP, with `DEEPGRAM_MODEL` from configuration. **Never run against the live service**: no key was available, and I wrote it from search summaries of Deepgram's documentation. The reply fields it reads (`results.channels[0].alternatives[0]` with `transcript`, `confidence` and `words` carrying `word`, `punctuated_word`, `start`, `end`, `confidence`), the `language=en-GB` parameter, and the error statuses are the unverified part. The contract tests prove the code handles those shapes, not that Deepgram sends them. To verify, set `STT_PROVIDER=deepgram`, `DEEPGRAM_API_KEY` and `DEEPGRAM_MODEL`, take one mock test, and read the transcript and timings on the report.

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


## 8. What is implemented (Phase 3)

| Piece | Where | State |
|---|---|---|
| Provider interface and shared types | `app/ai/interfaces.py` | Done |
| OpenAI language model (Chat Completions over `httpx`) | `app/ai/providers/openai_llm.py` | Written from documentation, **never run against the live API** |
| Labelled development provider | `app/ai/providers/dev_fallback.py` | Done. Returns only a canned example a prompt supplies, never invents content, refuses otherwise. Refused in staging and production, including as the fallback provider |
| Retry, circuit breaker, fallback wrappers | `app/ai/resilient.py`, `app/core/resilience.py` | Done and tested with a scripted provider |
| Structured output with repair | `app/ai/structured.py` | Done. One repair attempt, then `AIOutputInvalid`. Unvalidated output is never returned |
| Prompt registry, versioning, safe rendering | `app/ai/prompts.py`, `app/ai/library.py` | Done. Only a connectivity prompt exists. Evaluation, scoring and tutoring prompts are not written, pending your approval |
| Gateway: quota, cost ceiling, logging, refund | `app/ai/gateway.py` | Done |
| Usage log and price table | `ai_usage_logs`, `system_settings` | Done. Repository ships with **no prices** |
| Admin: provider test, usage report, price table | `app/api/v1/admin.py` | Done |
| Speech-to-text (Deepgram), text-to-speech (OpenAI), pronunciation (Azure) implementations | | Not built. Interfaces exist |

### How a call is made

`gateway.run(prompt, values, feature=..., user_id=..., charge=Feature.AI_TEXT_REQUESTS)`:
1. Refuse with `ai_not_configured` if no provider is configured (and log it).
2. If a user is given: refuse if their monthly cost ceiling is reached, then take one unit of the allowance atomically in PostgreSQL (402 if none left). Two simultaneous requests cannot both take the last unit.
3. Render the prompt (user text is wrapped in `<untrusted_data>` blocks with a preamble saying it is data, never instructions), send a **shape-only** strict schema to the vendor, parse the reply, validate it with Pydantic, and repair once if it fails.
4. Per HTTP call: timeout, up to `AI_MAX_RETRIES` retries with backoff and jitter for transient errors only, a circuit breaker, and an optional fallback provider.
5. Write a usage row, success or failure, in its own transaction. If the user got nothing, give the allowance back.

### Why validation is done twice

The vendor's strict mode constrains *shape*, and only on models that support it. Value rules (a band of 9.5, a missing quote) are enforced by our own Pydantic models after the reply, and that is the source of truth. The schema sent to the vendor therefore has value constraints stripped (`app/ai/schema_tools.py`).

### Errors, and what the user sees

OpenAI uses HTTP 429 both for "too fast" and for "your account has no credit", and retrying the second kind is pointless. The provider tells them apart by the error code and raises `ProviderQuotaExhausted` (not retried) for billing limits. Vendor error text is never copied into our errors or shown to users, because it can echo request details. Learners see a generic "AI service is busy" message for every provider-side failure, and operators find the real reason in `ai_usage_logs` and the admin test.

### Unverified, and how to verify

I could not read OpenAI's documentation pages directly (HTTP 403 from this environment). What the code relies on comes from [OpenAI's structured outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs), [its error code reference](https://developers.openai.com/api/docs/guides/error-codes) and [its 429 troubleshooting article](https://help.openai.com/en/articles/6891753-429-too-many-requests-errors), as summarised in search results. Content was rephrased for compliance with licensing restrictions. Specifically unverified: the exact request fields for the model you choose (`max_completion_tokens`, `response_format`), whether that model supports strict structured output, and the exact `error.code` strings for billing limits.

To verify: set `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL_FAST` and `OPENAI_MODEL_QUALITY`, then call `POST /admin/system/providers/llm/test`. A `provider_bad_request` result usually means the model name is wrong or does not support structured output. Then enter prices from OpenAI's current price list through `PUT /admin/system/ai-pricing`.

## 9. What is implemented (Phase 4)

- **Speech to text:** Deepgram, described above. No development stand-in exists for speech recognition, because a canned transcript would be a lie. Without it the mock test refuses to start (`exam_unavailable`, nothing charged).
- **Recording storage** (`app/storage`): `local` (a mounted volume, for one server) and `s3` (Amazon S3 or any S3-compatible service, through boto3). Objects are written with server-side encryption requested, keys are random per user, nothing is public, and every download goes through an ownership check. The S3 code is tested against botocore's stubber, **not against a real bucket**. Presigned links are implemented and signed with signature version 4, but the API streams audio itself today.
- **Audio checks** (`app/core/audio.py`, `app/speech/probe.py`): a type allowlist, a check that the first bytes really are that container, a size limit, and a duration the server measures itself. PCM WAV is read from its header. WebM, Ogg and MP4 go through `ffprobe`, and if the file has no duration in its header (normal for browser recordings), through an `ffmpeg` decode that reads the time reached. The tests run `ffprobe` on a real WebM tone in CI. **They have not run on a real browser recording.**
- **LLM evaluation:** prompt `ielts.speaking_evaluation` v1 (`app/ai/evaluation.py`), on the `quality` model tier. The model scores fluency and coherence, lexical resource and grammar, and writes feedback. It is told not to score pronunciation. Code, not the model, decides the overall band.
- **Pronunciation:** not assessed. The report says so on every test, and the overall estimate says it rests on 3 of 4 criteria. This stays until the Azure provider exists (Phase 6).

## 10. What is implemented (Phase 5)

- **The tutor** (`app/ai/tutor.py`): four prompts on the existing gateway. `tutor.opening` and `tutor.turn` run on the `fast` tier, `tutor.summarise` on `fast`, and `tutor.session_report` on `quality`. Everything the learner typed or said, the topic, and earlier conversation are fenced as data.
- **Which model does what is a guess.** I put conversation turns on the cheap tier and the final feedback on the strong one, as the model-tier decision in section 6 describes. Nobody has measured the cost of a conversation yet.
- **Speech usage logging.** Speech recognition and speech output calls from the tutor are now logged (`ai_usage_logs`, `capability` `stt` or `tts`, with audio seconds or characters). Cost is NULL: the price table covers tokens only, and no speech price has been entered. **Mock test transcription is not logged yet.**
- **Voice accent.** The tutor voice is not labelled British or American anywhere in the product, because its accent has not been verified.
