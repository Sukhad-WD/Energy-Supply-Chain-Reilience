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


def route_penalty(supplier, affected_route):
    """
    Return 40 when the disrupted corridor is one that the supplier's oil
    has to pass through, otherwise 0.
    """

    affected = normalize_corridor(affected_route)

    # Nothing is known to be disrupted, so nobody is penalised.
    if not affected or affected == "unknown":
        return 0

    passes_through = {
        normalize_corridor(corridor)
        for corridor in supplier.get("passes_through", [])
    }

    if affected in passes_through:
        return 40

    # Older rule, kept as a fallback: the supplier's own named route.
    if affected in supplier.get("route", "").lower():
        return 40

    return 0


# How many points a supplier loses when the corridor it depends on has the
# highest possible risk (100). A corridor at risk 80 costs 80 * 0.5 = 40 points.
LIVE_RISK_WEIGHT = 0.5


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
