# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Python backend for running stats. A FastAPI web API, **exposed on the web**, serves the front's two pages (`/dashboard/week`, `/dashboard/season`: every metric computed, judged and formatted) from MongoDB Atlas (database `jeanCours`). A Garmin Connect sync fills Atlas: the API runs it before answering, at most once per slot (00:00, 09:00, 13:00, 18:00 local time), and `scripts.sync_garmin` runs it locally. Despite the folder name (`Projets/Javascript`), this repo is Python only.

## Commands

Use the project virtualenv at `.venv` (Windows layout, Python 3.15). Run everything from the project root. To recreate it: `py -3.15 -m venv .venv`, then install `requirements-dev.txt`. When upgrading, pick versions that support the venv's Python and were released at least two weeks ago; install with `--only-binary=:all:` to catch missing wheels.

```sh
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt   # everything: web + sync + tests + uvicorn
.venv/Scripts/python.exe -m jean_cours                            # run the API on 0.0.0.0:8000
.venv/Scripts/python.exe -m uvicorn jean_cours.api.app:app --reload   # run the API with autoreload
.venv/Scripts/python.exe -m pytest                                # run all tests
.venv/Scripts/python.exe -m pytest tests/test_weekly.py::whenGetTrainingLoadByDay_thenStopsAtToday   # one test
.venv/Scripts/python.exe -m pytest -k Dashboard                   # tests matching a name
```

Scripts below touch Atlas and/or Garmin. **Ask the user before running any of them**, and before anything else that imports `jean_cours.db` outside the tests.

```sh
.venv/Scripts/python.exe -m scripts.sync_garmin                   # sync Garmin -> Atlas since the last sync
.venv/Scripts/python.exe -m scripts.sync_garmin --since 2015-01-01 --until 2024-12-31   # backfill a period (re-runs are safe; --until keeps the last sync date)
# --delay N: seconds between FIT downloads (default 1) to avoid Garmin rate limits.
.venv/Scripts/python.exe -m scripts.set_thresholds                # store the HR threshold from .env for hrTSS
```

No linter or formatter is configured.

## Layout

```
jean_cours/          web API package (deployed). Only api/auto_sync.py imports Garmin code.
  __main__.py        runs uvicorn
  db.py              Mongo connection (on import), collections, upserts, last sync, sync claim, Garmin tokens
  api/app.py         FastAPI routes; api/schemas.py response models (Swagger)
  api/auto_sync.py   sync slots: dashboard routes sync Garmin first when a slot is due
  stats/pipelines.py ActivityFilter and its $match, week_monday
  stats/weekly.py    daily training load (thresholds from Mongo)
  stats/training_load.py  pure hrTSS / CTL / ATL / TSB math
  stats/alerts.py    pure load alerts (formerly the front's alerts.ts, now deleted there; no shock weeks), thresholds from env
  stats/formatting.py  every display string (fr-FR); the front has no formatter
  stats/dashboard.py /dashboard/week and /dashboard/season: metrics, levels, lines, series
garmin_sync/         Garmin client (client.py), sync (sync.py), encrypted token store (token_store.py)
scripts/             CLI entry points, run with python -m scripts.<name>
docs/                garmin-activity-fields.md: activity fields with units
```

- **Boundary:** in `jean_cours/`, only `api/auto_sync.py` may import Garmin code, and only `garmin_sync.sync`. `stats/`, `db.py` and `app.py` never import `garmin_sync`, `garminconnect` or `garmin_fit_sdk`. `tests/test_architecture.py` enforces it. There is no sync route: the dashboard routes sync through a FastAPI dependency.
- **Requirements:** `requirements.txt` is what the web API needs at runtime, Garmin packages included, and is all that Vercel installs. Keep dev packages out of it; `requirements-dev.txt` adds uvicorn and the test tools.

## Deployment

Vercel deploys from GitHub `main` (pushing deploys). `pyproject.toml` sets `[tool.vercel] entrypoint = "jean_cours.api.app:app"`. **When `pyproject.toml` exists, Vercel installs `[project].dependencies` and ignores `requirements.txt`** (a deploy without them crashed with `No module named 'fastapi'`). Keep both lists identical; `tests/test_requirements.py` checks it. Vercel offers Python 3.12 (default), 3.13 and 3.14, not 3.15, so `.python-version` pins 3.14. Dependency upgrades must also have wheels for that version (check with `pip install --dry-run --python-version 3.14 --only-binary=:all: --platform manylinux_2_17_x86_64 --implementation cp --target <tmp> -r requirements.txt`). Mongo credentials are Vercel environment variables, not `.env`. Vercel also needs `GARMIN_TOKEN_KEY` (the same key as `.env`), `GARMIN_MAIL`/`GARMIN_PASSWORD` (password fallback), optionally `SYNC_TIMEZONE` (default `Europe/Paris`), and a Mongo user with write access.

