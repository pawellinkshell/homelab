"""Split engine of the receipts page (HOM-1282): integer shares in minor units (grosze), stdlib only.

Every split gives each non-payer the floor of their exact share and the payer the rest, so the
shares always add up to the total and rounding never costs anyone but the payer. With two people
and item choices this is the old formula of paragony.podzial():
partner = floor((2k + w) * total / (2 * items)), the payer keeps the remainder.
"""
from math import lcm


class SplitError(ValueError):
    """Data that cannot be split or must not be sent."""


def split_by_weights(total, weights, payer):
    """{person: share}: non-payers get floor(total * weight / sum of weights), the payer the rest."""
    if total <= 0:
        raise SplitError("total must be positive")
    if payer not in weights:
        raise SplitError("payer is not a participant")
    if any(w < 0 for w in weights.values()):
        raise SplitError("negative weight")
    base = sum(weights.values())
    if base <= 0:
        raise SplitError("nothing to split by")
    shares = {p: total * w // base for p, w in weights.items() if p != payer}
    shares[payer] = total - sum(shares.values())
    return shares


def split_items(total, items, people, payer):
    """Split `total` by items: each item is (amount, sharers), its amount shared evenly among its
    sharers; the total (what was paid) may differ from the sum of items (discounts, reading gaps)
    and is spread in proportion. Weights stay integers: an item counts amount * L / len(sharers),
    L = lcm of the group sizes."""
    people = list(people)
    if len(set(people)) != len(people):
        raise SplitError("duplicate participant")
    groups = [tuple(s) for _, s in items]
    if any(not s or set(s) - set(people) or len(set(s)) != len(s) for s in groups):
        raise SplitError("item shared by an unknown, duplicate or empty set of participants")
    mult = lcm(*(len(s) for s in groups))
    weights = dict.fromkeys(people, 0)
    for amount, sharers in items:
        for p in sharers:
            weights[p] += amount * (mult // len(sharers))
    return split_by_weights(total, weights, payer)


def split_by_amount(total, amounts, payer):
    """Fixed amounts for some people, the payer covers the rest (x for them, u = total - x for the payer)."""
    if total <= 0:
        raise SplitError("total must be positive")
    if payer in amounts:
        raise SplitError("the payer's amount is the remainder, not an input")
    if any(a < 0 for a in amounts.values()):
        raise SplitError("negative amount")
    rest = total - sum(amounts.values())
    if rest < 0:
        raise SplitError("amounts exceed the total")
    return {**amounts, payer: rest}


def check_expense(expense, participant_ids):
    """Key guard before an expense goes to Spliit: BY_AMOUNT shares keyed by known, distinct
    participants, none negative, adding up to the amount, paid by a participant."""
    ids = set(participant_ids)
    amount = expense.get("amount")
    if not isinstance(amount, int) or amount <= 0:
        raise SplitError("amount must be a positive integer")
    if expense.get("paidBy") not in ids:
        raise SplitError("paidBy is not a participant of the group")
    if expense.get("splitMode") != "BY_AMOUNT":
        raise SplitError("split mode must be BY_AMOUNT")
    keys = [s.get("participant") for s in expense.get("paidFor") or []]
    if not keys or len(set(keys)) != len(keys) or set(keys) - ids:
        raise SplitError("paidFor names an unknown or repeated participant")
    shares = [s.get("shares") for s in expense["paidFor"]]
    if any(not isinstance(s, int) or s < 0 for s in shares):
        raise SplitError("share must be a non-negative integer")
    if sum(shares) != amount:
        raise SplitError("shares do not add up to the amount")
    return expense
