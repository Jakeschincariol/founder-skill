#!/usr/bin/env python3
"""Compiles the business plan for founder-plan. Standard library only, no network.

Reads everything the other ten skills wrote into founder/ and assembles one
document, founder/business-plan.md, with a verdict at the top. The verdict is
computed from the numbers, never written by hand:

    Profitable   every check passes, with numbers and a buyer panel that counts
    Not yet      at least one check fails (each failure is listed with its number)
    Incomplete   nothing fails, but the numbers or a usable buyer panel are missing

The checks:
    1. each unit earns money before fixed costs        (founder/numbers.json)
    2. year 1 makes an operating profit                 (founder/numbers.json)
    3. break-even fits inside capacity, if capacity is given
    4. enough of the buyer panel buys                   (founder/panel/results.json, --min-buy-rate, default 25%)

The panel only counts with at least 20 answers, and only if it tested the pitch
that is in founder/pitch.md now. The CFO's red flags are listed under the verdict.

    python3 compile.py                      # reads ./founder, writes ./founder/business-plan.md
    python3 compile.py --dir path/to/founder --min-buy-rate 0.3
    python3 compile.py --check              # print the verdict and exit 0 (Profitable) or 1
"""

import argparse
import importlib.util
import json
import math
import os
import re
import sys

MIN_PANEL = 20  # fewer answers than this is not enough to judge demand

HERE = os.path.dirname(os.path.abspath(__file__))
SECTIONS = [  # (file in founder/, heading, which skill writes it)
    ("summary.md", "Summary", "founder-plan"),
    ("board.md", "What the board said", "founder-board"),
    ("competitors.md", "The competition", "founder-competitors"),
    ("panel/results.md", "The buyer panel", "founder-consumer"),
    ("pricing.md", "Pricing", "founder-pricing"),
    ("offer.md", "The offer", "founder-offer"),
    ("cfo.md", "The numbers", "founder-cfo"),
    ("marketing.md", "Marketing", "founder-marketing"),
    ("brand.md", "Brand", "founder-brand"),
    ("ops.md", "Operations", "founder-ops"),
    ("launch.md", "Launch plan", "founder-launch"),
]