## Comments

Google-style docstrings (`Args:`, `Returns:`, `Raises:`). Comment only when the code doesn't say it already. Keep it minimal, in short sentences.

## Tests

- Naming: test functions are `whenMethodName_thenWhatItDoes` (`pytest.ini` collects `when*`, not `test_*`). Each test body has three sections marked `# Given`, `# When`, `# Then`; keep the comments even when a section is empty.
- `tests/conftest.py` replaces `pymongo.MongoClient` with an in-memory mongomock client **before** `jean_cours.db` is imported, and empties all collections before each test. Tests never touch Atlas. Never import app modules in `conftest.py` above that patch.
- The code only uses `find`, no aggregation pipeline. If one comes back, check mongomock supports its operators (it raises `NotImplementedError` otherwise, and its `$group` returns a document on empty input, unlike real MongoDB): patch them in `conftest.py`.
- Garmin is never called: tests `monkeypatch` the names imported into `garmin_sync.sync` (`login`, `fetch_from_date`, `download_fit_from_id`), replace `garmin_sync.client.Garmin` with the `fake_garmin` fixture in `tests/test_garmin_client.py`, or pass a fake client object to `fetch_from_date` / `download_fit_from_id`. Because Garmin is faked, a garminconnect upgrade is only proven by a real sync.
- Pin a known bug with a `@pytest.mark.xfail(strict=True)` test. Fixing the bug makes the test pass, which fails the run until the `xfail` marker is removed.

## Configuration

`.env` (gitignored) must define `MONGO_USERNAME`, `MONGO_PASSWORD`, `MONGO_URL`, `MONGO_APP_NAME`; for the sync `GARMIN_TOKEN_KEY`, `GARMIN_MAIL`, `GARMIN_PASSWORD`; for `set_thresholds` `THRESHOLD_DATE`, `LTHR`, `RESTING_HR`, `MAX_HR`, `TRIMP_A`, `TRIMP_B`. Keep personal values (thresholds included) in `.env`, never in committed files.

Garmin tokens (garminconnect 0.3 JSON; the refresh token gives lasting account access) are stored in Mongo `garminTokens`, encrypted with Fernet by `garmin_sync/token_store.py`. The key is `GARMIN_TOKEN_KEY`, never in Mongo or committed. A missing key raises `MissingTokenKey`; a key that doesn't match counts as no tokens. `login` saves the session's tokens after logging in, and `update_fit` saves them again at the end, because garminconnect may refresh them mid-sync. When Mongo has none, `login` reads the legacy `ressources/token/garmin_tokens.json` once (gitignored; never written again). Only when tokens are missing or rejected (`GarminConnectAuthenticationError`) does `garmin_sync.client.login` fall back to email/password. Network and rate-limit errors propagate and never trigger a password login. If Garmin then asks for an MFA code, only an interactive run (`scripts.sync_garmin`) prompts; a non-interactive call raises `GarminLoginRequired`.

## Architecture

Layering: `api/app.py` (routes) → `stats/dashboard.py` → `stats/alerts.py`, `stats/formatting.py`, `stats/weekly.py` (training load) → `stats/pipelines.py` + `db.py` (collections). Sync path: `scripts/sync_garmin.py` or `api/auto_sync.py` → `garmin_sync/sync.py` → `garmin_sync/client.py` (+ `token_store.py`) + `jean_cours/db.py`.

