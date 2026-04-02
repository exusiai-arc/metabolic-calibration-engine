"""BMR formula library — five estimators plus cold-start logic."""

from __future__ import annotations

from statistics import mean


def mifflin_st_jeor(w: float, h: float, a: float, sex: str) -> float:
    """Mifflin-St Jeor (1990). W=kg, H=cm, A=years."""
    base = 10.0 * w + 6.25 * h - 5.0 * a
    return base + 5.0 if sex == "male" else base - 161.0


def liu(w: float, h: float, a: float, sex: str) -> float:
    """Liu (1995) — derived from 223 Chinese adults in Taipei."""
    sex_val = 0.0 if sex == "male" else 1.0
    return 13.88 * w + 4.16 * h - 3.43 * a - 112.40 * sex_val + 54.34


def mao(w: float, h: float, region_ns: int, region_ur: int, sex: str) -> float:
    """Mao De Qian et al. (2020) — 470 Chinese healthy adults.

    Male formula uses weight + region_ns.
    Female formula uses height + region_ur.
    """
    if sex == "male":
        return (2625.201 + 60.003 * w - 707.702 * region_ns) / 4.184
    else:
        return (-7141.710 + 82.444 * h - 1437.918 * region_ur) / 4.184


def katch_mcardle(ffm: float) -> float:
    """Katch-McArdle — requires fat-free mass (kg)."""
    return 370.0 + 21.6 * ffm


def apple_watch_basal(aw_basal: float) -> float:
    """Passthrough — Apple Watch's own BMR estimate."""
    return aw_basal


def cold_start_bmr(
    w: float,
    h: float,
    a: float,
    sex: str,
    region_ns: int,
    region_ur: int = 0,
    delta_pop: float = 0.873,
) -> float:
    """Cold-start BMR: deflated average of Mifflin, Liu, and Mao.

    The 0.873 factor accounts for systematic overestimation of Western
    formulas for Chinese populations.
    """
    f1 = mifflin_st_jeor(w, h, a, sex)
    f2 = liu(w, h, a, sex)
    f3 = mao(w, h, region_ns, region_ur, sex)
    return delta_pop * mean([f1, f2, f3])
