# Shared labels, colours and plot settings for the analysis notebooks, so a
# strategy looks the same in every plot

import matplotlib.pyplot as plt

# Short labels for the strategy names written in the CSVs
LABELS = {
    "Greedy checkpointing increasing": "Add, small first",
    "Greedy checkpointing decreasing": "Add, large first",
    "Greedy checkpoint removal increasing": "Remove, small first",
    "Greedy checkpoint removal decreasing": "Remove, large first",
    "Most runtime decrease": "Profiling: run time",
    "Least memory usage": "Profiling: memory",
    "Brute force": "Brute force (best fixed)",
    "DP": "DP",
}

# One colour per strategy, in a fixed order
COLORS = {
    "DP": "#257de0",
    "Most runtime decrease": "#f47230",
    "Least memory usage": "#00b894",
    "Greedy checkpointing increasing": "#f2a600",
    "Greedy checkpointing decreasing": "#ee7fac",
    "Greedy checkpoint removal increasing": "#008a17",
    "Greedy checkpoint removal decreasing": "#6a4ce2",
    "Brute force": "#191919",
}

# Plot order: profiling first, then the greedy heuristics, then the references
ORDER = ["Most runtime decrease", "Least memory usage",
         "Greedy checkpointing increasing", "Greedy checkpointing decreasing",
         "Greedy checkpoint removal increasing", "Greedy checkpoint removal decreasing",
         "Brute force", "DP"]


def strategies_in(df):
    """The strategies present in a results table, in plot order."""
    present = set(df["strategy"].unique())
    return [s for s in ORDER if s in present]


def style(name):
    """Line style for one strategy: profiling solid, greedy dashed, brute force black."""
    s = dict(color=COLORS[name], lw=2, label=LABELS[name])
    if name.startswith("Greedy"):
        s.update(ls=(0, (4, 2)))
    if name == "Brute force":
        s.update(ls="--", lw=1.5)
    return s


def shared_legend(fig, ax, ncol=4, offset=-0.12):
    """One legend under the whole figure, taken from one axis."""
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=ncol, bbox_to_anchor=(0.5, offset))


def use_style():
    plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e6e6e6", "legend.frameon": False,
                         "axes.titlesize": "medium"})
