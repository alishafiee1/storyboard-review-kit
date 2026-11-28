# 018 — Voice/Model Validation and Cost Estimate: Technical Specification

> Source of truth for the coder. Written in English for technical clarity.
> Every rule has a bold ID (**R1**, **R2** ...). Scenarios in `acceptance.feature` are tagged with `@R1`, `@R2`, etc.

## 1. Summary

This cycle implements pre-flight validation and cost awareness across the speech generation pipeline in `storyboard-review-kit`. It introduces zero-network validation before any TTS synthesis call, exposes project-wide `voice_problems` in `/api/project`, presents clear visual warnings in the speakers drawer and line voice modal, transforms the speaker voice input into a dynamic catalog dropdown with an extensible "Other..." fallback, provides a unified pre-flight estimate endpoint (`/api/tts/estimate`) with modal confirmation prior to batch or single-line generation, and improves Persian tone resolution with built-in synonym mapping.

## 2. Rules

- **R1** Server-Side Voice/Model Validation Before Any Network Call:
  - In `tools/voices.py`, `known_voice(model, voice)` must return an empty string if the model has no catalog voices recorded (empty or unknown model catalog). If the catalog knows voices for that model and `voice` is not present among them, it returns the Persian string: `«مدل {model} صدای «{voice}» رو نداره؛ صدای گوینده رو عوض کن»`.
  - In `tools/tts.py` `make()`, before any synthesis or network call, check each line: if `voice_problem(it["model"], it["voice"])` returns an error, the line immediately completes with status `"FAILED <message>"`, without calling `synth()`.
  - If the model's catalog voices list is empty or unknown, synthesis is allowed to proceed, but a one-time warning is appended to `warnings`: `«فهرست صداها خالیه؛ اول «رفرش لیست صداها» رو بزن»`.
  - In `tools/jobs.py`, `api_sample` and `api_tonesample` validate model and voice via `tts.voice_problem`, raising `ValueError` immediately if incompatible.
  - In `tools/project.py`, the response exposes `voice_problems: [{speaker, voice, model, lines: N, message}]` identifying all speakers whose voice is invalid for the model assigned to their dialogue lines in active scenes.

- **R2** UI Visual Warnings:
  - In the speakers drawer panel (`#spk`), any detected `voice_problems` are rendered prominently as red warning rows (`.vwarn.err` / `.vwarn.bad`).
  - In the line voice manager dialog (`tools/ui/dialogs.js`), when the currently selected model does not support the speaker's voice, a red warning row is displayed directly above the «ساخت صدا» action button, updating interactively if the user changes the model selector.

- **R3** Speaker Voice Dropdown with Fallback:
  - In the speakers panel (`#spk`), replace free-text voice inputs with a `<select>` populated from the catalog voices of the active default model.
  - If the speaker's current voice is not in the catalog, it is included in the dropdown with label `«{voice} (خارج از فهرست)»`.
  - An additional option `«دیگر…»` (`value="__other__"`) is included. When selected, the free-text input is shown, allowing custom voice entry.
  - If the catalog is empty for that model, the free-text input remains visible as the standard fallback.
  - Changes save immediately via the existing `/api/speaker` route (`{name, voice}`).

- **R4** Pre-flight Estimate Endpoint and Confirmation Dialogs:
  - New endpoint `/api/tts/estimate` (supporting both GET and POST) takes optional `{scene?, image?, id?, langs?, model?}` and returns:
    `{lines: int, chars: int, cost_usd: float|null, by_model: [{model, lines, chars, price, cost}], problems: int}`.
  - `lines` and `chars` reflect the spoken dialogue text (including tag characters if tags apply to English lines). `cost` calculates `(chars / 1000.0) * price`. If price is missing or unparseable, `cost_usd` is null/unknown. `problems` counts lines that will fail validation.
  - In the UI, before triggering:
    1. «ساخت همهٔ صداهای کهنه» (`#spk [data-regen-all]`)
    2. «ساخت صدای این صحنه» (`[data-regen]`)
    3. Line voice dialog «ساخت صدا» (`[data-dmake]`)
    The UI queries `/api/tts/estimate` and displays an `askConfirm` dialog:
    `«N خط، M حرف، حدود $X (مدل …)»` (or `«قیمت نامعلوم»` if price is unknown). If `problems > 0`, the dialog explicitly indicates how many lines will be skipped.
  - If the user cancels the confirmation, no generation request (`/api/regen` or `/api/linevoice`) is sent.

- **R5** Unknown Tones and Persian Synonym Mapping:
  - Lines with tones not defined in `voice-config.json` continue to synthesize without audio tags, and are reported once per job in deduplicated Persian warnings.
  - In `tools/voices.py`, add built-in synonym mapping to `DEFAULT_TONES` and runtime resolution:
    - `شوکه` -> `surprised` (`[surprised]`)
    - `خسته` -> `neutral` (no tag)
    - `همدل` -> `neutral` (no tag)
    - `گیج` -> `confused` (`[confused]`)
    - `طعنه` -> `sarcastic` (`[sarcastic]`)
    - `با صدای کمی بلندتر` -> `loud` (`[loudly]`)
  - Missing default tones/synonyms are merged in memory during `load_config()`. Existing user entries in `voices/voice-config.json` are never overwritten, and the file is not modified on disk on read operations.
