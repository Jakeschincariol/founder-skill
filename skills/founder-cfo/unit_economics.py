#!/usr/bin/env python3
"""Unit economics for founder-cfo. Standard library only, no network.

Takes one JSON file describing the business and prints the numbers a CFO would
check before a single dollar is spent: what one unit earns, the real margin at
the volume you plan, how many units a day you need to break even, what year 1
looks like month by month, and how long it takes to earn the startup money back.

    python3 unit_economics.py founder/numbers.json
    python3 unit_economics.py founder/numbers.json --out founder/cfo.md
    python3 unit_economics.py founder/numbers.json --json
    python3 unit_economics.py founder/numbers.json --price 7.00 --volume 0.8

The input (see example.json in this folder):

    business          name, for the report
    unit              what you sell one of: "cup", "order", "client-month"
    price             price per unit, before tax
    variable          [{label, cost}]  cost of ONE unit: ingredients, packaging,
                      shipping, a per-unit commission. A cost that is a share
                      of the price (card fees, platform commission) can be
                      given as {label, pct} instead, e.g. {"pct": 0.029}, so it
                      moves when the price does.
    fixed_monthly     [{label, cost}]  costs you pay every month whatever you sell:
                      rent, salaries, software, insurance
    startup           [{label, cost}]  one-off spend before you open
    days_per_month    selling days in a month (default 30)
    capacity_per_day  the most units a day you can physically sell (optional)
    plan_per_day      the volume you plan for once you are up and running
    ramp_per_day      12 numbers: units a day in each month of year 1
                      (optional; default = plan_per_day every month)

Every number in the report comes from that file. Nothing is looked up or
guessed. If a field is missing the tool says so instead of filling it in.

--price and --volume run a what-if without editing the file: --price replaces
the price, --volume scales every volume (0.8 = 20 percent fewer sales).
"""

import argparse
import json
import math
import sys


class NumbersError(Exception):
    pass


def _money(v):
    sign = "-" if v < 0 else ""
    return "%s$%s" % (sign, "{:,.2f}".format(abs(v)))


def _whole(v):
    sign = "-" if v < 0 else ""
    return "%s$%s" % (sign, "{:,.0f}".format(abs(round(v))))


def _number(v, what, minimum=0.0, above=False):
    """A number from the input, or a NumbersError that says which field is wrong."""
    if isinstance(v, bool):
        raise NumbersError("%s is not a number: %r" % (what, v))
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise NumbersError("%s is not a number: %r" % (what, v))
    if math.isnan(x) or math.isinf(x):
        raise NumbersError("%s is not a usable number: %r" % (what, v))
    if above and x <= minimum:
        raise NumbersError("%s must be above %g (got %g)" % (what, minimum, x))
    if not above and x < minimum:
        raise NumbersError("%s cannot be below %g (got %g)" % (what, minimum, x))
    return x


def _item_cost(it, field, i, price=None):
    """The cost of one line. A {pct} line is a share of the price (variable costs only)."""
    if not isinstance(it, dict) or ("cost" not in it and "pct" not in it):
        raise NumbersError("%s[%d] needs a 'cost'%s" % (field, i, " or a 'pct'" if price is not None else ""))
    if "cost" in it:
        return _number(it["cost"], "%s[%d].cost" % (field, i))
    if price is None:
        raise NumbersError("%s[%d]: 'pct' only works for variable costs; give a 'cost'" % (field, i))
    pct = _number(it["pct"], "%s[%d].pct" % (field, i))
    if pct >= 1:
        raise NumbersError("%s[%d].pct is a share of the price, e.g. 0.029 for 2.9%% (got %g)" % (field, i, pct))
    return pct * price


def _sum(items, field, price=None):
    if items is not None and not isinstance(items, list):
        raise NumbersError("'%s' must be a list of {label, cost}" % field)
    return sum(_item_cost(it, field, i, price) for i, it in enumerate(items or []))


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise NumbersError("no such file: %s" % path)
    except json.JSONDecodeError as e:
        raise NumbersError("%s is not valid JSON: %s" % (path, e))


