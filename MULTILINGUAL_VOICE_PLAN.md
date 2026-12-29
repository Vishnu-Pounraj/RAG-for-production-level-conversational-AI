# Multilingual Chat & Voice Tutor Execution Plan

## 1. Current Backend Readiness & Blocking Gaps

Your codebase already contains query-translation scaffolding inside [`check_guardrails`](app/views.py#L430-L476) and `prompts.yaml`, but four specific constraints currently lock the chat to English:

1. **English-only constant whitelist (`app/constant.py` lines 23–28):**
   - `ALLOWED_LANGUAGES = {"english"}` and `SUPPORTED_LANGUAGES_TEXT = "English"`.
2. **Early block in [`_prepare_rag_prompt`](app/views.py#L742-L765):**
   - Even though `guard["translated_content"]` translates non-English queries into English, lines 755–765 immediately return `CONSTANT.BLOCKED_LANGUAGE_MESSAGE` (`"Sorry, I am currently unable to assist in ..."`) when `detected_lang` or `requested_lang` is not in `ALLOWED_LANGUAGES`.
3. **Mixed-language override (`prompts.yaml` lines 73–75):**
   - `guardrail_prompt` forces mixed queries containing any English words (e.g., `"Python variables enna?"` or `"FastAPI route kaise banate hain?"`) to be classified as `English`, overriding Tanglish/Hinglish/Spanglish user queries.
4. **English-only follow-up chips & fallbacks (`app/views.py` lines 622–678, `prompts.yaml` lines 404–425):**
   - `_generate_suggested_questions()` and `follow_up_questions_prompt` do not accept `{language}`, so follow-up chips stay English; `empty_msg` (line 829) and fallback suggestions are also hardcoded in English.

---

## 2. Target Architecture

### A. Cross-Lingual RAG Strategy ("Retrieve in English, Tutor in Learner's Language")
Because your local ChromaDB collection (`./chroma_db`, `vk_collection_v0`) and `all-MiniLM-L6-v2` embeddings index **English** PDF chunks, you do **not** need to re-index documents:

1. **Language Mode (`Auto` or explicit language):**
   - Honor an explicit UI language selection (e.g., `English`, `Tamil`, `Hindi`, `Telugu`, `Spanish`, `French`, `German`, `Arabic`), or auto-detect spoken/typed language when set to `Auto`.
2. **Search in English:**
   - Pass the English `guard["translated_content"]` into `_contextualize_query_with_history` and `HybridRetrieval.hybrid_search()` so semantic + BM25 retrieval against English course PDFs preserves full accuracy.
3. **Respond & Coach in Target Language:**
   - Pass `target_language` to `chatbot_lms.LMS.prompt_template`, `_generate_suggested_questions()`, `generate_history_title()`, and empty-context fallbacks while keeping Python/R code snippets and technical identifiers in English/backticks.

### B. Multilingual Voice Stack ($0 / No Credit Card)
- **Speech-to-Text (STT — 99+ languages): Groq `whisper-large-v3-turbo`**
  - Runs on your existing `AsyncGroq` client (`GROQ_API_KEY` + `groq==0.37.1` — **0 new API keys, 0 new packages**).
  - Free tier limits: up to 2,000 requests/day, 8 hours audio/day, 25 MB max upload, ~216x real-time speed.
  - Supports configurable `GROQ_STT_MODEL` (default `whisper-large-v3-turbo`, optional `whisper-large-v3` for heavy accents).
- **Text-to-Speech (TTS — 74+ languages): `edge-tts` + Browser `window.speechSynthesis` fallback**
  - *Why `edge-tts` instead of Groq Orpheus TTS:* Groq Orpheus TTS supports English and Arabic Saudi only, whereas `edge-tts` provides Microsoft Neural multilingual voices across 74+ languages (including Tamil, Hindi, Telugu, Spanish, French, German, Arabic, Japanese) with **no API key or GPU RAM**.
  - Strip code blocks, URLs, markdown asterisks, and `[Source-N]` markers before synthesis so the voice speaks clean natural sentences.

---

## 3. Step-by-Step Execution Plan

### Phase 1 — Unlock Multilingual Chat in Backend
- **`app/constant.py`**
  - Replace single-language whitelist with a normalized `SUPPORTED_LANGUAGES` dictionary (mapping canonical language names and ISO codes such as `en` → `English`, `ta` → `Tamil`, `hi` → `Hindi`, `te` → `Telugu`, `es` → `Spanish`, `fr` → `French`, `de` → `German`, `ar` → `Arabic`, etc.).
  - Update `SUPPORTED_LANGUAGES_TEXT` dynamically from `SUPPORTED_LANGUAGES`.
- **`prompts.yaml`**
  - Update `guardrail_prompt` language rules:
    - Permit all languages in `{supported_languages}` (return `Response: None`).
    - When a query mixes non-English grammar with programming/technical nouns (`Python`, `FastAPI`, `DataFrame`), detect the dominant conversational language instead of forcing `English`, while translating the full query cleanly to English in `Translated Content`.
  - Update `follow_up_questions_prompt` to include `{language}` (`Return all 3 suggested questions in {language}.`) and instruct `chatbot_lms.LMS.prompt_template` to explain in `{language}` while keeping code blocks and syntax in English.
- **`app/models.py`**
  - Allow `ChatRequest.language` to accept `"Auto"` (in addition to named languages).
- **`app/views.py`**
  - Update `_prepare_rag_prompt` to remove the English-only blocker and allow all `SUPPORTED_LANGUAGES` (blocking only explicitly unsupported languages cleanly).
  - Resolve `target_language` deterministically: explicit non-`"Auto"` `request.language` (or explicit `requested_lang` in the prompt) takes priority; `"Auto"` falls back to `detected_lang`.
  - Update `_generate_suggested_questions`, `generate_history_title`, and localized no-context fallback messages to accept `target_language`.

### Phase 2 — Multilingual Voice Service & Endpoints
- **`requirements.txt`**
  - Add `edge-tts` (single lightweight pure-Python package; STT reuses `groq==0.37.1`).
- **New `app/voice_service.py`**
  - `transcribe_audio(audio_bytes, filename, language_hint=None)`: sends recorded audio to `client.audio.transcriptions.create(model=GROQ_STT_MODEL, response_format="verbose_json")` and returns `text`, `language_code`, and canonical `language` name.
  - `clean_text_for_speech(text)`: strips fenced code blocks (replacing with a brief spoken cue or omitting raw syntax), inline backticks, markdown symbols, URLs, and `[Source-N]` markers.
  - `synthesize_speech(text, language)`: maps target language/ISO code via `LANGUAGE_VOICE_MAP` (e.g., `ta-IN-PallaviNeural`, `hi-IN-SwaraNeural`, `te-IN-ShrutiNeural`, `es-ES-ElviraNeural`, `fr-FR-DeniseNeural`, `ar-SA-ZariyahNeural`, `en-US-AvaMultilingualNeural`) and streams MP3 bytes via `edge_tts.Communicate`.
- **`app/models.py` & `main.py` (JWT-protected via `_require_auth`)**
  - Add `POST /voice/transcribe` (`UploadFile` audio + optional `language` form param → `{text, language_code, language}`).
  - Add `POST /voice/speak` (`VoiceSpeakRequest {text, language}` → `StreamingResponse` `audio/mpeg`).
  - Reject oversized audio uploads (> 25 MB) and empty audio cleanly with `400` / `413`.

### Phase 3 — Frontend Multilingual & Light Neonic Voice Controls
- **`frontend/index.html`**
  - Add a compact **Tutor Language selector (`#hubLanguageSelect`)** (`Auto`, `English`, `Tamil`, `Hindi`, `Telugu`, `Spanish`, `French`, `German`, `Arabic`) and a **🔊 Auto-Speak toggle (`#voiceAutoSpeakBtn`)** in the AI Tutor header.
  - Add a **🎙 Mic record button (`#hubMicBtn`)** inside `#hubChatForm` composer next to Send.
- **`frontend/styles.css`**
  - Style the compact Light Neonic language pill, glowing cyan-orange recording pulse ring (`is-recording`) on the Mic button, and subtle audio playback wave highlight on active speaking assistant messages.
- **`frontend/app.js`**
  - Sync `#hubLanguageSelect` with `state.settings.language` and send it in `/chat` & `/chat/stream`.
  - Implement browser `MediaRecorder` capture on `#hubMicBtn` click (`start` / `stop`), upload blob via `authFetch` to `POST /voice/transcribe`, populate `#hubQueryInput` (with optional auto-send), and auto-update language if `"Auto"` detected a supported language.
  - Add per-message **🔊 Listen** controls on assistant bubbles + optional auto-play after `/chat/stream` completes, calling `POST /voice/speak` (falling back to `window.speechSynthesis` if offline or audio playback fails).

### Phase 4 — Verification Checklist
- **Multilingual RAG Text Chat:**
  - Verify `English`, `Tamil`, `Hindi`, `Spanish`, and Tanglish/Hinglish code-mixed queries search English `./chroma_db` using `translated_content` and return grounded answers + 3 follow-up chips + chat titles in the selected/detected language.
- **Voice STT & TTS APIs (`TestClient`):**
  - Confirm `401` on unauthenticated calls to `/voice/transcribe` and `/voice/speak`.
  - Test `clean_text_for_speech` strips markdown/code cleanly, `transcribe_audio` maps Whisper `verbose_json` languages, and `synthesize_speech` streams valid MP3 audio (`edge-tts`).
- **Browser E2E (`Chrome / Selenium`):**
  - Verify `#hubLanguageSelect`, Mic button states, Listen button rendering, Light Neonic styling, and `0` console `SEVERE` errors.
