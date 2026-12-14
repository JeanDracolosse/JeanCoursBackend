from datetime import date

import pytest

from jean_cours.stats.alerts import (
    Thresholds,
    WeekFacts,
    alerts_by_week,
    hrv_level,
    monotony,
    read_thresholds,
    week_status,
)


def week(**overrides) -> WeekFacts:
    facts = dict(
        monday=date(2026, 1, 5),
        hours=7.9,
        elevation=2110,
        longest=2.6,
        ctl=50,
        atl=55,
        ctl_before=50,
        loads7=[100, 0, 80, 50, 0, 120, 60],
        rest_days=2,
        finished=True,
    )
    facts.update(overrides)
    return WeekFacts(**facts)


def history() -> list[WeekFacts]:
    return [week(hours=hours) for hours in [8, 8, 8, 8, 5.5, 7.9, 7.9, 7.9, 7.9]]


def last_alerts(facts: list[WeekFacts]):
    return alerts_by_week(facts)[-1]


def whenAlertsByWeek_thenWeekOf11May2026IsStop():
    # Given
    facts = [
        *history(),
        week(hours=7.9 * 1.45, elevation=2110 * 1.48, longest=2.6 * 1.15, ctl_before=52.4, ctl=58.4, atl=79.4),
    ]

    # When
    alerts = last_alerts(facts).alerts
    by_id = last_alerts(facts).by_id()

    # Then
    assert by_id["hours"].level == "red"
    assert by_id["hours"].value == pytest.approx(45)
    assert by_id["dplus"].level == "red"
    assert by_id["dplus"].value == pytest.approx(48)
    assert by_id["ramp"].level == "orange"
    assert by_id["ramp"].value == pytest.approx(6)
    assert all(a.level == "ok" for a in alerts if a.id not in ("hours", "dplus", "ramp"))
    assert week_status([a.level for a in alerts]) == "stop"


def whenAlertsByWeek_thenWeekOf16February2026HasNoAlert():
    # Given
    facts = [
        *history(),
        week(hours=7.9 * 1.06, elevation=2110 * 1.12, longest=2.6 * 0.9, ctl_before=50, ctl=51.8, atl=59.8,
             rest_days=3),
    ]

    # When
    alerts = last_alerts(facts).alerts

    # Then
    assert [a for a in alerts if a.level != "ok"] == []
    assert week_status([a.level for a in alerts]) == "ok"


def whenAlertsByWeek_thenBigWeekRaisesHoursOrangeRampOrangeAndDplusRed():
    # Given
    facts = [
        *history(),
        week(hours=7.9 * 1.3, elevation=2110 * 1.48, ctl_before=52.4, ctl=58.4, atl=79.4),
    ]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    assert by_id["hours"].level == "orange"
    assert by_id["ramp"].level == "orange"
    assert by_id["dplus"].level == "red"


def whenAlertsByWeek_thenPeakAlertsSleepUnder3HoursOfAverage():
    # Given
    facts = [
        *[week(hours=2, longest=1) for _ in range(5)],
        week(hours=4, elevation=4000, longest=2),
    ]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    for id in ("hours", "dplus", "long"):
        assert by_id[id].level == "ok"
        assert by_id[id].asleep is True
    assert by_id["hours"].value == pytest.approx(100)


def whenAlertsByWeek_thenPeakAlertsKeepTheirAmount():
    # Given
    facts = [*history(), week(hours=11.5, elevation=3120, longest=3)]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    assert [by_id["hours"].amount, by_id["dplus"].amount, by_id["long"].amount] == [11.5, 3120, 3]
    assert by_id["tsb"].amount is None


def whenAlertsByWeek_thenPeakAlertsKeepTheirReference():
    # Given
    facts = [*history(), week(hours=11.5, elevation=3120, longest=3)]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    assert by_id["hours"].reference == pytest.approx(7.9)
    assert by_id["long"].reference == pytest.approx(2.6)


def whenAlertsByWeek_thenRestDaysUnderMinimumAreOrange():
    # Given
    facts = [*history(), week(rest_days=1)]

    # When
    rest = last_alerts(facts).by_id()["rest"]

    # Then
    assert (rest.value, rest.level) == (1, "orange")


def whenAlertsByWeek_thenFlagsLightWeeksAndCountsSinceTheLast():
    # Given
    facts = history()

    # When
    result = alerts_by_week(facts)

    # Then
    assert [entry.light for entry in result] == [False, False, False, False, True, False, False, False, False]
    assert result[8].by_id()["light"].value == 4


def whenAlertsByWeek_thenTsbUnderOrangeThresholdIsOrange():
    # Given
    facts = [*history(), week(ctl=50, atl=76)]

    # When
    tsb = last_alerts(facts).by_id()["tsb"]

    # Then
    assert tsb.value == -26
    assert tsb.level == "orange"


def whenAlertsByWeek_thenTsbUnderRedThresholdIsRed():
    # Given
    facts = [*history(), week(ctl=50, atl=86)]

    # When
    tsb = last_alerts(facts).by_id()["tsb"]

    # Then
    assert tsb.value == -36
    assert tsb.level == "red"