def _load_unit_economics():
    path = os.path.join(HERE, "..", "founder-cfo", "unit_economics.py")
    spec = importlib.util.spec_from_file_location("founder_unit_economics", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except FileNotFoundError:
        return None


HEADING = re.compile(r"^#{1,5} ")
FENCE = re.compile(r"^\s*(```|~~~)")


def _strip_h1(text):
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    # demote real headings one level so they nest under the section heading; leave
    # hashtags ("#matcha #toronto") and anything inside a code block alone
    out, in_code = [], False
    for l in lines:
        if FENCE.match(l):
            in_code = not in_code
        elif not in_code and HEADING.match(l):
            l = "#" + l
        out.append(l)
    return "\n".join(out).strip()


def _panel_problem(d, panel):
    """Why the panel's results cannot count yet, or None if they can."""
    for k in ("buys", "answered", "buy_rate"):
        if k not in panel:
            return "panel/results.json is missing '%s'; run panel.py tally again" % k
    if panel["answered"] < MIN_PANEL:
        return ("only %d buyers answered; the panel needs at least %d before it says anything about demand"
                % (panel["answered"], MIN_PANEL))
    tested = _read(os.path.join(d, "panel", "panel.json"))
    pitch = _read(os.path.join(d, "pitch.md"))
    if tested and pitch is not None:
        try:
            tested_pitch = (json.loads(tested).get("pitch") or "").strip()
        except ValueError:
            tested_pitch = None
        if tested_pitch is not None and tested_pitch != pitch.strip():
            return ("the panel tested an older pitch than founder/pitch.md; run /founder-consumer again on the"
                    " current pitch")
    return None


def verdict(d, min_buy_rate=0.25):
    """Return (verdict, checks, numbers, panel).

    checks = [(ok, text)] where ok is True (passes), False (fails) or None (missing
    or unusable, so the verdict cannot be Profitable yet).
    """
    checks = []
    numbers = panel = None
    raw = _read(os.path.join(d, "numbers.json"))
    if raw is None:
        checks.append((None, "No numbers yet: run /founder-cfo."))
    else:
        ue = _load_unit_economics()
        try:
            numbers = ue.analyse(json.loads(raw))
        except ue.NumbersError as e:
            checks.append((None, "numbers.json has a problem: %s. Fix it and run /founder-cfo again." % e))
        except ValueError as e:
            checks.append((None, "numbers.json is not valid JSON (%s). Fix it and run /founder-cfo again." % e))
    if numbers is not None:
        u = numbers["unit"]
        c = numbers["contribution"]
        checks.append((c > 0, "Each %s earns $%.2f before fixed costs (%.0f%% contribution)." % (u, c, numbers["contribution_pct"] * 100)
                       if c > 0 else "Each %s LOSES $%.2f before fixed costs." % (u, -c)))
        y = numbers["year1_profit"]
        checks.append((y > 0, "Year 1 operating profit: $%s." % "{:,.0f}".format(y) if y > 0
                       else "Year 1 operating LOSS: $%s." % "{:,.0f}".format(-y)))
        be, cap = numbers["breakeven_per_day"], numbers["capacity_per_day"]
        if cap is not None:
            fits = not math.isinf(be) and be <= float(cap)
            checks.append((fits, "Break-even is %s %ss a day against a capacity of %s." % (
                "never reached" if math.isinf(be) else "{:,.0f}".format(math.ceil(be)), u, cap)))
    raw = _read(os.path.join(d, "panel", "results.json"))
    if raw is None:
        checks.append((None, "No buyer panel yet: run /founder-consumer. Without it there is no evidence of demand."))
    else:
        try:
            panel = json.loads(raw)
            problem = _panel_problem(d, panel)
        except ValueError:
            panel, problem = None, "panel/results.json is not valid JSON; run panel.py tally again"
        if problem:
            checks.append((None, "The buyer panel does not count yet: %s." % problem))
            panel = None
        else:
            r = panel["buy_rate"]
            checks.append((r >= min_buy_rate, "%d of %d simulated buyers buy (%.0f%%, the bar is %.0f%%)." % (
                panel["buys"], panel["answered"], r * 100, min_buy_rate * 100)))
    if any(ok is False for ok, _ in checks):
        v = "Not yet"        # a failing number is decisive, even with sections missing
    elif any(ok is None for ok, _ in checks):
        v = "Incomplete"
    else:
        v = "Profitable"
    return v, checks, numbers, panel


def _mark(ok):
    return {True: "✓", False: "✗", None: "?"}[ok]


def compile_plan(d, min_buy_rate=0.25):
    idea = _read(os.path.join(d, "idea.md"))
    name = None
    if idea:
        first = idea.splitlines()[0]
        name = first[2:].strip() if first.startswith("# ") else None
    v, checks, numbers, panel = verdict(d, min_buy_rate)
    title = name or (numbers["business"] if numbers and numbers.get("business") else "Your business")
    L = ["# %s · Business plan" % title, ""]
    L.append("**Verdict: %s**" % v)
    L.append("")
    for ok, text in checks:
        L.append("- %s %s" % (_mark(ok), text))
    L.append("")
    if numbers and numbers["flags"]:
        L.append("The CFO's red flags (not part of the verdict, but read them before you spend):")
        L.append("")
        for f in numbers["flags"]:
            L.append("- ⚠ %s" % f)
        L.append("")
    if numbers:
        be = numbers["breakeven_per_day"]
        m = numbers["margin_at_plan"]
        L += ["| key number | |", "| --- | ---: |",
              "| Price | $%.2f a %s |" % (numbers["price"], numbers["unit"]),
              "| Profit margin at plan | %s per %s |" % ("no volume" if m is None else "%.0f%%" % (m * 100),
                                                        numbers["unit"]),
              "| Break-even | %s %ss a day |" % ("never" if math.isinf(be) else "{:,.0f}".format(math.ceil(be)), numbers["unit"]),
              "| Year 1 operating profit | $%s |" % "{:,.0f}".format(numbers["year1_profit"]),
              "| Startup spend | $%s |" % "{:,.0f}".format(numbers["startup"]),
              "| Cash needed before it pays for itself | $%s |" % "{:,.0f}".format(numbers["cash_needed"]),
              "| Startup money earned back | %s |" % ("month %d" % numbers["payback_month"] if numbers["payback_month"] else "not in year 1")]
        if panel:
            L.append("| Buyer panel | %d buy · %d pass |" % (panel["buys"], panel["passes"]))
        L.append("")
    if idea:
        L += ["## The idea", "", _strip_h1(idea), ""]
    missing = []
    for fname, heading, skill in SECTIONS:
        text = _read(os.path.join(d, fname))
        if text:
            L += ["## %s" % heading, "", _strip_h1(text), ""]
        elif fname == "panel/results.md" and _read(os.path.join(d, "panel", "results.json")) is not None:
            missing.append((heading, "results.md is missing: run `panel.py tally` again (no need to re-run the buyers)"))
        else:
            missing.append((heading, "run /%s" % skill))
    if missing:
        L += ["## Not done yet", ""]
        for heading, todo in missing:
            L.append("- %s: %s" % (heading, todo))
        L.append("")
    L.append("_The panel is simulated buyers and the numbers are projections from your inputs. Confirm demand with real"
             " customers and costs with real quotes before you spend. Not financial, legal or tax advice._")
    return v, "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dir", default="founder")
    ap.add_argument("--min-buy-rate", type=float, default=0.25)
    ap.add_argument("--check", action="store_true", help="print the verdict only; exit 0 if Profitable")
    ap.add_argument("--out", help="default: <dir>/business-plan.md")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.dir):
        print("error: no %s/ folder here. Run the other founder skills first." % a.dir, file=sys.stderr)
        return 2
    v, text = compile_plan(a.dir, a.min_buy_rate)
    if a.check:
        _, checks, _, _ = verdict(a.dir, a.min_buy_rate)
        print("Verdict: %s" % v)
        for ok, t in checks:
            print("  %s %s" % (_mark(ok), t))
        return 0 if v == "Profitable" else 1
    out = a.out or os.path.join(a.dir, "business-plan.md")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("Verdict: %s. Wrote %s" % (v, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
