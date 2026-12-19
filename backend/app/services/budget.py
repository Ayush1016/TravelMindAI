import json
from typing import Any


def compute_settlements(balances: dict[str, float]) -> list[dict[str, Any]]:
    debtors = [[name, -bal] for name, bal in balances.items() if bal < -0.01]
    creditors = [[name, bal] for name, bal in balances.items() if bal > 0.01]
    debtors.sort(key=lambda x: x[1], reverse=True)
    creditors.sort(key=lambda x: x[1], reverse=True)

    settlements = []
    i, j = 0, 0
    while i < len(debtors) and j < len(creditors):
        d_name, d_amt = debtors[i]
        c_name, c_amt = creditors[j]
        pay = round(min(d_amt, c_amt), 2)
        if pay > 0:
            settlements.append({"from": d_name, "to": c_name, "amount": pay})
        debtors[i][1] = round(d_amt - pay, 2)
        creditors[j][1] = round(c_amt - pay, 2)
        if debtors[i][1] <= 0.01:
            i += 1
        if creditors[j][1] <= 0.01:
            j += 1
    return settlements


def calculate_budget_summary(
    total_budget: float,
    itinerary_costs: list[float],
    expenses: list[dict[str, Any]],
    members: list[dict[str, Any]],
    confirmed_bookings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    planned_total = round(sum(itinerary_costs), 2)
    actual_spent = round(sum(float(e["amount"]) for e in expenses), 2)
    bookings_total = round(sum(float(b["price"]) for b in (confirmed_bookings or [])), 2)
    total_committed = round(actual_spent + bookings_total, 2)
    remaining = round(total_budget - total_committed, 2)
    utilization_pct = round((total_committed / total_budget) * 100, 1) if total_budget > 0 else 0.0

    category_totals: dict[str, float] = {}
    for exp in expenses:
        cat = exp.get("category") or "misc"
        category_totals[cat] = round(category_totals.get(cat, 0.0) + float(exp["amount"]), 2)
    for b in (confirmed_bookings or []):
        cat = b.get("booking_type") or "booking"
        category_totals[cat] = round(category_totals.get(cat, 0.0) + float(b["price"]), 2)

    member_names = [m["name"] for m in members] if members else ["You"]
    weights = {m["name"]: float(m.get("share_weight", 1.0)) for m in members} if members else {"You": 1.0}
    total_weight = sum(weights.values()) or 1.0

    paid_by_person: dict[str, float] = {name: 0.0 for name in member_names}
    owed_by_person: dict[str, float] = {name: 0.0 for name in member_names}

    for exp in expenses:
        amt = float(exp["amount"])
        payer = exp.get("paid_by", "You")
        paid_by_person[payer] = paid_by_person.get(payer, 0.0) + amt

        split_raw = exp.get("split_among", "[]")
        split_list = json.loads(split_raw) if isinstance(split_raw, str) else list(split_raw)
        participants = [p for p in split_list if p in weights] or member_names
        part_weight = sum(weights.get(p, 1.0) for p in participants) or total_weight

        for p in participants:
            share = amt * (weights.get(p, 1.0) / part_weight)
            owed_by_person[p] = owed_by_person.get(p, 0.0) + share

    balances = {
        name: round(paid_by_person.get(name, 0.0) - owed_by_person.get(name, 0.0), 2)
        for name in set(paid_by_person) | set(owed_by_person)
    }
    settlements = compute_settlements(balances)

    recommendations = []
    if planned_total + bookings_total > total_budget:
        recommendations.append(
            f"Committed bookings ({bookings_total:.2f}) + planned activities ({planned_total:.2f}) exceed budget ({total_budget:.2f})."
        )
    if remaining < 0:
        recommendations.append(f"Over budget by {abs(remaining):.2f}. Review top expense categories.")
    elif remaining < total_budget * 0.15 and total_budget > 0:
        recommendations.append("Less than 15% budget buffer remaining; keep a reserve for local transit.")
    else:
        recommendations.append("Budget is healthy with comfortable contingency buffer.")

    return {
        "total_budget": round(total_budget, 2),
        "planned_itinerary_cost": planned_total,
        "confirmed_bookings_cost": bookings_total,
        "actual_spent": actual_spent,
        "total_committed": total_committed,
        "remaining_budget": remaining,
        "utilization_percent": utilization_pct,
        "category_totals": category_totals,
        "group_balances": balances,
        "settlements": settlements,
        "recommendations": recommendations,
    }