def analyse(spec, price=None, volume=1.0):
    """Return a dict of every number in the report. Pure function, easy to test."""
    if not isinstance(spec, dict):
        raise NumbersError("the numbers must be one JSON object, not %s" % type(spec).__name__)
    if "price" not in spec and price is None:
        raise NumbersError("'price' is missing")
    p = _number(price if price is not None else spec["price"], "price", above=True)
    volume = _number(volume, "volume", above=True)
    days = _number(spec.get("days_per_month", 30), "days_per_month", above=True)
    if days > 31:
        raise NumbersError("days_per_month is selling days in one month, at most 31 (got %g)" % days)
    var = _sum(spec.get("variable"), "variable", price=p)
    fixed = _sum(spec.get("fixed_monthly"), "fixed_monthly")
    startup = _sum(spec.get("startup"), "startup")

    if "plan_per_day" not in spec and "ramp_per_day" not in spec:
        raise NumbersError("give 'plan_per_day' or 'ramp_per_day' (12 numbers)")
    plan = _number(spec.get("plan_per_day", 0), "plan_per_day") * volume
    ramp = spec.get("ramp_per_day")
    ramp_given = ramp is not None
    if ramp is None:
        ramp = [plan] * 12
    else:
        if not isinstance(ramp, list) or len(ramp) != 12:
            raise NumbersError("'ramp_per_day' needs 12 numbers, one per month (got %s)" % (
                len(ramp) if isinstance(ramp, list) else repr(ramp)))
        ramp = [_number(v, "ramp_per_day[%d]" % i) * volume for i, v in enumerate(ramp)]
    if not plan:
        plan = ramp[-1]

    def margin_at(per_day):
        units = per_day * days
        if not units:
            return None  # no volume, no margin to speak of
        return (contribution - fixed / units) / p

    contribution = p - var
    contribution_pct = contribution / p
    breakeven_day = math.inf if contribution <= 0 else fixed / (contribution * days)
    margin_at_plan = margin_at(plan)
    margin_month12 = margin_at(ramp[-1])

    months = []
    cumulative = -startup
    payback_month = None
    for m, per_day in enumerate(ramp, start=1):
        units = per_day * days
        revenue = units * p
        variable_cost = units * var
        profit = revenue - variable_cost - fixed
        cumulative += profit
        if payback_month is None and cumulative >= 0:
            payback_month = m
        months.append({"month": m, "per_day": per_day, "units": units, "revenue": revenue,
                       "variable": variable_cost, "fixed": fixed, "profit": profit,
                       "cumulative": cumulative})
    year_profit = sum(m["profit"] for m in months)
    year_revenue = sum(m["revenue"] for m in months)
    # the cash you need: startup plus the deepest hole the monthly losses dig
    lowest = min([-startup] + [m["cumulative"] for m in months])
    cash_needed = -lowest
    # still losing money in month 12: the hole keeps getting deeper after year 1
    cash_still_falling = months[-1]["profit"] < 0

    capacity = spec.get("capacity_per_day")
    if capacity is not None:
        capacity = _number(capacity, "capacity_per_day", above=True)
        capacity = int(capacity) if capacity == int(capacity) else capacity
    flags = []
    if contribution <= 0:
        flags.append("Each unit loses money before rent and salaries: the price is below the variable cost.")
    if capacity is not None and breakeven_day > float(capacity):
        flags.append("Break-even needs %.0f %ss a day but capacity is %s." % (breakeven_day, spec.get("unit", "unit"), capacity))
    if capacity is not None and plan > float(capacity):
        flags.append("The plan (%.0f a day) is above capacity (%s)." % (plan, capacity))
    if year_profit < 0:
        flags.append("Year 1 loses money on operations (%s)." % _whole(year_profit))
    if payback_month is None:
        flags.append("The startup spend is not earned back within year 1.")
    if cash_still_falling:
        flags.append("Month 12 still loses money, so the cash needed is more than %s and still rising."
                     % _whole(cash_needed))
    if ramp_given and plan and max(ramp) < plan:
        flags.append("Year 1 never reaches the plan volume (%.0f a day; the ramp peaks at %.0f), so the margin"
                     " at plan is not reached in year 1." % (plan, max(ramp)))

    return {
        "business": spec.get("business", ""), "unit": spec.get("unit", "unit"),
        "price": p, "variable_per_unit": var, "contribution": contribution,
        "contribution_pct": contribution_pct, "fixed_monthly": fixed, "startup": startup,
        "plan_per_day": plan, "margin_at_plan": margin_at_plan, "margin_month12": margin_month12,
        "month12_per_day": ramp[-1], "breakeven_per_day": breakeven_day,
        "capacity_per_day": capacity, "year1_revenue": year_revenue, "year1_profit": year_profit,
        "year1_after_startup": year_profit - startup, "payback_month": payback_month,
        "cash_needed": cash_needed, "cash_still_falling": cash_still_falling, "months": months, "flags": flags,
        "variable_items": spec.get("variable", []), "fixed_items": spec.get("fixed_monthly", []),
        "startup_items": spec.get("startup", []),
    }


