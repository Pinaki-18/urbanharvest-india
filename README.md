# UrbanHarvest India — Local MVP v0.1

A runnable browser-first prototype based on the uploaded **UrbanHarvest India PRD v1.0** and SmartGrow AI project plan.

## What is included

- Responsive browser UI with Dashboard, Smart Farm Designer, Tasks, Harvest Log and Farmer Assistant.
- Agriculture-focused AI assistant integration (enabled with an OpenAI-compatible API key); transparent rule-based fallback when no key is configured.
- Optional plant-photo analysis (JPG, PNG, WebP; 5 MB limit) through a vision-capable model.
- Browser voice input and spoken answers where the browser supports Web Speech APIs.
- Multilingual assistant responses and an explicit translate action for agricultural text, including English, Hindi, Odia and other listed Indian languages.
- Farm profile form covering site, area, sunlight, water, electricity, household size, budget, time and crop preferences.
- Rule-based crop suitability suggestions and an illustrative zone allocation.
- Save farm plans to a local SQLite database.
- Create starter tasks and mark tasks complete.
- Record actual harvest weights.
- Installable PWA shell for supported browsers.
- FastAPI backend and interactive API docs at `/docs`.

## Run on Windows

1. Install Python 3.10 or newer.
2. Extract this ZIP.
3. Double-click `run_windows.bat`.
4. Wait for dependencies to install.
5. Open **http://127.0.0.1:8000** in your browser.
6. API documentation: **http://127.0.0.1:8000/docs**.

## Run on macOS / Linux

```bash
chmod +x run_mac_linux.sh
./run_mac_linux.sh
```

Then open http://127.0.0.1:8000.

## Important prototype limitations

This is a **testable MVP foundation**, not a production launch build.

- Crop recommendations are deterministic demo rules using a small sample crop catalogue. They are not a validated agronomy model.
- Without `OPENAI_API_KEY`, the assistant falls back to limited deterministic guidance. Add the key in Render Environment to enable AI responses and image analysis.
- AI photo analysis is an advisory visual assessment, not a confirmed plant-disease diagnosis. A vision-capable model must be configured; validate high-impact advice with local agricultural experts.
- Browser voice input depends on Web Speech API support and microphone permission. Spoken answers depend on the browser's speech synthesis voices. Availability varies by browser and language.
- IoT, irrigation control, partner installation, payment, marketplace and aquaponics functions are not implemented.
- The area layout is illustrative and is not a construction drawing or structural approval.
- Rooftop load, waterproofing, drainage, electrical safety and tank installation must be reviewed by qualified professionals.
- Aquaculture/fish/prawn stocking is intentionally excluded from the MVP.
- SQLite is used for easy local testing. The PRD's production architecture calls for PostgreSQL/PostGIS, object storage, Redis/time-series data and additional services.
- The web app is responsive and has a basic PWA install shell. It is **not yet a Play Store or Apple App Store native application**. The PRD specifies Flutter mobile clients; those should be built against the same API after the browser MVP is validated.
- No real AI API key is required to run this prototype.

## Enable the AI Farmer Assistant

Set these environment variables in Render (or your local environment):

- `OPENAI_API_KEY` — required to enable live AI responses and photo analysis.
- `OPENAI_MODEL` — optional; defaults to `gpt-4o-mini`. Choose a model that supports image input for photo analysis.
- `OPENAI_BASE_URL` — optional; defaults to the OpenAI Chat Completions endpoint. Use only a trusted compatible provider.

Do not put API keys in frontend JavaScript or commit them to GitHub. The browser sends questions and an optional compressed-size-limited image to FastAPI; the provider key remains server-side. The assistant's language selector controls the language of its response. Voice features use browser-native APIs and do not require a separate voice API key.

## Data

Local data is stored in `app/urbanharvest.db` and created automatically on first run. To reset your test data, stop the server and delete that file.

## API endpoints

- `GET /api/health`
- `GET /api/crops`
- `POST /api/plan`
- `POST /api/gardens`
- `GET /api/gardens`
- `GET /api/gardens/{garden_id}`
- `GET /api/tasks`
- `PATCH /api/tasks/{task_id}`
- `POST /api/gardens/{garden_id}/harvests`
- `GET /api/gardens/{garden_id}/harvests`
- `POST /api/assistant`

## Product/architecture note

The uploaded PRD v1.0 names the product **UrbanHarvest India** and specifies **Flutter mobile + responsive web, Python FastAPI, PostgreSQL/PostGIS, object storage, Redis and a time-series sensor store**. The earlier SmartGrow plan proposed Java/Spring Boot for the backend. This MVP follows the uploaded PRD's FastAPI direction for a quick local test. If Java/Spring Boot remains a firm requirement, that is an architecture decision to make before production development—not something silently mixed into this prototype.

## Suggested next steps

1. Validate the planner and user journey with different household sizes and space types.
2. Review the crop catalogue and recommendations with a horticulture expert for the pilot region.
3. Define the first supported city/PIN-code data and crop calendar.
4. Approve the final client architecture (Flutter vs separate native apps) and production backend stack.
5. Add authentication, secure image storage, reviewed agronomy retrieval, and a validated diagnostic model.
