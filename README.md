# Jean Cours · backend

FastAPI web API serving running stats (distance, zones, hrTSS/CTL/ATL/TSB, HRV, load alerts) from MongoDB Atlas to the Jean Cours frontend. A Garmin Connect sync fills Atlas: the API runs it before answering, at most once per slot (00:00, 09:00, 13:00, 18:00), and `scripts.sync_garmin` runs it locally.

Swagger: `/docs` on the running API.

## Run

```sh
py -3.15 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest                       # tests, in memory (no Atlas, no Garmin)
.venv/Scripts/python.exe -m jean_cours                   # API on 0.0.0.0:8000 (reads Atlas)
.venv/Scripts/python.exe -m scripts.sync_garmin          # Garmin activities + HRV -> Atlas
```

## Routes

| Route | Page |
|---|---|
| `GET /dashboard/week?monday=YYYY-MM-DD` | One week: 17 metrics with daily series (8 weeks for weekly alerts), status, totals |
| `GET /dashboard/season?from=YYYY-MM-DD&to=YYYY-MM-DD` | One value per week for the same metrics, plus hours and D+ per week |

Each metric comes ready to display: `display` text (fr-FR), `level` (`ok` / `orange` / `red`, alerts and VFC only), threshold lines and a reference line in the series' unit.
## Environment variables

Local values go in `.env` (gitignored). On Vercel, set them in the project's environment variables.

| Variable | Where | Meaning |
|---|---|---|
| `MONGO_USERNAME`, `MONGO_PASSWORD`, `MONGO_URL`, `MONGO_APP_NAME` | API, sync | Atlas connection |
| `GARMIN_TOKEN_KEY` | API, sync | Fernet key encrypting the Garmin tokens in Mongo. Same value locally and on Vercel. Generate: `.venv/Scripts/python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `GARMIN_MAIL`, `GARMIN_PASSWORD` | API, sync | Garmin login, only when saved tokens are missing or rejected |
| `SYNC_TIMEZONE` | API | Optional, default `Europe/Paris`. Timezone of the sync slots (00:00, 09:00, 13:00, 18:00): a dashboard request syncs Garmin first if the last sync is before the latest slot |
| `THRESHOLD_DATE`, `LTHR`, `RESTING_HR`, `MAX_HR`, `TRIMP_A`, `TRIMP_B` | `scripts.set_thresholds` | Heart-rate thresholds for hrTSS |

### Alert thresholds (API)

Optional: a missing, empty or non-numeric value keeps the default. **Add the ones you change on Vercel.**

| Variable | Default | Alert |
|---|---|---|
| `ALERT_PEAK_ORANGE` | `0.20` | Hours, D+: orange above +20 % vs the 4 weeks before |
| `ALERT_PEAK_RED` | `0.40` | Same, red above +40 % |
| `ALERT_PEAK_MIN_HOURS` | `3` | Hours and D+ alerts stay off while the 4-week average is under 3 h |
| `ALERT_STREAK_ABOVE` | `0.15` | A week counts in a streak above +15 % hours vs the 4-week average |
| `ALERT_STREAK_WEEKS` | `3` | Streak red from 3 weeks |
| `LIGHT_WEEK_BELOW` | `-0.25` | A finished week is light under −25 % hours vs the 4-week average |
| `LIGHT_WEEK_MAX_GAP` | `6` | Orange from 6 weeks since the last light week |
| `TSB_ORANGE_BELOW` | `-25` | TSB orange under −25 |
| `TSB_RED_BELOW` | `-35` | TSB red under −35 |
| `CTL_RAMP_ORANGE` | `5` | CTL gain vs the week before: orange above +5 |
| `CTL_RAMP_RED` | `8` | Red above +8 |
| `CTL_DROP_WEEKS` | `3` | Orange after 3 weeks of falling CTL (light weeks skipped) |
| `MONOTONY_ORANGE` | `2` | Orange above a monotony of 2 (mean / standard deviation of 7 daily TSS) |
| `REST_DAYS_MIN` | `2` | Orange under 2 days without a run |
| `ALERT_SESSION_ORANGE` | `0.10` | Sortie trop longue: a run is orange above +10 % in duration vs the longest run of the window before it |
| `ALERT_SESSION_RED` | `0.30` | Same, red above +30 % |
| `ALERT_SESSION_WINDOW_DAYS` | `30` | The window: the days before each run. Every run is compared, not every day; the week takes its worst run |

HRV (VFC) has no variable: orange when the 7-night average is under Garmin's usual range, red when Garmin rates it low.
