from .timing import timed


def dp_checkpointing(root, checkpoints):
    children = root.children
    mappedNodes = {}

    # Map the sequence number to the cost of that step
    for i, child in enumerate(children):
        mappedNodes[i + 1] = sum(child.costs)

    table = {}  # (f, t, c): (cost, s)
    schedule = []
    build_table(0, len(children), checkpoints, table, mappedNodes)
    get_schedule(0, len(children), checkpoints, table, schedule)

    visualTable = create_visual_table(table, checkpoints)

    # Position 0 is the root, so the children are numbered from 1 and the
    # checkpoint at split s is child s
    for i, child in enumerate(children, start=1):
        child.set_checkpoint(i in schedule)

    return visualTable


# table[(f, t, c)]: (minimum recompute cost of steps f+1..t, split point s) when
# c checkpoints are available, counting the one at f. s is f when the interval
# is not split
def build_table(f, t, checkpoints, table, mappedNodes):
    # this interval has already been built
    if (f, t, 1) in table:
        return

    # interval of step size 1
    if (t - f) <= 1:
        for c in range(1, checkpoints + 1):
            table[(f, t, c)] = (0, f)
        return

    # Solve every sub-interval first
    for s in range(f + 1, t):
        build_table(f, s, checkpoints, table, mappedNodes)
        build_table(s, t, checkpoints, table, mappedNodes)

    for c in range(1, checkpoints + 1):
        # Only f is stored: re-run from f to reach each step
        if c == 1:
            table[(f, t, c)] = (table[(f, t - 1, c)][0] + sum(mappedNodes[i] for i in range(f + 1, t)), f)
            continue

        # Enough checkpoints to store every state in between
        if c >= t - f - 1:
            table[(f, t, c)] = (sum(mappedNodes[i] for i in range(f + 1, t)), f)
            continue

        # Advance to s and checkpoint it, solve [s, t] with one fewer
        # checkpoint, then solve [f, s] with the one at s freed
        best = None
        bestS = None
        for s in range(f + 1, t):
            cur = (sum(mappedNodes[i] for i in range(f + 1, s + 1))
                   + table[(s, t, c - 1)][0] + table[(f, s, c)][0])
            if best is None or cur < best:
                best = cur
                bestS = s

        table[(f, t, c)] = (best, bestS)


def get_schedule(f, t, c, table, schedule):
    # Enough checkpoints to store every state in between
    if c >= t - f - 1:
        schedule.extend(range(f + 1, t - 1))
        return schedule

    # Only f is stored
    if c == 1:
        return schedule

    s = table[(f, t, c)][1]
    schedule.append(s)
    get_schedule(s, t, c - 1, table, schedule)
    get_schedule(f, s, c, table, schedule)

    return schedule


def create_visual_table(table, checkpoints):
    visual_table = {}

    for (f, t, c), (cost, s) in table.items():
        if (f, t) not in visual_table:
            visual_table[(f, t)] = [None] * checkpoints
        visual_table[(f, t)][c - 1] = (cost, s)

    return visual_table


def check_evolution(nodes, root):
    return all(node.parent is root and len(node.children) == 0 for node in nodes) and sum(root.costs) == 0


# Run time and peak memory of the DP schedule, scored with the same rules as
# the call tree (cost.py), so the numbers can be compared with the heuristics:
#   - running a step costs its tape size; recording its tape holds that much
#     memory until the step is reversed
#   - the state before step i is the input of step i, so storing it costs that
#     function's snapshot to save, the same again for every load, and holds the
#     snapshot in memory until its last use
# The table only counts advancing, so the schedule is optimal for advancing
# but the saves and loads are added on top
def dp_schedule_costs(root, visualTable, checkpoints):
    steps = root.children
    run = [0] + [sum(step.costs) for step in steps]     # run[i]: step i
    snap = [0] + [step.snapshot for step in steps]      # snap[i]: state before step i

    # Reverse steps f+1..t with c checkpoints, starting with the state before
    # step f+1 stored and live. held: memory already held when called.
    # Returns (time, peak memory)
    def reverse(f, t, c, held):
        # One step: record and reverse it. The stored state is used for the
        # last time, so it is freed first
        if t - f == 1:
            return run[t], held - snap[f + 1] + run[t]

        # Split point: the table's, or f + 1 when every state can be stored
        if c == 1:
            s = t - 1
        elif c >= t - f - 1:
            s = f + 1
        else:
            s = visualTable[(f, t)][c - 1][1]

        advance = sum(run[f + 1:s + 1])

        if s == t - 1:
            # Advance to the last step and record it straight away, without
            # storing the state before it. Then load the state at f again
            time, peak = advance + run[t], held + run[t]
            leftTime, leftPeak = reverse(f, t - 1, c, held)
            return time + snap[f + 1] + leftTime, max(peak, leftPeak)

        # Advance to s, store the state there, reverse the right part with one
        # checkpoint fewer, then load the state at f and reverse the left part
        rightTime, rightPeak = reverse(s, t, c - 1, held + snap[s + 1])
        leftTime, leftPeak = reverse(f, s, c, held)
        time = advance + snap[s + 1] + rightTime + snap[f + 1] + leftTime
        return time, max(rightPeak, leftPeak)

    if not steps:
        return 0, 0

    # The state before step 1 is stored at the start
    time, peak = reverse(0, len(steps), checkpoints, snap[1])
    return snap[1] + time, peak


# The fastest DP schedule that fits in the memory limit. The DP counts
# checkpoints, not memory, so try every number of checkpoints, score each
# schedule with dp_schedule_costs and keep the fastest one within maxMem.
# Returns (feasible, peak memory, run time, checkpoints used), or the schedule
# with the lowest peak memory when none fits
@timed
def dp_for_memory(root, maxMem):
    best = None
    for checkpoints in range(1, len(root.children) + 1):
        visualTable = dp_checkpointing(root, checkpoints)
        time, peak = dp_schedule_costs(root, visualTable, checkpoints)
        feasible = peak <= maxMem
        key = (not feasible, time if feasible else peak)
        if best is None or key < best[0]:
            best = (key, (feasible, peak, time, checkpoints))

    return best[1]