def sensitivity(spec, base_label="Base plan"):
    """The three what-ifs every plan should survive."""
    base = analyse(spec)
    rows = [(base_label, base)]
    rows.append(("Price -10%", analyse(spec, price=base["price"] * 0.9)))
    rows.append(("Volume -20%", analyse(spec, volume=0.8)))
    worse = json.loads(json.dumps(spec))
    for it in worse.get("variable", []):
        if "cost" in it:
            it["cost"] = float(it["cost"]) * 1.15
        else:
            it["pct"] = float(it["pct"]) * 1.15
    rows.append(("Unit costs +15%", analyse(worse)))
    return rows


def _pct(v):
    return "no volume" if v is None else "%.0f%%" % (v * 100)


def report(spec, a, base_label="Base plan"):
    u = a["unit"]
    L = []
    L.append("# Unit economics: %s" % (a["business"] or "your business"))
    L.append("")
    L.append("Every number below comes from the input file. Nothing is looked up or guessed.")
    L.append("")
    L.append("## One %s" % u)
    L.append("")
    L.append("| line | per %s |" % u)
    L.append("| --- | ---: |")
    L.append("| Price | %s |" % _money(a["price"]))
    for it in a["variable_items"]:
        if "cost" in it:
            L.append("| %s | -%s |" % (it.get("label", "cost"), _money(float(it["cost"]))))
        else:
            L.append("| %s (%.1f%% of the price) | -%s |" % (it.get("label", "cost"), float(it["pct"]) * 100,
                                                          _money(float(it["pct"]) * a["price"])))
    L.append("| **Contribution** (what each %s leaves to pay the fixed costs) | **%s** (%.0f%%) |"
             % (u, _money(a["contribution"]), a["contribution_pct"] * 100))
    L.append("")
    L.append("## The margin that matters")
    L.append("")
    L.append("Fixed costs: %s a month (%s)." % (_whole(a["fixed_monthly"]), ", ".join(
        "%s %s" % (it.get("label", "cost"), _whole(float(it["cost"]))) for it in a["fixed_items"]) or "none given"))
    L.append("")
    be = a["breakeven_per_day"]
    L.append("- **Break-even: %s %ss a day.** Below that you lose money every month." % (
        "never (each unit loses money)" if math.isinf(be) else "{:,.0f}".format(math.ceil(be)), u))
    L.append("- **Profit margin at your plan** (%s a day): **%s** of every sale, after every operating cost"
             " and before income tax." % ("{:,.0f}".format(a["plan_per_day"]), _pct(a["margin_at_plan"])))
    if a["month12_per_day"] != a["plan_per_day"]:
        L.append("- Profit margin in month 12 (%s a day): %s." % ("{:,.0f}".format(a["month12_per_day"]),
                                                               _pct(a["margin_month12"])))
    if a["capacity_per_day"] is not None:
        L.append("- Capacity: %s a day." % a["capacity_per_day"])
    L.append("")
    L.append("## Year 1, month by month")
    L.append("")
    L.append("| month | %ss a day | revenue | profit | cumulative (after %s startup) |" % (u, _whole(a["startup"])))
    L.append("| ---: | ---: | ---: | ---: | ---: |")
    for m in a["months"]:
        L.append("| %d | %s | %s | %s | %s |" % (m["month"], "{:,.0f}".format(m["per_day"]), _whole(m["revenue"]),
                                             _whole(m["profit"]), _whole(m["cumulative"])))
    L.append("")
    L.append("- **Year 1 operating profit: %s** on %s of revenue." % (_whole(a["year1_profit"]), _whole(a["year1_revenue"])))
    L.append("- After the %s startup spend: %s." % (_whole(a["startup"]), _whole(a["year1_after_startup"])))
    L.append("- Startup money earned back: %s." % ("month %d" % a["payback_month"] if a["payback_month"] else "not within year 1"))
    if a["cash_still_falling"]:
        L.append("- Cash you need before it pays for itself: **more than %s**, and still rising after month 12."
                 % _whole(a["cash_needed"]))
    else:
        L.append("- Cash you need before it pays for itself: **%s**." % _whole(a["cash_needed"]))
    L.append("")
    L.append("## What if")
    L.append("")
    L.append("| scenario | margin at plan | break-even a day | year 1 profit |")
    L.append("| --- | ---: | ---: | ---: |")
    for name, s in sensitivity(spec, base_label):
        be = s["breakeven_per_day"]
        L.append("| %s | %s | %s | %s |" % (name, _pct(s["margin_at_plan"]),
                                              "never" if math.isinf(be) else "{:,.0f}".format(math.ceil(be)),
                                              _whole(s["year1_profit"])))
    L.append("")
    if a["flags"]:
        L.append("## Red flags")
        L.append("")
        for f in a["flags"]:
            L.append("- %s" % f)
    else:
        L.append("No red flags in these numbers. They are only as good as the inputs: check every cost against a real quote.")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("numbers", help="the business's numbers.json")
    ap.add_argument("--out", help="write the report here (markdown)")
    ap.add_argument("--json", action="store_true", help="print the numbers as JSON")
    ap.add_argument("--price", type=float, help="what-if price")
    ap.add_argument("--volume", type=float, default=1.0, help="what-if volume multiplier")
    args = ap.parse_args(argv)
    label = "Base plan"
    try:
        spec = load(args.numbers)
        if not isinstance(spec, dict):
            raise NumbersError("%s must hold one JSON object" % args.numbers)
        changed = []
        if args.price is not None:
            spec = dict(spec, price=args.price)
            changed.append("price %s" % _money(args.price))
        if args.volume != 1.0:
            _number(args.volume, "--volume", above=True)
            spec = dict(spec)
            if "plan_per_day" in spec:
                spec["plan_per_day"] = _number(spec["plan_per_day"], "plan_per_day") * args.volume
            if isinstance(spec.get("ramp_per_day"), list):
                spec["ramp_per_day"] = [_number(v, "ramp_per_day[%d]" % i) * args.volume
                                        for i, v in enumerate(spec["ramp_per_day"])]
            changed.append("volume x%g" % args.volume)
        if changed:
            label = "This what-if (%s)" % ", ".join(changed)
        a = analyse(spec)
    except NumbersError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    if args.json:
        out = {k: v for k, v in a.items() if not k.endswith("_items")}
        out["breakeven_per_day"] = None if math.isinf(out["breakeven_per_day"]) else out["breakeven_per_day"]
        print(json.dumps(out, indent=1, allow_nan=False))
        return 0
    text = report(spec, a, label)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s" % args.out)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
