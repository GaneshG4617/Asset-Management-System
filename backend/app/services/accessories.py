"""Issued and returned accessories.

charger, bag, and mouse are the only names the assignment and return screens use.
None means the checklist was not recorded. An object, including an empty one, is an
explicit checklist and is never rewritten later.
"""

from __future__ import annotations

ACCESSORY_ORDER = ("charger", "bag", "mouse")
ACCESSORY_LABELS = {"charger": "Charger", "bag": "Bag", "mouse": "Mouse"}
CHECKLIST_REQUIRED = (
    "This assignment recorded an accessory checklist. Record what was returned before closing it."
)


class AccessoryError(ValueError):
    pass


def normalize_accessories(value: dict | None) -> dict[str, bool] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise AccessoryError("Accessories must be an object of charger, bag, and mouse.")
    cleaned: dict[str, bool] = {}
    for raw_key, flag in value.items():
        name = str(raw_key).strip().casefold()
        if name not in ACCESSORY_LABELS:
            raise AccessoryError("Unknown accessory. Use charger, bag, or mouse.")
        if not isinstance(flag, bool):
            raise AccessoryError(f"{ACCESSORY_LABELS[name]} must be true or false.")
        cleaned[name] = flag
    return {name: cleaned[name] for name in ACCESSORY_ORDER if name in cleaned}


def accessory_labels(names: list[str]) -> str:
    return ", ".join(ACCESSORY_LABELS.get(name, name) for name in names)


def issued_names(accessories: dict | None) -> list[str]:
    if not accessories:
        return []
    return [name for name in ACCESSORY_ORDER if accessories.get(name)]


def compare_accessories(
    issued: dict | None, returned: dict | None
) -> tuple[list[str], list[str]]:
    """Missing and unexpected names. A missing issued checklist is not a discrepancy."""
    if issued is None or returned is None:
        return [], []
    missing = [name for name in ACCESSORY_ORDER if issued.get(name) and not returned.get(name)]
    unexpected = [name for name in ACCESSORY_ORDER if returned.get(name) and not issued.get(name)]
    return missing, unexpected
