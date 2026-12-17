"""Web API. Dashboard stats; each route first syncs Garmin when a slot is due (see auto_sync)."""
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query

from jean_cours.api.auto_sync import sync_before_request
from jean_cours.api.schemas import SeasonDashboard, WeekDashboard
from jean_cours.stats.dashboard import season_dashboard, week_dashboard

app = FastAPI(
    title="Jean Cours API",
    description="Running stats from Garmin, ready to display: every metric computed, judged and formatted.",
    version="2.0.0",
)

DASHBOARD = "Dashboard"


@app.get("/dashboard/week", tags=[DASHBOARD], response_model=WeekDashboard,
         dependencies=[Depends(sync_before_request)],
         summary="Week page: every metric with its alert level, ready to display",
         description="Running types only. Alerts read the whole history before the week. "
                     "Without a stored HR threshold, tss, tsb, ramp, drop and mono are null.")
def dashboard_week(
    monday: Annotated[date, Query(description="Monday of the week, YYYY-MM-DD.", examples=["2027-03-08"])],
):
    if monday.weekday() != 0:
        raise HTTPException(status_code=422, detail="'monday' must be a Monday.")
    return week_dashboard(monday)


@app.get("/dashboard/season", tags=[DASHBOARD], response_model=SeasonDashboard,
         dependencies=[Depends(sync_before_request)],
         summary="Season page: every metric, one value per week, ready to display",
         description="Running types only. Both bounds are widened to whole ISO weeks. "
                     "Without a stored HR threshold, tss, tsb, ramp, drop and mono are null.")
def dashboard_season(
    start: Annotated[date, Query(alias="from", description="First day of the season.")],
    end: Annotated[date, Query(alias="to", description="Last day of the season.")],
):
    if start > end:
        raise HTTPException(status_code=422, detail="'from' must be on or before 'to'.")
    return season_dashboard(start, end)
