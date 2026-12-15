"""Labels and band arithmetic shared by every score the product shows.

The label is a single constant so the API and UI cannot drift. See docs/CALIBRATION.md.
"""

import math
from collections.abc import Sequence

SCORE_LABEL = "AI-generated practice estimate — not an official IELTS score."


def round_to_half_band(value: float) -> float:
    """Round to the nearest 0.5, with .25 and .75 rounding up (the IELTS averaging convention)."""
    return math.floor(value * 2 + 0.5) / 2


def clamp_band(value: float) -> float:
    return min(max(value, 0.0), 9.0)


def overall_band(criterion_bands: Sequence[float | None]) -> tuple[float | None, str]:
    """Mean of the assessed criteria, rounded to a half band.

    Returns (band, basis) where basis is "4_of_4", "3_of_4", ... "0_of_4". A criterion that
    was not assessed (None) is excluded instead of being invented.
    """
    assessed = [b for b in criterion_bands if b is not None]
    basis = f"{len(assessed)}_of_{len(criterion_bands)}"
    if not assessed:
        return None, basis
    return clamp_band(round_to_half_band(sum(assessed) / len(assessed))), basis
