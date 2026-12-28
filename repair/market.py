"""One simultaneous round: identical charging slots, unit demand, virtual points.

The allocator only sees submitted bids and public priority/arrival data.
Private values enter the observer's welfare calculation after awards are final.
Quasilinear utility / truthfulness applies to this static VCG model only.
"""
from __future__ import annotations

import math

POLICIES = ("fifo", "priority", "vcg")
TEAMS = tuple(f"team_{i}" for i in range(1, 5))


def points(value):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or not 0 <= value <= 10_000):
        raise ValueError("Points must be finite and between 0 and 10,000")
    if abs(value - round(value, 3)) > 1e-9:
        raise ValueError("Virtual points allow at most three decimal places")
    return round(float(value), 3)


def clear_bids(offers, slots, policy):
    """Allocate using public reports; equal arrival ticks keep inbox order."""
    if type(slots) is not int or not 0 <= slots <= 4 or policy not in POLICIES:
        raise ValueError("Expected 0–4 available slots and fifo, priority or vcg")
    if not isinstance(offers, list) or len(offers) > 4:
        raise ValueError("Use at most four repair teams")

    rows, seen = [], set()
    for index, offer in enumerate(offers):
        if not isinstance(offer, dict) or set(offer) - {"team", "bid", "priority", "arrived"}:
            raise ValueError("Only public bid, priority and arrival may enter clearing")
        team = offer.get("team")
        if team not in TEAMS or team in seen:
            raise ValueError("Each participating team must appear once")
        seen.add(team)
        rows.append(dict(team=team, bid=points(offer.get("bid")),
                         priority=points(offer.get("priority", 0)),
                         arrived=points(offer.get("arrived", index))))

    ranking = {
        "fifo": lambda r: r["arrived"],
        "priority": lambda r: (-r["priority"], r["arrived"]),
        "vcg": lambda r: (-r["bid"], r["team"]),  # deterministic, bid-independent tie rule
    }
    ordered = sorted(rows, key=ranking[policy])
    winners = ordered[:slots]
    winning_ids = {r["team"] for r in winners}
    for row in ordered:
        won = row["team"] in winning_ids
        payment = 0
        if won and policy == "vcg":
            # Clarke pivot: optimal others without i minus others under this award.
            alternatives = sorted((r["bid"] for r in rows if r is not row), reverse=True)
            others_with = sum(r["bid"] for r in winners if r is not row)
            payment = max(0.0, sum(alternatives[:slots]) - others_with)
        row.update(won=won, payment=round(payment, 6))
    return dict(policy=policy, slots=slots, rows=ordered,
                winners=[r["team"] for r in winners],
                waiting=[r["team"] for r in ordered[slots:]],
                reported_welfare=sum(r["bid"] for r in winners),
                total_payment=round(sum(r["payment"] for r in ordered), 6))


def score_round(result, private_values):
    """Observer only: annotate a completed allocation without modifying its ledger."""
    rows = []
    for row in result["rows"]:
        value = points(private_values[row["team"]])
        utility = (value if row["won"] else 0) - row["payment"]
        rows.append(dict(row, value=value, utility=round(utility, 6)))
    return dict(result, rows=rows, welfare=sum(r["value"] for r in rows if r["won"]))


def allocate(entries, slots, policy):
    """Single-round teaching interface: separate truth from reports before clearing."""
    if not isinstance(entries, list) or len(entries) > 4:
        raise ValueError("Use at most four repair teams")
    offers, values = [], {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) - {"team", "value", "bid", "priority", "arrived"}:
            raise ValueError("Invalid market entry")
        team = entry.get("team")
        if team not in TEAMS:
            raise ValueError("Unknown team")
        values[team] = points(entry.get("value"))
        offers.append(dict(team=team, bid=entry.get("bid", values[team]),
                           priority=entry.get("priority", 0), arrived=entry.get("arrived", index)))
    return score_round(clear_bids(offers, slots, policy), values)


def charge_value(body, catalog, tick, config):
    """Team-local marginal value proxy: energy deficit plus urgency of feasible skills."""
    priority = max((m["task"]["priority"] for m in catalog.values()
                    if m["close_tick"] >= tick and m["task"]["skill"] in body["skills"]), default=0)
    deficit = max(0, config.energy_capacity - body["battery"])
    return round(100 * deficit / config.energy_capacity + 2 * priority, 3), priority

