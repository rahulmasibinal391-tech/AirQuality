# AirWise — Urban Air Quality Assistant

**Google PromptWars Virtual · Challenge 6.** A GenAI-powered assistant that helps families and
communities get through severe winter smog. It combines **live** air-quality data with
**Google Gemini** to build a personal plan of low-emission daily routines, indoor air hacks and
sustainable alternatives, tailored to the household's location and lifestyle. Every suggestion
explains its direct impact.

[![CI](https://github.com/rahulmasibinal391-tech/AirQuality/actions/workflows/ci.yml/badge.svg)](https://github.com/rahulmasibinal391-tech/AirQuality/actions/workflows/ci.yml)

## Features

| Area | What it does |
|---|---|
| **Live data** | US AQI, PM2.5, PM10, NO₂, O₃ and weather from Open-Meteo, auto-refreshed every 5 minutes with a LIVE status bar |
| **24-hour forecast** | Hourly AQI chart, accessible data table, best and worst daytime windows, and the 3-hour trend |
| **Personal plan** | Morning, afternoon and evening routines; ventilation timing; indoor fixes; cooking, transport and heating alternatives; community actions |
| **Impact** | Each tip says *why* it helps, gives an impact estimate, and shows effort, cost and confidence |
| **Stale-plan alert** | If the AQI category changes after the plan was made, a banner offers to regenerate it |
| **Follow-up chat** | Answers grounded in the live snapshot, forecast, plan and recent turns; off-topic questions are declined |
| **Always works** | Gemini → Groq failover, then a rule-based planner that still uses the live forecast |

## How Generative AI is used

| Where | Model | Purpose |
|---|---|---|
| `POST /api/plan` | Google Gemini `gemini-2.5-flash` (JSON mode) | Personalised plan from live data, forecast and household profile |
| `POST /api/chat` | Google Gemini | Context-aware follow-up answers |
| Failover | Groq `llama-3.3-70b-versatile` (optional) | Used only if Gemini fails or times out |

Model output is treated as untrusted: JSON is extracted defensively, all HTML is stripped, and the
result is validated with Pydantic before it reaches the browser. User input (location names,
questions, chat history) is wrapped in `<user_data>` tags that the system prompt marks as data,
not instructions, to resist prompt injection.

## Architecture

```mermaid
flowchart LR
  UI["Browser<br/>ES modules, no framework"] -->|JSON| API["FastAPI routers<br/>air · plan · chat"]
  API --> AIR["air_data + forecast"]
  AIR --> OM["Open-Meteo APIs"]
  API --> AS["assistant"]
  AS --> P["llm_providers<br/>Gemini → Groq"]
  AS --> FB["fallback_planner<br/>rules + live forecast"]
  API --> C[("TTL caches")]
```

```
app/
  main.py               app factory: middleware, routes, static files
  config.py             typed settings from environment variables
  constants.py          every threshold, limit and URL in one place
  security.py           security headers, CSP, body-size limit, safe error handlers
  limiter.py            per-IP rate limits (general and AI)
  schemas.py            Pydantic request/response models
  routers/              air.py · plan.py · chat.py
  services/
    air_data.py         live snapshot assembly (concurrent upstream calls)
    forecast.py         pure 24 h analysis: windows and trend
    aqi.py              EPA AQI categorisation
    assistant.py        plan/chat orchestration with provider failover
    llm_providers.py    Gemini and Groq adapters behind one interface
    model_output.py     JSON extraction and sanitisation of model output
    prompts.py          prompt construction with injection-safe data tags
    fallback_planner.py deterministic plan/answers from live data
    geocode.py          city search and reverse geocoding
    cache.py · http_json.py
  static/
    index.html · styles.css
    js/                 main · location · profile · live · plan · chat · render-* · api · dom · aqi-utils
```

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env        # add GEMINI_API_KEY (and optionally GROQ_API_KEY)
make run                    # http://localhost:8000
```

## Quality checks

```bash
make check      # ruff lint + format, mypy --strict, pytest, node tests
make lint-js    # ESLint (bans innerHTML/eval in the frontend)
```

- **Tests:** 277 Python tests (~99% coverage) plus 12 JavaScript tests. They cover failover,
  prompt-injection handling, security headers, rate limits, forecast maths and the API end to end.
  The network and AI SDKs are mocked.
- **Static analysis:** `ruff` (including the bandit security rules) and `mypy --strict` with no
  errors; ESLint for the frontend.
- **CI:** GitHub Actions runs all of the above on every push.

## Security

- Strict CSP: same-origin only, no inline scripts or styles, no third-party origins
- HSTS, `nosniff`, `X-Frame-Options: DENY`, COOP/CORP and a restrictive `Permissions-Policy`
- Per-IP rate limits on every API route (30/min general, 10/min AI) with JSON 429 + `Retry-After`
- 64 KB request-body limit; Pydantic validation on every input
- Model output is HTML-stripped; the frontend writes text only via `textContent`
- No stack traces or keys are ever returned; `/api/health` reports provider names only
- The API key lives only in environment variables (`.env` is git-ignored)

## Accessibility

- 0 axe-core violations (WCAG 2.2 AA plus best practices) in light and dark themes
- Skip link, landmarks, ARIA 1.2 combobox for location search, labelled form groups
- Errors are announced, the invalid field is marked `aria-invalid` and receives focus
- Focus moves to the results heading after submitting; live AQI changes are announced politely
- Chart has a text description and an equivalent data table; all controls work by keyboard
- Respects `prefers-reduced-motion` and `prefers-color-scheme`

## Deploy

**Vercel:** import the repo. Vercel detects the FastAPI app in `app/main.py`. Set `GEMINI_API_KEY`
(and optionally `GROQ_API_KEY`) under Project → Settings → Environment Variables.

**Google Cloud Run:**

```bash
gcloud run deploy airwise --source . --region asia-south1 \
  --allow-unauthenticated --set-env-vars GEMINI_API_KEY=YOUR_KEY
```

## License

MIT. Air-quality data © [Open-Meteo](https://open-meteo.com) (CAMS), CC BY 4.0.