- **Swagger:** generated by FastAPI at `/docs` (spec at `/openapi.json`). Every route declares `response_model`, `tags` and `summary`; response models live in `api/schemas.py`, with units in field descriptions. A new route or metric needs the same. FastAPI validates responses against these models, so a mismatch is a 500.
- **Import-time side effects:** importing `jean_cours.db` creates the Mongo client, which resolves the cluster's DNS record but writes nothing. Never add writes at import: on Vercel every cold start imports it. The web API writes only through the auto sync, so its Mongo user needs write access. Unique indexes (`activities.activityId`, `thresholds.date`, `wellness.date`) are created by `db.ensure_indexes()`, called at the start of each Garmin sync.
- **Sync (`update_fit`):** logs in once and passes that client to every Garmin call. It reads `configuration.lastDate` (defaults to today) unless `since` is given, fetches activities (garminconnect pages through them), upserts each Garmin summary, then downloads the original FIT file and merges `workoutFeel`/`workoutRpe` into the same document. Then it sets `lastDate` to today and `lastSyncAt` to now (naive UTC), unless `until` is given. Activities are stored as the raw Garmin JSON (camelCase fields like `distance`, `hrTimeInZone_1`, `startTimeLocal` converted to `datetime`).
- **Auto sync (`api/auto_sync.py`):** a FastAPI dependency of both dashboard routes runs `sync_if_due(now)` before the dashboard is computed. `latest_slot` gives the latest of `SYNC_HOURS` (0, 9, 13, 18) at or before now, in `SYNC_TIMEZONE`. `db.claim_sync` atomically sets `configuration.syncStartedAt` only if `lastSyncAt` is before the slot and no claim is younger than 5 min, so concurrent requests sync once. The winner runs `update_fit(interactive=False)`. Errors (Garmin down, `GarminLoginRequired`) are logged, never raised: the route answers with stored data. The claim then blocks retries for 5 min. Tests fake it: the autouse `garmin_syncs` fixture in `conftest.py` replaces `auto_sync.update_fit`.
- **Activity filter:** `pipelines.ActivityFilter(start, end, types)` selects the activities (`activity_match` builds the `$match`). Bounds are widened to whole ISO weeks; a missing bound means no limit. `types` defaults to `RUNNING_TYPES` (1, 6). Raw activity fields, with units, are listed in `docs/garmin-activity-fields.md`.
- **Dates:** when turning a week key into a date, use ISO (`date.fromisocalendar`, `%G-%V-%u`, `week_monday`), never `%Y`/`%W`.
- **Training load:** `weekly.get_training_load_by_day(last_day, today)`, used by the dashboard: every day from the first run to `last_day`, cut at `today`.
  - `stats/training_load.py` holds the pure math: `hr_tss` (Banister TRIMP from `duration` and `averageHR`, scaled so 1 h at LTHR = 100) and `daily_load` (CTL/ATL over 42/7 days; TSB = previous day's CTL − ATL).
  - Thresholds (`lthr`, `restingHr`, `maxHr`, `trimpA`, `trimpB`) are dated documents in `thresholds`, set by `scripts.set_thresholds` from `.env` (one dated entry per run; a new `THRESHOLD_DATE` adds one). Each run uses the latest one on or before its day. None stored → `weekly.NoThresholds`, which the dashboard turns into null load metrics.
  - CTL/ATL always start from the first matching run in all history (warm-up) and run to `last_day`, cut at today; no slicing (the dashboard picks its days).
- **HRV (wellness):** the sync stores one `wellness` document per day (`date` datetime at midnight, `lastNightAvg`, `weeklyAvg`, `baselineLow`/`baselineHigh` = Garmin's balanced range, `lowUpper`, `status`) from `get_hrv_data`, for every day from `since`/last sync to `until`/today. Unique index `wellness.date`.
- **Dashboard:** `/dashboard/week` and `/dashboard/season` return 17 metrics (`hours, dplus, long, streak, distance, tss, tsb, ramp, drop, vfc, light, mono, rest, zones, pace, hr, rpe`), each `{id, group, label, subtitle, value, display, level, thresholds, reference, series}`. The backend computes, judges and formats everything; the front only displays. These are the API's only routes. `dashboard.load_history` reads all history up to the last requested week, so alerts don't depend on the range. Threshold and reference lines are in the series' unit. `level` only for the 10 alerts and `vfc`. Without a stored HR threshold, `tss, tsb, ramp, drop, mono` are null. Alert thresholds: 17 env variables listed in `README.md` (defaults in `alerts.Thresholds`). `long` (« Sortie trop longue ») is per run, not per day: `_load_runs` also returns each run alone, `alerts.check_sessions` compares each with the longest run of the 30 days before it, and the week takes `worst_session`. TSB in alerts and dashboard is the day's CTL − ATL, unlike `daily_load`'s `tsb` (previous day). `workoutRpe` is stored × 10; the dashboard divides by 10.
- **No planning here:** the season plan lives in the front's YAML files; the backend stores no week types.
