#!/usr/bin/env python3
"""plot_mc.py : plots of the hold-SNM Monte Carlo.  Usage: python3 plot_mc.py [csv]"""
import csv, sys, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fn = sys.argv[1] if len(sys.argv) > 1 else "results/mc_hold_200.csv"
data = collections.defaultdict(list)
for r in csv.DictReader(open(fn)):
    data[(r["core"], int(r["temp"]), r["vdd"])].append(float(r["snm_mV"]))
cores = sorted({k[0] for k in data}, key=lambda c: 0 if c.startswith("new") else 1)
col = {cores[0]: "#2a78d6", cores[1]: "#eb6834"}
conds = [("tt, 27 C", 27), ("sf, -40 C", -40), ("fs, 125 C", 125)]
vdds = sorted({k[2] for k in data}, key=float)
vx = [float(v) for v in vdds]

# Figure 1: mean and mean-3sigma versus VDD
fig, ax = plt.subplots(1, 3, figsize=(13, 4), sharey=True)
for a, (title, T) in zip(ax, conds):
    for c in cores:
        m = np.array([np.mean(data[(c, T, v)]) for v in vdds])
        s = np.array([np.std(data[(c, T, v)], ddof=1) for v in vdds])
        a.plot(vx, m, "-o", color=col[c], lw=2, label=c + " mean")
        a.plot(vx, m - 3 * s, "--", color=col[c], lw=1.5, label=c + " mean-3s")
        a.fill_between(vx, m - 3 * s, m + 3 * s, color=col[c], alpha=0.12)
    a.axhline(0, color="#555", lw=0.8)
    a.set_title(title); a.set_xlabel("VDD (V)"); a.grid(alpha=0.25)
ax[0].set_ylabel("hold SNM (mV)")
ax[0].legend(fontsize=8)
fig.suptitle("Hold SNM under mismatch (200 samples): mean, mean-3sigma, +/-3sigma band")
fig.tight_layout(); fig.savefig("mc_hold_vs_vdd.png", dpi=160)

# Figure 2: distributions at 0.5 V
fig, ax = plt.subplots(1, 3, figsize=(13, 3.8), sharex=True)
for a, (title, T) in zip(ax, conds):
    for c in cores:
        x = data[(c, T, "0.5")]
        a.hist(x, bins=np.arange(-5, 260, 6), color=col[c], alpha=0.6, label=c)
    a.axvline(0, color="#555", lw=0.8)
    a.set_title(title + ", VDD 0.5 V"); a.set_xlabel("hold SNM (mV)"); a.grid(alpha=0.25)
ax[0].set_ylabel("samples"); ax[0].legend(fontsize=8)
fig.tight_layout(); fig.savefig("mc_hold_hist_0p5.png", dpi=160)
print("wrote mc_hold_vs_vdd.png and mc_hold_hist_0p5.png")