def whenAlertsByWeek_thenDropIsOrangeAfter3WeeksOfFallingCtl():
    # Given
    facts = [week(ctl=49, ctl_before=50) for _ in range(3)]

    # When
    drop = last_alerts(facts).by_id()["drop"]

    # Then
    assert (drop.value, drop.level) == (3, "orange")


def whenAlertsByWeek_thenDropIsNoneWhenCtlIsNone():
    # Given
    facts = [week(ctl=None) for _ in range(3)]

    # When
    drop = last_alerts(facts).by_id()["drop"]

    # Then
    assert drop.value is None
    assert drop.level == "ok"


def whenAlertsByWeek_thenMonotonyIsOrangeWhenDailyLoadsAreNearlyEqual():
    # Given
    facts = [*history(), week(loads7=[100, 100, 100, 100, 100, 100, 90])]

    # When
    mono = last_alerts(facts).by_id()["mono"]

    # Then
    assert mono.value == pytest.approx(28.17, abs=0.01)
    assert mono.level == "orange"


def whenAlertsByWeek_thenStreakIgnoresAWeekAt12Percent():
    # Given
    facts = [week(hours=hours) for hours in [5, 5, 5, 5, 5.6]]

    # When
    streak = last_alerts(facts).by_id()["streak"]

    # Then
    assert streak.value == 0


def whenAlertsByWeek_thenStreakIsRedAfter3WeeksAbove15Percent():
    # Given
    facts = [week(hours=hours) for hours in [5, 5, 5, 5, 6, 7, 8]]

    # When
    streak = last_alerts(facts).by_id()["streak"]

    # Then
    assert (streak.value, streak.level) == (3, "red")


def whenAlertsByWeek_thenLightGapIsOrange6WeeksAfterTheLastLightWeek():
    # Given
    facts = [*history(), week(hours=7.9), week(hours=7.9)]

    # When
    light = last_alerts(facts).by_id()["light"]

    # Then
    assert (light.value, light.level) == (6, "orange")


def whenAlertsByWeek_thenLightGapIsOrangeWithNoLightWeekAmong6JudgedWeeks():
    # Given
    facts = [week(hours=7.9) for _ in range(10)]

    # When
    light = last_alerts(facts).by_id()["light"]

    # Then
    assert (light.value, light.level) == (6, "orange")


def whenAlertsByWeek_thenLightGapIsUnknownBefore6JudgedWeeks():
    # Given
    facts = [week(hours=7.9) for _ in range(9)]

    # When
    light = last_alerts(facts).by_id()["light"]

    # Then
    assert light.value is None
    assert light.level == "ok"


def whenReadThresholds_thenMissingEmptyOrInvalidVariableKeepsDefault():
    # Given
    env = {"TSB_RED_BELOW": "-40", "ALERT_PEAK_ORANGE": "", "MONOTONY_ORANGE": "abc"}

    # When
    thresholds = read_thresholds(env)

    # Then
    assert thresholds == Thresholds(tsb_red_below=-40)


def whenHrvLevel_thenNoneWithoutDocument():
    # Given
    hrv = None

    # When
    level = hrv_level(hrv)

    # Then
    assert level is None


def whenHrvLevel_thenRedWhenStatusIsLow():
    # Given
    hrv = {"weeklyAvg": 60, "baselineLow": 50, "status": "LOW"}

    # When
    level = hrv_level(hrv)

    # Then
    assert level == "red"


def whenHrvLevel_thenOrangeWhenAverageIsUnderBaselineLow():
    # Given
    hrv = {"weeklyAvg": 45, "baselineLow": 50, "status": "UNBALANCED"}

    # When
    level = hrv_level(hrv)

    # Then
    assert level == "orange"


def whenHrvLevel_thenOkWhenAverageIsInRange():
    # Given
    hrv = {"weeklyAvg": 55, "baselineLow": 50, "status": "BALANCED"}

    # When
    level = hrv_level(hrv)

    # Then
    assert level == "ok"


def whenWeekStatus_thenStopWithAnyRed():
    # Given
    levels = ["ok", "orange", "red"]

    # When
    status = week_status(levels)

    # Then
    assert status == "stop"


def whenWeekStatus_thenVigilanceWithAnyOrangeAndNoRed():
    # Given
    levels = ["ok", "orange"]

    # When
    status = week_status(levels)

    # Then
    assert status == "vigilance"


def whenWeekStatus_thenOkWhenAllOkOrNone():
    # Given
    levels = ["ok", None, "ok"]

    # When
    status = week_status(levels)

    # Then
    assert status == "ok"


def whenMonotony_thenNoneUnder7Days():
    # Given
    loads = [100, 50, 80, 20, 60, 10]

    # When
    value = monotony(loads)

    # Then
    assert value is None


def whenMonotony_thenNoneWhenAllDaysAreEqual():
    # Given
    loads = [50] * 7

    # When
    value = monotony(loads)

    # Then
    assert value is None
