"""Response models. They define the Swagger schemas at /docs."""
from datetime import date as date_type
from typing import Literal

from pydantic import BaseModel, Field

Number = int | float

Level = Literal["ok", "orange", "red"]
DISPLAY = "Text ready to display, fr-FR (e.g. \"1 h 12\", \"5:18 /km\", \"+33 %\", \"2 100 m\"). null when value is null."
UNITS = ("Units by metric: hours, long and zones in hours; dplus in m; distance in km; tss, tsb and CTL in points; "
         "ramp in CTL points; streak, drop and light in weeks; rest in days; mono a ratio; vfc in ms; "
         "pace in s/km; hr in bpm; rpe out of 10. Peak alerts (hours, dplus) as a card value: % change. long: the "
         "week's worst run vs the longest run of the 30 days before it, value in % change, display « 5 h contre 4 h 25 "
         "le 13 avril », week page series = each day's longest run in hours.")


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
