# AirWise — Urban Air Quality Assistant (PromptWars Challenge 6)

A GenAI-powered assistant that helps families and communities get through severe winter smog.
It pulls **live** air-quality data, forecasts the next 24 hours, and uses Google Gemini to build a
plan of low-emission daily routines, indoor air hacks and sustainable alternatives tailored to the
household. Each suggestion explains its direct impact.

## Real-time features
| Feature | How it works |
|---|---|
| Live AQI, PM2.5, PM10, NO₂, O₃ + weather | Open-Meteo Air Quality + Forecast APIs (no key needed), fetched concurrently |
| Auto-refresh | Dashboard refreshes every 5 min (pauses in background tabs, catches up on return), with a manual **Refresh** button and a "LIVE · updated x min ago" bar |
| 24-hour forecast chart | Hourly US AQI bars coloured by category, with an accessible table view |
| Best / worst time outside | Computed from the hourly forecast (daytime only, 2-hour windows) |
| Trend | Improving / worsening / stable over the next 3 hours |
| Plan staleness alert | If the AQI category changes after the plan was generated, a banner offers to update the plan |
| "My Location" | Browser GPS + reverse geocoding (BigDataCloud, no key) shows your real city name |
| Context-aware chat | Follow-up chat gets the live snapshot, forecast, plan and recent turns |
| Works without AI | With no `GEMINI_API_KEY`, a rule-based planner and chat still use the live data |

## Run locally
```bash
pip install -r requirements.txt
cp .env.example .env          # add GEMINI_API_KEY (from https://aistudio.google.com/apikey)
make run                      # http://localhost:8000
```

## Tests
```bash
make test      # Python: 224 tests, ~96% coverage
make test-js   # Front-end helpers (node --test)
make lint
```

## Deploy (Google Cloud Run)
```bash
gcloud run deploy airwise --source . --region asia-south1 \
  --allow-unauthenticated --set-env-vars GEMINI_API_KEY=YOUR_KEY
```

## Security
- Strict CSP (no inline scripts), HSTS, `nosniff`, `X-Frame-Options: DENY`, `no-store` on API responses
- Per-IP rate limits (general 30/min, AI endpoints 10/min)
- Pydantic validation on every input; all model output is HTML-stripped and rendered with `textContent`
- Prompt-injection defence: user text, location names and chat history are wrapped in `<user_data>` tags that the system prompt marks as untrusted
- The API key is never logged or returned. `/api/health` reports only whether AI is enabled.

## Accessibility
Skip link, ARIA combobox for location search, `aria-live` announcements for live AQI changes,
a chart text description plus data table, keyboard-operable controls with visible focus,
`prefers-reduced-motion` and light/dark themes.
