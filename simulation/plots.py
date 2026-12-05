#!/usr/bin/env python3
"""plots.py : make report figures from the saved result files. Output: plots/*.png
Skips any figure whose input file is missing."""
import csv, pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "plots"
OUT.mkdir(exist_ok=True)

def rows(name):
    p = HERE / name
    return list(csv.DictReader(open(p))) if p.exists() else []

def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None

def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)
    print("wrote plots/" + name)

def by_code(r, key, scale, ylabel, title, name):
    if not r:
        return
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for v in sorted({f(x["vdd"]) for x in r}):
        pts = sorted((f(x["code"]), f(x[key])) for x in r if f(x["vdd"]) == v and f(x.get(key)) is not None)
        if pts:
            ax.plot([p[0] for p in pts], [p[1] * scale for p in pts], marker="o", label=f"VDD = {v:.2f} V")
    ax.set_xlabel("Trim code"); ax.set_ylabel(ylabel); ax.set_title(title)
    ax.grid(alpha=0.3); ax.legend(fontsize=8)
    save(fig, name)

# 1. butterfly curve (hold) at 0.4 V, minimum cell
p = HERE / "vtc_hold_0.4"
if p.exists():
    d = np.loadtxt(p)
    fig, ax = plt.subplots(figsize=(4.2, 4.2))
    ax.plot(d[:, 0] * 1e3, d[:, 1] * 1e3, label="Inverter 1")
    ax.plot(d[:, 1] * 1e3, d[:, 0] * 1e3, label="Inverter 2 (mirrored)")
    ax.set_xlabel("V(Q) (mV)"); ax.set_ylabel("V(QB) (mV)")
    ax.set_title("Hold butterfly, 6T-min, 0.4 V, TT 27 C")
    ax.set_aspect("equal"); ax.grid(alpha=0.3); ax.legend(fontsize=8)
    save(fig, "butterfly_hold_0p4.png")

# 2-4. assist curves against trim code
by_code(rows("phase3_nbl.csv"), "dv_mv", 1, "Bitline below ground (mV)", "NBL depth vs trim code (TT, 27 C)", "nbl_depth.png")
by_code(rows("phase3_rwl.csv"), "dv_mv", 1, "RWL above VDD (mV)", "RWL boost vs trim code (TT, 27 C)", "rwl_boost.png")
by_code(rows("phase3_rwl.csv"), "tread", 1e9, "Read delay (ns)", "Read delay vs trim code (TT, 27 C)", "read_delay.png")

# 5. column height: I_read / I_leak against N, at 0.4 V
r = rows("phase4_col.csv")
if r:
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for T in sorted({f(x["temp"]) for x in r}):
        pts = sorted((f(x["n"]), f(x["iread"]) / f(x["ileak"])) for x in r
                     if f(x["temp"]) == T and abs(f(x["vdd"]) - 0.4) < 1e-9 and f(x["ileak"]))
        ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=f"{T:.0f} C")
    ax.axhline(10, ls="--", lw=1, color="gray")
    ax.set_xscale("log", base=2); ax.set_yscale("log")
    ax.set_xlabel("Cells per read bitline"); ax.set_ylabel("I_read / I_leak")
    ax.set_title("Read margin vs column height, 0.4 V, TT"); ax.grid(alpha=0.3, which="both"); ax.legend(fontsize=8)
    save(fig, "column_height.png")

# 6. write trip against VDD by corner (27 C, minimum cell). fs left out: DC values unreliable
r = rows("phase5_dc.csv")
if r:
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for c in ["tt", "ss", "ff", "sf"]:
        pts = sorted((f(x["vdd"]), f(x["mV"])) for x in r if x["test"] == "wtrip" and x["corner"] == c
                     and x["cell"] == "min" and f(x["temp"]) == 27 and f(x["mV"]) is not None)
        if pts:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=c)
    ax.axhline(0, lw=1, color="gray")
    ax.set_xlabel("VDD (V)"); ax.set_ylabel("Write trip voltage (mV)")
    ax.set_title("DC write trip, 6T-min / 8T core, 27 C"); ax.grid(alpha=0.3); ax.legend(fontsize=8)
    save(fig, "write_trip_corners.png")
