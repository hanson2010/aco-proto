"""Learns when to warn of wear from many short simulated runs, and compares the result with the trend rule.

A run consists of hourly values that follow from usual.json and the faults, like the readings of a scenario.
"""
import collections
import concurrent.futures
import math
import os
import random
import statistics

from ..incidents.service import BLOCK, BLOCKS, LOOK, block, declines, seen

HOUR, DAY, LEARNED = 3600, 86400, 7  # days from which the normal values are learned
ROUNDS, GROUP = 20, 250


def describe(files, metrics, models, settings):
    """Everything a learning run needs: for each metric its scatter, clear change and room, and the cases."""
    kind, found = settings["type"], {}
    usual = files.usual[kind]["metrics"]
    for name, metric in metrics.items():
        own, follows = usual[name], usual[name].get("follows")
        middle = own["usual"] * (1 + (follows["per_unit"] * usual[follows["metric"]]["usual"] if follows else 0))
        hourly = 1.2533 * own["noise"] * middle / math.sqrt(HOUR / metric.interval)  # of the median of an hour
        daily = own.get("day_to_day", 0) * middle
        sign = -1 if metric.abnormal == "low" else 1
        found[name] = {"hourly": hourly, "daily": daily, "sign": sign, "room": sign * (metric.limit - middle),
                       "least": max(4 * math.hypot(hourly, daily), metric.wear["rise_share"] * middle)}
    cases = []
    for case in settings["cases"]:
        rates = dict(case.get("also", {}))
        if case["wear"]:
            effects = files.fault(case["fault"])["target"]["metrics"]
            rates |= {name: effects[name]["rise"]["per_s"] * DAY * found[name]["sign"] for name in found if name in effects}
        cases.append({**case, "rates": rates})
    return {"metrics": found, "cases": cases, "days": settings["days"], "speed": settings["speed"], "models": models}


def episode(plan, place, seed, compare):
    """One run: what is seen every 6 hours, and when the rule warns. Hours count from the end of the learning time."""
    case, chance = plan["cases"][place], random.Random(f"{place}:{seed}")
    began = chance.uniform(0, 8) * 24
    speed = chance.uniform(plan["speed"]["from"], plan["speed"]["to"])
    end, limit, values = plan["days"] * 24, None, {}
    jumps = list(plan["metrics"])[chance.randrange(len(plan["metrics"]))]
    size = chance.uniform(.6, 2)
    for name, metric in plan["metrics"].items():
        days = [chance.gauss(0, metric["daily"]) for _ in range(LEARNED + plan["days"])]
        usual, least, rate = statistics.fmean(days[:LEARNED]), metric["least"], case["rates"].get(name, 0) * speed / 24
        row = values[name] = {}
        for hour in range(1, end + 1):
            worn, after = 0, hour - began
            if after > 0:
                if case["wear"]:
                    worn = rate * after * (1 + case.get("faster", 0) * after / 24)
                    if worn >= metric["room"] and (limit is None or hour < limit):
                        limit = hour
                elif case["change"] == "drift":
                    worn = least * min(.45, .06 * after / 24)
                elif name == jumps and (case["change"] == "jump" or case["change"] == "one_day" and after <= 24):
                    worn = size * least
            row[hour * HOUR] = worn + days[LEARNED + (hour - 1) // 24] - usual + chance.gauss(0, metric["hourly"])
    last, known, states = min(end, limit - 1 if limit else end), {}, []

    def change(name, moment):
        if (name, moment) not in known:
            known[name, moment] = block(values[name], moment) / plan["metrics"][name]["least"]
        return known[name, moment]

    step = LOOK // HOUR
    for hour in range(BLOCK * BLOCKS, last + 1, step):
        states.append((hour, seen([[change(name, (hour - BLOCK * age) * HOUR) for age in range(BLOCKS)]
                                   for name in values])))
    rule = next((hour for hour in range(96, last + 1) if any(
        declines(row, hour * HOUR, plan["metrics"][name]["least"]) for name, row in values.items())), None) \
        if compare else None
    return {"began": began if case["wear"] else None, "limit": limit, "states": states, "rule": rule}


def _group(task):
    plan, place, first, count, compare = task
    return [episode(plan, place, seed, compare) for seed in range(first, first + count)]


def episodes(plan, first, count, compare, workers):
    """count runs of every case. Other values of first give other runs."""
    tasks = [(plan, place, since, min(GROUP, first + count - since), compare) for place in range(len(plan["cases"]))
             for since in range(first, first + count, GROUP)]
    if workers == 1:
        return [item for task in tasks for item in _group(task)]
    with concurrent.futures.ProcessPoolExecutor(workers) as pool:
        return [item for group in pool.map(_group, tasks) for item in group]


def train(runs, costs, seed):
    """Q-learning: waiting costs wear_day for each day of wear and missed at the limit; a false warning has its own cost.

    Returns for each state the expected value of both choices and how often it occurred.
    """
    chance, values = random.Random(seed), collections.defaultdict(lambda: [0.0, 0.0])
    tried, waiting = collections.Counter(), costs["wear_day"] * LOOK / DAY
    for _ in range(ROUNDS):
        chance.shuffle(runs)
        for run in runs:
            states = run["states"]
            for place, (hour, state) in enumerate(states):
                worn = run["began"] is not None and hour > run["began"]
                if place + 1 < len(states):
                    later = max(values[states[place + 1][1]])
                else:
                    later = -costs["missed"] if run["limit"] else 0
                targets = later - (waiting if worn else 0), 0 if worn else -costs["false_warning"]
                tried[state] += 1
                rate = max(.002, tried[state] ** -.7)
                known = values[state]
                for choice, target in enumerate(targets):
                    known[choice] += rate * (target - known[choice])
    return {state: {"wait": round(wait, 4), "warn": round(warn, 4), "seen": tried[state] // ROUNDS}
            for state, (wait, warn) in sorted(values.items()) if state in tried}


def warned(run, table):
    """The hour of the first warning: two decisions to warn in a row."""
    before = False
    for hour, state in run["states"]:
        choice = table.get(state)
        now = choice is not None and choice["warn"] > choice["wait"]
        if now and before:
            return hour
        before = now
    return None


def compare(runs, table):
    """False warnings, missed failures and the middle time until the warning, for the learned method and the rule."""
    found = {}
    for name in ("learned", "rule"):
        false, missed, days, worn = 0, 0, [], 0
        for run in runs:
            at, began = warned(run, table) if name == "learned" else run["rule"], run["began"]
            worn += began is not None
            if at is not None and (began is None or at <= began):
                false += 1
            elif began is not None and at is None:
                missed += 1
            elif at is not None:
                days.append((at - began) / 24)
        found[name] = {"false": false, "missed": missed, "days": round(statistics.median(days), 2) if days else None}
    return {**found, "runs": len(runs), "worn": worn}


def learn(plan, settings, seed, count, workers=None):
    """Returns the content of a version and its comparison."""
    workers = workers or max(1, (os.cpu_count() or 2) * 2 // 3)
    first = (seed - 1) * 10 ** 7
    runs = count or settings["runs"]["learn"]
    table = train(episodes(plan, first, runs, False, workers), settings["costs"], seed)
    table = {state: value for state, value in table.items() if value["seen"] >= settings["least_seen"]}
    proof = episodes(plan, first + 5 * 10 ** 6, max(1, runs * settings["runs"]["compare"] // settings["runs"]["learn"]), True,
                     workers)
    content = {"table": table, "seed": seed, "runs": runs * len(plan["cases"]), "models": plan["models"],
               "metrics": sorted(plan["metrics"])}
    return content, compare(proof, table)
