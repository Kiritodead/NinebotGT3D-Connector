"""Identity classification from observed data only.

A name hint can suggest a Ninebot or GT3 family, but it is not evidence of the
GT3D model. The GT3D counts as confirmed only when a model number read from the
device appears in VERIFIED_GT3D_MODEL_IDENTIFIERS. The table ships empty:
entries must come from a documented source tested on a real GT3D, never from
other Ninebot models or from guesses.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VERIFIED_GT3D_MODEL_IDENTIFIERS: frozenset[str] = frozenset()

FAMILY_NINEBOT = "Ninebot/Segway name hint"
FAMILY_GT3 = "GT3 name hint"
FAMILY_NONE = "No Ninebot hint"
CONFIRMED = "Confirmed"
NOT_CONFIRMED = "Not confirmed"

_NINEBOT_HINTS = ("ninebot", "segway")
_GT3_HINTS = ("gt3",)


@dataclass
class Identity:
    family: str
    gt3d: str
    reasons: list[str] = field(default_factory=list)

    @property
    def gt3d_confirmed(self) -> bool:
        return self.gt3d == CONFIRMED


def classify(advertised_name: str, model_number: str | None = None) -> Identity:
    lowered = (advertised_name or "").lower()
    if any(hint in lowered for hint in _NINEBOT_HINTS):
        family = FAMILY_NINEBOT
    elif any(hint in lowered for hint in _GT3_HINTS):
        family = FAMILY_GT3
    else:
        family = FAMILY_NONE

    model = (model_number or "").strip().upper()
    if model and model in VERIFIED_GT3D_MODEL_IDENTIFIERS:
        return Identity(family, CONFIRMED, [f"Model number '{model_number}' matches the verified GT3D table."])

    reasons: list[str] = []
    if not VERIFIED_GT3D_MODEL_IDENTIFIERS:
        reasons.append("No verified GT3D model identifiers are on file, so the GT3D cannot be confirmed.")
    elif model:
        reasons.append(f"Model number '{model_number}' is not in the verified GT3D table.")
    else:
        reasons.append("No model number was read from the device.")
    if family == FAMILY_GT3:
        reasons.append("The GT3 prefix is shared with other models, for example GT3 Pro.")
    if family != FAMILY_NONE:
        reasons.append("The advertised name is not used as evidence of model.")
    return Identity(family, NOT_CONFIRMED, reasons)
