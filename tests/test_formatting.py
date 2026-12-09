import pytest

from jean_cours.stats import formatting

NNBSP = " "


@pytest.mark.parametrize("value, decimals, sign, expected", [
    (2100, 0, False, f"2{NNBSP}100"),
    (1.64, 1, False, "1,6"),
    (-12.4, 0, False, "−12"),
    (5, 0, True, "+5"),
    (0.45, 1, True, "+0,5"),
    (0, 0, True, "0"),
    (2.5, 0, False, "3"),
])
def whenNumber_thenFormatsLikeFrenchLocale(value, decimals, sign, expected):
    # Given
    # When
    text = formatting.number(value, decimals, sign)

    # Then
    assert text == expected


@pytest.mark.parametrize("value, expected", [(1.2, "1 h 12"), (2, "2 h"), (0.8, "0 h 48"), (0, "0 h")])
def whenHours_thenWritesHoursAndMinutes(value, expected):
    # Given
    # When
    text = formatting.hours(value)

    # Then
    assert text == expected


def whenPace_thenConvertsSpeedToMinutesPerKilometer():
    # Given
    speed = 1000 / 318

    # When
    with_unit, without_unit, no_speed = formatting.pace(speed), formatting.pace(speed, unit=False), formatting.pace(0)

    # Then
    assert (with_unit, without_unit, no_speed) == ("5:18 /km", "5:18", None)


def whenUnitFormatters_thenAppendTheirUnit():
    # Given
    # When
    texts = [formatting.meters(2100), formatting.km(22400), formatting.percent(33.2), formatting.percent(-72),
             formatting.weeks(3), formatting.days(2), formatting.minutes(4320), formatting.unit(146.4, "bpm")]

    # Then
    assert texts == [f"2{NNBSP}100 m", "22 km", "+33 %", "−72 %", "3 sem.", "2 j", "72 min", "146 bpm"]


def whenFormatterGetsNone_thenReturnsNone():
    # Given
    # When
    texts = [formatting.number(None), formatting.hours(None), formatting.meters(None), formatting.km(None),
             formatting.pace(None), formatting.percent(None), formatting.weeks(None), formatting.days(None),
             formatting.minutes(None), formatting.unit(None, "ms")]

    # Then
    assert texts == [None] * 10
