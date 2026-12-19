"""Turn benchmarks/results.json into a bar chart (benchmarks/benchmark.png)."""
import json
import os

import matplotlib
matplotlib.use("Agg")                      # draw to a file, no window needed
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
WORKLOADS = ["SET", "GET", "MIXED 80/20"]


def main():
    with open(os.path.join(HERE, "results.json"), encoding="utf-8") as f:
        results = json.load(f)

    data = results["ops_per_second"]
    modes = list(data.keys())
    width = 0.25

    fig, ax = plt.subplots(figsize=(10, 6))
    for i, workload in enumerate(WORKLOADS):
        values = [data[mode][workload] for mode in modes]
        positions = [p + (i - 1) * width for p in range(len(modes))]
        bars = ax.bar(positions, values, width, label=workload)
        ax.bar_label(bars, labels=[f"{v:,}" for v in values], fontsize=8, padding=2)

    ax.set_yscale("log")                   # values range from hundreds to millions
    ax.set_ylim(top=max(max(row.values()) for row in data.values()) * 6)
    ax.set_xticks(range(len(modes)))
    ax.set_xticklabels(modes)
    ax.set_ylabel("operations per second (log scale, higher is better)")
    ax.set_title("PyKV throughput: cost of durability (log scale)")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend()

    machine = results["machine"]
    footnote = (f"{machine['processor']} | {machine['cpu_count']} logical CPUs | "
                f"Python {machine['python']} | in-process (no network) | "
                f"median of {results['settings']['repeats']} runs")
    fig.text(0.5, 0.01, footnote, ha="center", fontsize=8, color="gray")
    fig.tight_layout(rect=[0, 0.03, 1, 1])

    out = os.path.join(HERE, "benchmark.png")
    fig.savefig(out, dpi=150)
    print("saved ->", out)


if __name__ == "__main__":
    main()