import csv
import itertools
import random
from functools import partial

from . import timing
from .brute_force import brute_force, find_optimum
from .classes import funcNode
from .dp import dp_for_memory
from .heuristics import HEURISTICS, run_heuristic
from .profiling import STRATEGIES as PROFILING_STRATEGIES, run_profile

# Chains: a root with no cost of its own whose children are all leaves, the
# only shape the DP applies to. Every heuristic and profiling strategy, the
# brute force optimum over fixed checkpoint settings and the DP are scored with
# the same rules (cost.py and dp_schedule_costs)

# name -> function taking (nodes, root, maxMem) and returning
# (feasible, memory, operation cost, combination)
FIXED_STRATEGIES = {
    **{name: partial(run_heuristic, heuristic) for name, heuristic in HEURISTICS.items()},
    **{name: partial(run_profile, strategy) for name, strategy in PROFILING_STRATEGIES.items()},
}

# The brute force tries 2^steps settings, so keep the chains short
STEP_COUNTS = [6, 8, 10, 12]
# "uniform": every step costs maxStepCost; "random": each from 1 to maxStepCost
KINDS = ["uniform", "random"]
MAX_STEP_COSTS = [10, 50]
# The DP counts slots, so it assumes every stored state has the same size:
# every step gets the same snapshot
SNAPSHOTS = [1, 5, 10]
# Memory limit, as in tree_generator: 0 is the call tree's lowest memory (the
# brute force's) and 1 its highest. Negative alphas go below what any fixed
# setting can reach, down to the DP's lowest memory at -1, where only the DP fits
ALPHAS = [-1, -0.75, -0.5, -0.25] + [i / 10 for i in range(11)]


# The memory limit for one alpha
def memory_limit(alpha, dpMinMem, minMem, maxMem):
    if alpha < 0:
        return round(minMem + alpha * (minMem - dpMinMem))
    return round(minMem + alpha * (maxMem - minMem))


def make_chain(stepCosts, snapshot):
    root = funcNode("0", [0] * (len(stepCosts) + 1), 0)
    for i, cost in enumerate(stepCosts, 1):
        step = funcNode(f"g{i}", [cost], snapshot)
        step.set_parent(root)
        root.add_child(step)
    return root


def generate_chain(steps, kind="random", maxStepCost=10, snapshot=1, rng=None):
    rng = rng or random.Random()
    if kind == "uniform":
        stepCosts = [maxStepCost] * steps
    else:
        stepCosts = [rng.randint(1, maxStepCost) for _ in range(steps)]
    return make_chain(stepCosts, snapshot)


# Brute force once per chain, and the memory range for the limits.
# Returns (lowest DP memory, lowest and highest call tree memory, brute force
# results, brute force decision time)
def memory_range(root):
    minMem, maxMem, results = brute_force(root.children, root)
    bruteForceTime = timing.lastDecisionTime
    # Nothing fits a limit of 0, so this returns the schedule with the lowest peak
    dpMinMem = dp_for_memory(root, 0)[1]
    return dpMinMem, minMem, maxMem, results, bruteForceTime


# Run every strategy at one memory limit. Returns one dict per strategy with
# feasible, memory, cost (blank when it does not fit), checkpoints and decision time
def run_all(root, limit, bruteResults, bruteForceTime):
    nodes = root.children
    rows = []

    for name, run in FIXED_STRATEGIES.items():
        feasible, memory, cost, combination = run(nodes, root, limit)
        rows.append({"strategy": name, "feasible": feasible, "memory": memory, "cost": cost,
                     "checkpoints": " ".join(n.name for n, c in zip(nodes, combination) if c),
                     "strategyTime": timing.lastDecisionTime})

    optimum = find_optimum(bruteResults, limit)
    rows.append({"strategy": "Brute force", "feasible": optimum is not None,
                 "memory": optimum[0] if optimum else "", "cost": optimum[1] if optimum else "",
                 "checkpoints": (" ".join(n.name for n, c in zip(nodes, optimum[2]) if c)
                                 if optimum else ""),
                 "strategyTime": bruteForceTime})

    # The DP's checkpoints are the number of slots it used, not a fixed set
    feasible, memory, cost, slots = dp_for_memory(root, limit)
    rows.append({"strategy": "DP", "feasible": feasible, "memory": memory, "cost": cost,
                 "checkpoints": f"{slots} slots", "strategyTime": timing.lastDecisionTime})

    for row in rows:
        if not row["feasible"]:
            row["cost"] = ""
    return rows


CSV_COLUMNS = [
    # chain settings
    "seed", "steps", "kind", "maxStepCost", "snapshot",
    # memory limit
    "dpMinMemory", "minMemory", "maxMemory", "alpha", "memoryLimit", "fixedFits",
    # best run time any strategy found at this limit
    "bestCost",
    # strategy (a heuristic, a profiling strategy, the brute force or the DP)
    "strategy", "feasible", "memory", "cost", "checkpoints", "costRatio", "isBest",
    # decision time (the brute force's is once per chain)
    "strategyTime",
]


# Generate one chain and run every strategy for each alpha. Returns the CSV
# rows for that chain. Top level so worker processes can run it
def chain_rows(settings):
    steps, seed, kind, maxStepCost, snapshot = settings
    root = generate_chain(steps, kind, maxStepCost, snapshot, random.Random(seed))
    dpMinMem, minMem, maxMem, results, bruteForceTime = memory_range(root)

    chainRow = {"seed": seed, "steps": steps, "kind": kind, "maxStepCost": maxStepCost,
                "snapshot": snapshot, "dpMinMemory": dpMinMem,
                "minMemory": minMem, "maxMemory": maxMem}

    rows = []
    for alpha in ALPHAS:
        limit = memory_limit(alpha, dpMinMem, minMem, maxMem)
        # When the DP gets no lower than the call tree (or the gap rounds away),
        # a negative alpha would repeat alpha 0, so leave it out
        if alpha < 0 and limit >= minMem:
            continue
        strategyRows = run_all(root, limit, results, bruteForceTime)
        # The DP fits every limit from dpMinMem up, so something always fits
        best = min(r["cost"] for r in strategyRows if r["feasible"])

        for r in strategyRows:
            rows.append({
                **chainRow, "alpha": alpha, "memoryLimit": limit,
                "fixedFits": limit >= minMem, "bestCost": best, **r,
                "costRatio": r["cost"] / best if r["feasible"] else "",
                "isBest": r["feasible"] and r["cost"] == best,
            })
    return rows


# Generate chains for every combination of settings and write one CSV row per
# (chain, alpha, strategy). jobs is the number of worker processes (None: one
# per core, 1: run in this process)
def generate_chains(outputName="chains.csv", chainsPerSetting=10, jobs=None):
    # Uniform chains are all the same for one setting, so they need only one seed
    tasks = [(steps, seed, kind, maxStepCost, snapshot)
             for steps, kind, maxStepCost, snapshot in itertools.product(
                 STEP_COUNTS, KINDS, MAX_STEP_COSTS, SNAPSHOTS)
             for seed in range(1 if kind == "uniform" else chainsPerSetting)]
    total = len(tasks)

    with open(outputName, "w", newline="") as outFile:
        writer = csv.DictWriter(outFile, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        def write_all(rowLists):
            for done, rows in enumerate(rowLists, 1):
                writer.writerows(rows)
                print(f"\rChain {done}/{total}", end="", flush=True)

        if jobs == 1:
            write_all(map(chain_rows, tasks))
        else:
            from multiprocessing import Pool
            with Pool(jobs) as pool:
                write_all(pool.imap(chain_rows, tasks, chunksize=2))

    print("\nResults generated")
