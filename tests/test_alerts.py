from datetime import date, datetime

import pytest

from jean_cours.stats.alerts import (
    SessionCheck,
    Thresholds,
    WeekFacts,
    alerts_by_week,
    check_sessions,
    hrv_level,
    monotony,
    read_thresholds,
    week_status,
    worst_session,
)


def week(**overrides) -> WeekFacts:
    facts = dict(
        monday=date(2026, 1, 5),
        hours=7.9,
        elevation=2110,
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
        week(hours=7.9 * 1.45, elevation=2110 * 1.48, ctl_before=52.4, ctl=58.4, atl=79.4),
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
        week(hours=7.9 * 1.06, elevation=2110 * 1.12, ctl_before=50, ctl=51.8, atl=59.8,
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
        *[week(hours=2) for _ in range(5)],
        week(hours=4, elevation=4000),
    ]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    for id in ("hours", "dplus"):
        assert by_id[id].level == "ok"
        assert by_id[id].asleep is True
    assert by_id["hours"].value == pytest.approx(100)


def whenAlertsByWeek_thenPeakAlertsKeepTheirAmount():
    # Given
    facts = [*history(), week(hours=11.5, elevation=3120)]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    assert [by_id["hours"].amount, by_id["dplus"].amount] == [11.5, 3120]
    assert by_id["tsb"].amount is None


def whenAlertsByWeek_thenPeakAlertsKeepTheirReference():
    # Given
    facts = [*history(), week(hours=11.5, elevation=3120)]

    # When
    by_id = last_alerts(facts).by_id()

    # Then
    assert by_id["hours"].reference == pytest.approx(7.9)


def whenAlertsByWeek_thenLongIsTheWorstRunOfTheWeek():
    # Given
    worst = SessionCheck(start=datetime(2026, 5, 4, 8), hours=5, reference=4.25,
                         reference_start=datetime(2026, 4, 13, 9), change=17.6, level="orange")
    facts = [*history(), week(session=worst)]

    # When
    long = last_alerts(facts).by_id()["long"]

    # Then
    assert (long.value, long.level, long.amount, long.reference) == (17.6, "orange", 5, 4.25)
    assert long.reference_day == date(2026, 4, 13)
    assert long.asleep is False


def whenAlertsByWeek_thenLongIsNoneWithoutRuns():
    # Given
    facts = [*history(), week(session=None)]

    # When
    long = last_alerts(facts).by_id()["long"]

    # Then
    assert (long.value, long.level) == (None, "ok")


def run(day: int, hour: int, hours: float, month: int = 4) -> tuple[datetime, float]:
    return datetime(2026, month, day, hour), hours


def whenCheckSessions_thenComparesWithTheLongestOf30DaysBefore():
    # Given
    runs = [run(1, 8, 3), run(10, 8, 4), run(20, 8, 4.6)]

    # When
    checks = check_sessions(runs, Thresholds())

    # Then
    last = checks[-1]
    assert (last.reference, last.reference_start) == (4, datetime(2026, 4, 10, 8))
    assert last.change == pytest.approx(15)
    assert last.level == "orange"


def whenCheckSessions_thenSecondRunOfADayIsComparedWithTheFirst():
    # Given
    runs = [run(1, 18, 2), run(1, 8, 1)]

    # When
    checks = check_sessions(runs, Thresholds())

    # Then
    assert [(check.hours, check.reference, check.level) for check in checks] == [(1, None, "ok"), (2, 1, "red")]


def whenCheckSessions_thenRunOutsideTheWindowIsNotAReference():
    # Given
    runs = [run(1, 8, 6), run(2, 8, 2, month=5), run(1, 8, 2.1, month=5)]

    # When
    checks = check_sessions(runs, Thresholds())

    # Then
    may_1, may_2 = checks[1], checks[2]
    assert may_1.reference == 6
    assert (may_2.reference, may_2.level) == (2.1, "ok")


@pytest.mark.parametrize("hours, level", [(2.19, "ok"), (2.21, "orange"), (2.59, "orange"), (2.61, "red")])
def whenCheckSessions_thenOrangeAbove10AndRedAbove30Percent(hours, level):
    # Given
    runs = [run(1, 8, 2), run(2, 8, hours)]

    # When
    checks = check_sessions(runs, Thresholds())

    # Then
    assert checks[-1].level == level


def whenCheckSessions_thenNoReferenceIsOk():
    # Given
    runs = [run(1, 8, 5)]

    # When
    checks = check_sessions(runs, Thresholds())

    # Then
    assert (checks[0].reference, checks[0].change, checks[0].level) == (None, None, "ok")


def whenWorstSession_thenWorstLevelWins():
    # Given
    checks = check_sessions([run(1, 8, 2), run(2, 8, 2.5), run(3, 8, 4)], Thresholds())

    # When
    worst = worst_session(checks)

    # Then
    assert (worst.hours, worst.level) == (4, "red")


def whenWorstSession_thenNoneWithoutRuns():
    # Given
    checks = []

    # When
    worst = worst_session(checks)

    # Then
    assert worst is None


def whenReadThresholds_thenReadsSessionVariables():
    # Given
    env = {"ALERT_SESSION_ORANGE": "0.15", "ALERT_SESSION_RED": "0.4", "ALERT_SESSION_WINDOW_DAYS": "28"}

    # When
    thresholds = read_thresholds(env)

    # Then
    assert (thresholds.session_orange, thresholds.session_red, thresholds.session_window_days) == (0.15, 0.4, 28)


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
