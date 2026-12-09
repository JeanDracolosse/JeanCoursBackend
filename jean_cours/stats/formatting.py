"""Display strings, fr-FR. The only place values become text: the front shows them as they are.

Every function returns None for None.
"""
import math

MINUS = "−"
# Thousands separator of fr-FR (narrow no-break space).
THOUSANDS = " "


def round_half_up(value: float, decimals: int = 0) -> float:
    """Rounds .5 up, like JavaScript's Math.round (Python's round goes to even)."""
    scale = 10 ** decimals
    return math.floor(value * scale + 0.5) / scale


def number(value: float | None, decimals: int = 0, sign: bool = False) -> str | None:
    """Formats a number: "2 100", "1,6", "−12"; with sign, "+5" or "+0,5"."""
    if value is None:
        return None
    rounded = round_half_up(value, decimals)
    digits = f"{abs(rounded):,.{decimals}f}".replace(",", THOUSANDS).replace(".", ",")
    if rounded < 0:
        return MINUS + digits
    return ("+" if sign and rounded > 0 else "") + digits


def hours(value: float | None) -> str | None:
    """Hours as "1 h 12", "2 h" or "0 h 48"."""
    if value is None:
        return None
    minutes = int(round_half_up(value * 60))
    rest = minutes % 60
    return f"{minutes // 60} h" + (f" {rest:02d}" if rest else "")


def meters(value: float | None) -> str | None:
    return None if value is None else f"{number(value)} m"


def km(meters_value: float | None) -> str | None:
    return None if meters_value is None else f"{number(meters_value / 1000)} km"


def pace(speed: float | None, unit: bool = True) -> str | None:
    """Pace from a speed in m/s: "5:18 /km", or "5:18" without unit. None for no speed."""
    if not speed:
        return None
    seconds = int(round_half_up(1000 / speed))
    text = f"{seconds // 60}:{seconds % 60:02d}"
    return f"{text} /km" if unit else text


def percent(value: float | None) -> str | None:
    """Signed percent: "+33 %", "−72 %"."""
    return None if value is None else f"{number(value, sign=True)} %"


def weeks(value: float | None) -> str | None:
    return None if value is None else f"{number(value)} sem."


def days(value: float | None) -> str | None:
    return None if value is None else f"{number(value)} j"


def minutes(seconds: float | None) -> str | None:
    return None if seconds is None else f"{number(seconds / 60)} min"


def unit(value: float | None, suffix: str, decimals: int = 0) -> str | None:
    """A number with a unit: "146 bpm", "47 ms"."""
    return None if value is None else f"{number(value, decimals)} {suffix}"
