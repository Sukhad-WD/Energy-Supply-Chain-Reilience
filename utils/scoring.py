# The same sea route is spelled in different ways in different parts of the
# project (for example "Hormuz Strait" and "Strait of Hormuz"). This table maps
# the alternative spellings to one standard name before names are compared.
CORRIDOR_ALIASES = {
    "hormuz": "strait of hormuz",
    "hormuz strait": "strait of hormuz",
    "persian gulf": "strait of hormuz",
    "bab al-mandab": "bab el-mandeb",
    "suez": "suez canal",
}


def normalize_corridor(name):
    """Lower-case a corridor name and map known alternative spellings to one name."""

    cleaned = str(name or "").strip().lower()

    return CORRIDOR_ALIASES.get(cleaned, cleaned)


# A corridor with a current risk below CLOSED_RISK_THRESHOLD is still open:
# a supplier that depends on it loses half of that risk in points (risk 40 costs
# 20 points). From CLOSED_RISK_THRESHOLD upwards the corridor counts as closed
# and the supplier loses CLOSED_CORRIDOR_PENALTY points, which is more than any
# other factor, so it drops below every supplier whose way is still open.
LIVE_RISK_WEIGHT = 0.5
CLOSED_RISK_THRESHOLD = 70
CLOSED_CORRIDOR_PENALTY = 100


def corridor_penalty(exposure):
    """Points lost for a given current corridor risk (0 to 100)."""

    if exposure >= CLOSED_RISK_THRESHOLD:
        return CLOSED_CORRIDOR_PENALTY

    return exposure * LIVE_RISK_WEIGHT


def live_corridor_risk(supplier, corridor_risks):
    """
    Return the current risk (0 to 100) of the most dangerous corridor on this
    supplier's way to the buyer.

    corridor_risks looks like {"Strait of Hormuz": 85, "Red Sea": 40} and comes
    from the news analysis (Agent 1). Corridors the supplier does not use are
    ignored, so a Red Sea problem does not hurt a supplier that never goes
    through the Red Sea.
    """

    if not corridor_risks:
        return 0

    current_risk = {}

    for name, score in corridor_risks.items():
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            continue

        key = normalize_corridor(name)

        # Nothing is known to be disrupted for an empty or unknown name.
        if not key or key == "unknown":
            continue

        current_risk[key] = max(score, current_risk.get(key, 0))

    supplier_corridors = list(supplier.get("passes_through", []))
    supplier_corridors.append(supplier.get("route", ""))

    exposure = [
        current_risk[normalize_corridor(corridor)]
        for corridor in supplier_corridors
        if normalize_corridor(corridor) in current_risk
    ]

    return max(exposure, default=0)


def volume_score(volume_needed, supplier_volume):

    if supplier_volume >= volume_needed:
        return 20

    return supplier_volume / volume_needed * 20
