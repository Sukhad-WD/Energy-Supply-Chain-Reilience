from utils.scoring import (
    LIVE_RISK_WEIGHT,
    live_corridor_risk,
    route_penalty,
    volume_score,
)


def calculate_score(supplier, impact):
    """
    Higher score = better supplier for the current situation.

    Nearest : fewer delivery days lose fewer points.
    Safest  : a lower built-in supplier risk loses fewer points, and so does
              not depending on corridors that the latest news says are risky.
    """

    score = 100

    score -= supplier["cost_per_barrel"] * 0.3

    score -= supplier["delivery_days"] * 2

    score -= supplier["risk"] * 0.5

    corridor_risks = impact.get("corridor_risks")

    if corridor_risks:
        # Current situation from the news: the riskier the corridors this
        # supplier depends on are right now, the more points it loses.
        score -= (
            live_corridor_risk(supplier, corridor_risks)
            * LIVE_RISK_WEIGHT
        )
    else:
        # No per-corridor risks available: fall back to the single
        # most affected route.
        score -= route_penalty(
            supplier,
            impact["affected_route"]
        )

    score += volume_score(
        impact["required_volume"],
        supplier["available_volume"]
    )

    return round(score,2)


def rank_suppliers(suppliers, impact):

    corridor_risks = impact.get("corridor_risks")

    for supplier in suppliers:

        supplier["score"] = calculate_score(
            supplier,
            impact
        )

        if corridor_risks:
            supplier["live_corridor_risk"] = live_corridor_risk(
                supplier,
                corridor_risks
            )

    suppliers.sort(
        key=lambda x:x["score"],
        reverse=True
    )

    return suppliers
