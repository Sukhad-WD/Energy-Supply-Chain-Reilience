from utils.scoring import (
    CLOSED_RISK_THRESHOLD,
    corridor_penalty,
    live_corridor_risk,
    volume_score,
)


def current_corridor_risks(impact):
    """
    Return {corridor: current risk 0-100} for the ranking.

    Best case: the news analysis (Agent 1) gave a risk for every corridor.
    Otherwise only the single most affected route is known: use the overall
    risk score of the scenario for it, and if even that is missing, assume the
    worst (the route counts as closed).
    """

    corridor_risks = impact.get("corridor_risks")

    if corridor_risks:
        return corridor_risks

    route = impact.get("affected_route")

    if route:
        return {route: impact.get("risk_score", CLOSED_RISK_THRESHOLD)}

    return {}


def calculate_score(supplier, impact):
    """
    Higher score = better supplier for the current situation.

    Nearest : fewer delivery days lose fewer points.
    Safest  : a lower built-in supplier risk loses fewer points, and so does
              not depending on corridors that the latest news says are risky.
              A corridor that counts as closed costs the most.
    """

    score = 100

    score -= supplier["cost_per_barrel"] * 0.3

    score -= supplier["delivery_days"] * 2

    score -= supplier["risk"] * 0.5

    score -= corridor_penalty(
        live_corridor_risk(
            supplier,
            current_corridor_risks(impact)
        )
    )

    score += volume_score(
        impact["required_volume"],
        supplier["available_volume"]
    )

    return round(score,2)


def rank_suppliers(suppliers, impact):

    corridor_risks = current_corridor_risks(impact)

    for supplier in suppliers:

        supplier["score"] = calculate_score(
            supplier,
            impact
        )

        supplier["live_corridor_risk"] = live_corridor_risk(
            supplier,
            corridor_risks
        )

    suppliers.sort(
        key=lambda x:x["score"],
        reverse=True
    )

    return suppliers
