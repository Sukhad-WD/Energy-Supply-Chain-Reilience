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


def volume_score(volume_needed, supplier_volume):

    if supplier_volume >= volume_needed:
        return 20

    return supplier_volume / volume_needed * 20
