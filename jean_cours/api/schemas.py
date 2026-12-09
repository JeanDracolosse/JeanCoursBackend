"""Response models. They define the Swagger schemas at /docs."""
from datetime import date as date_type
from typing import Any, Literal

from pydantic import BaseModel, Field

Number = int | float

WEEKLY = "One value per week, aligned with /index. Weeks without runs are 0."


class DistanceWeeks(BaseModel):
    distance: list[Number] = Field(description=f"Distance in meters. {WEEKLY}")
    elevationGain: list[Number] = Field(description=f"Elevation gain in meters. {WEEKLY}")
    elevationLoss: list[Number] = Field(description=f"Elevation loss in meters. {WEEKLY}")
    kilometerEffort: list[Number] = Field(description=f"Distance + 10 × elevation gain, in meters. {WEEKLY}")
    fullKilometerEffort: list[Number] = Field(
        description=f"Distance + 10 × elevation gain + 3 × elevation loss, in meters. {WEEKLY}")


def _zone(kind: str, zone: int):
    return Field(description=f"Seconds in {kind} zone {zone}. {WEEKLY}")


class HrTimeInZoneWeeks(BaseModel):
    hrTimeInZone_1: list[Number] = _zone("heart rate", 1)
    hrTimeInZone_2: list[Number] = _zone("heart rate", 2)
    hrTimeInZone_3: list[Number] = _zone("heart rate", 3)
    hrTimeInZone_4: list[Number] = _zone("heart rate", 4)
    hrTimeInZone_5: list[Number] = _zone("heart rate", 5)


class PowerTimeInZoneWeeks(BaseModel):
    powerTimeInZone_1: list[Number] = _zone("power", 1)
    powerTimeInZone_2: list[Number] = _zone("power", 2)
    powerTimeInZone_3: list[Number] = _zone("power", 3)
    powerTimeInZone_4: list[Number] = _zone("power", 4)
    powerTimeInZone_5: list[Number] = _zone("power", 5)


WeeklyMetrics = dict[str, list[Number | None]]
ActivityMetrics = dict[str, list[Any]]


TSS = ("hrTSS: Banister TRIMP from duration and averageHR, scaled so 1 hour at LTHR = 100. "
       "Thresholds come from the thresholds collection, by date.")
LOAD = ("CTL and ATL are exponential averages of daily TSS over 42 and 7 days. TSB = previous day's CTL - ATL. "
        "Computed from the first run in history, so the first ~6 weeks of history underestimate CTL.")


class TrainingLoadWeeks(BaseModel):
    tss: list[Number | None] = Field(description=f"Sum of the week's hrTSS. {TSS} {WEEKLY}")
    ctl: list[Number | None] = Field(description=f"Fitness on the week's last day (up to today). {LOAD}")
    atl: list[Number | None] = Field(description=f"Fatigue on the week's last day (up to today). {LOAD}")
    tsb: list[Number | None] = Field(description=f"Form on the week's last day (up to today). {LOAD}")


class TrainingLoadDays(BaseModel):
    date: list[date_type] = Field(description="Every day from the Monday of the first week to the last day of the range, up to today.")
    tss: list[Number] = Field(description=f"Sum of the day's hrTSS. {TSS}")
    ctl: list[Number] = Field(description=f"Fitness. {LOAD}")
    atl: list[Number] = Field(description=f"Fatigue. {LOAD}")
    tsb: list[Number] = Field(description=f"Form. {LOAD}")


class WeekType(BaseModel):
    date: str = Field(description="Monday of the week, YYYY-MM-DD.", examples=["2025-11-10"])
    label: str = Field(examples=["Récupération"])


class ErrorDetail(BaseModel):
    detail: str


Level = Literal["ok", "orange", "red"]
DISPLAY = "Text ready to display, fr-FR (e.g. \"1 h 12\", \"5:18 /km\", \"+33 %\", \"2 100 m\"). null when value is null."
UNITS = ("Units by metric: hours, long and zones in hours; dplus in m; distance in km; tss, tsb and CTL in points; "
         "ramp in CTL points; streak, drop and light in weeks; rest in days; mono a ratio; vfc in ms; "
         "pace in s/km; hr in bpm; rpe out of 10. Peak alerts (hours, dplus, long) as a card value: % change.")


class ThresholdLine(BaseModel):
    value: Number = Field(description="Where to draw the line, in the unit of the series.")
    display: str = Field(description="Label of the line, e.g. \"+20 %\", \"−25\", \"3 sem.\".")
    level: Level = Field(description="Level reached past this line.")


class Reference(BaseModel):
    value: Number | None = Field(description="Dotted line of the graph, in the unit of the series. null when none.")
    display: str | None = Field(description="The reference value as text.")
    label: str | None = Field(description="Short label of the line: \"moy.\" (4-week average), \"max\" (4-week max), "
                                          "\"lun.\" (CTL at the end of the week before).")


class SeriesPart(BaseModel):
    value: Number = Field(description="Hours in this heart-rate zone.")
    display: str


class SeriesPoint(BaseModel):
    x: date_type = Field(description="Day (/dashboard/week daily series) or Monday of the week.")
    value: Number | None = Field(description="null for a day without a run, a day still to come, or no data.")
    display: str | None = Field(description=DISPLAY)
    level: Level | None = Field(description="Alerts only: the level of this point.")
    parts: list[SeriesPart] | None = Field(default=None, description="zones only: Z1 to Z5, stacked.")


class Metric(BaseModel):
    id: str = Field(description="hours, dplus, long, streak, distance, tss, tsb, ramp, drop, vfc, light, mono, rest, "
                                "zones, pace, hr or rpe.", examples=["vfc"])
    group: str = Field(description="Charge, Fatigue, Semaine or Intensité.")
    label: str = Field(examples=["VFC"])
    subtitle: str | None = Field(description="What the value is compared with, e.g. \"vs moy. 4 sem.\".")
    value: Number | None = Field(description=f"Value of the card. {UNITS}")
    display: str | None = Field(description=DISPLAY)
    level: Level | None = Field(description="ok, orange or red for the 10 alerts and vfc; null otherwise or without data.")
    thresholds: list[ThresholdLine] = Field(description="Alert lines of the graph, in the unit of the series.")
    reference: Reference
    series: list[SeriesPoint]


class Total(BaseModel):
    value: Number
    display: str


class WeekTotals(BaseModel):
    hours: Total = Field(description="Hours run in the week.")
    dplus: Total = Field(description="Elevation gain of the week, in m.")


class WeekDashboard(BaseModel):
    monday: date_type
    days: list[date_type] = Field(description="The 7 days of the week.")
    status: Literal["ok", "vigilance", "stop"] = Field(description="stop with any red alert, vigilance with any orange.")
    totals: WeekTotals
    metrics: list[Metric] = Field(description="Daily series for day metrics; the 8 weeks up to this one for streak, "
                                              "drop, light, mono and rest (null while the week isn't finished).")


class SeasonDashboard(BaseModel):
    weeks: list[date_type] = Field(description="Monday of every ISO week in the range.")
    hours: list[Total] = Field(description="Hours run, one per week, aligned with weeks.")
    dplus: list[Total] = Field(description="Elevation gain in m, one per week, aligned with weeks.")
    metrics: list[Metric] = Field(description="One point per week. Cards show the last week up to today.")
