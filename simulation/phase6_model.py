#!/usr/bin/env python3
"""phase6_model.py : energy per bit, SNM/energy Pareto and CACTI-style tile model.
Reads the Monte Carlo CSVs in results/ (hold, read, half-select, write) - no new SPICE runs.
Usage: python3 phase6_model.py [results_dir]
Outputs: results/phase6_pareto.png, results/phase6_table.csv, results/phase6_tile.txt
All 'ASSUMPTION' constants below are first-order and can be edited."""
import csv, sys, collections, pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "results")
CONDS = [("tt", 27), ("sf", -40), ("fs", 125)]
WR_CONDS = CONDS + [("fs", -40)]
VDDS = ["0.4", "0.45", "0.5", "0.55", "0.6"]

# ---- array parameters (from the Phase 3/4 decks) ----
NCELL, CPC, CW = 32, 0.36, 5.0          # cells per column segment, fF per cell on a bitline, wire fF
NCOL, CG, CWR = 128, 0.3, 8.0           # columns per row, fF gate load per cell, row wire fF
CC_UNIT, CUR_UNIT = 6.0, 2.5            # fF: NBL bank unit, RWL boost bank unit
DV_READ_6T = 0.100                      # ASSUMPTION: 6T bitline swing before sensing (V)
DV_READ_8T = 0.3                        # fraction of VDD: RBL swing used in the decks (THR = 0.7 VDD)
GUARD_MV = 10.0                         # margin added to the required NBL depth
# NBL depth at code 7 versus VDD (measured at tt: 189/214/239/288 mV at 0.4/0.45/0.5/0.6 V) and code scaling
depth7 = lambda v: 189.0 + 495.0 * (v - 0.4)
depth = lambda c, v: depth7(v) * (0.106 + 0.894 * c / 7.0)
# measured read delay at code 0, tt, 27 C (ns) from Phase 3
T_READ_NS = {"0.4": 1384.5, "0.45": 455.4, "0.5": 152.5, "0.6": 18.9}
# area proxy (area_iso.py): each device costs (W + W0)
W0 = 0.5
a6 = lambda pd, ax, pu: 2*(pd+W0) + 2*(ax+W0) + 2*(pu+W0)
A6MIN, A8 = a6(.42, .42, .42), a6(.42, .42, .42) + 2*(.42+W0)
A6ISO = A8                              # iso-area 6T is sized to the 8T area by construction
CELL_UM2_6TMIN = 1.5                    # ASSUMPTION: area of a minimum 6T cell (um^2); replace with the Magic layout
MIM_FF_PER_UM2 = 2.0                    # ASSUMPTION: capacitor density for the assist banks

def load(fn):
    d = collections.defaultdict(list)
    p = RES / fn
    if not p.exists():
        sys.exit(f"missing {p}")
    for r in csv.DictReader(open(p)):
        core = "new" if r["core"].startswith("new") else "iso"
        d[(core, r["corner"], int(r["temp"]), r["vdd"])].append(float(r.get("snm_mV", r.get("trip_mV"))))
    return d

hold, read, hs, wr = load("mc_hold_200.csv"), load("mc_read_200.csv"), load("mc_hs_200.csv"), load("mc_write_200.csv")
m3 = lambda x: float(np.mean(x) - 3 * np.std(x, ddof=1))

def snm_worst(sets, v):
    return min(min(m3(s[(core, cn, T, v)]) for s, core in sets) for cn, T in CONDS)

def assist_need(core, v):
    need = 0.0
    for cn, T in WR_CONDS:
        x = np.array(wr[(core, cn, T, v)]); keep = x[x < float(v) * 1e3 - 0.01]
        if len(keep) >= 5:
            need = max(need, -m3(keep))
    return need

def pick_code(need, v):
    for c in range(8):
        if depth(c, float(v)) >= need + GUARD_MV:
            return c, True
    return 7, False

ser = lambda a, b: a * b / (a + b)
CBL = NCELL * CPC + CW
CWL6 = 2 * CG + CWR / NCOL
CRWL = CG + CWR / NCOL
def energies(opt, v, code):
    V = float(v)
    e_nbl = ser(code * CC_UNIT, CBL) * V**2 if code else 0.0
    if opt == "iso6T":
        ew = (CBL + CWL6) * V**2 + e_nbl
        er = CBL * V * DV_READ_6T + CWL6 * V**2
    else:
        ew = (CBL + CWL6) * V**2 + e_nbl
        crow = NCOL * CG + CWR
        e_rwl = ser(7 * CUR_UNIT, crow) * V**2 / NCOL
        er = CBL * V * (DV_READ_8T * V) + CRWL * V**2 + e_rwl
    return ew, er, e_nbl

OPTS = {
    "iso 6T (+NBL)":                ("iso6T", "iso", lambda v: snm_worst([(read, "iso"), (hold, "iso")], v)),
    "8T, full-row writes (+NBL,+RWL)": ("8T", "new", lambda v: snm_worst([(hold, "new")], v)),
    "8T, shared write WL (+NBL,+RWL)": ("8T", "new", lambda v: snm_worst([(hold, "new"), (hs, "new")], v)),
}
rows = []
for name, (kind, core, snmf) in OPTS.items():
    for v in VDDS:
        need = assist_need(core, v)
        code, ok = pick_code(need, v)
        ew, er, en = energies(kind, v, code)
        rows.append(dict(option=name, vdd=float(v), snm_m3s_mV=snmf(v), nbl_need_mV=need, nbl_code=code,
                         write_ok=ok, E_write_fJ=ew, E_read_fJ=er, E_avg_fJ=0.5 * (ew + er), E_nbl_fJ=en))
with open(RES / "phase6_table.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

print(f"{'option':<34}{'VDD':>5}{'SNM-3s':>8}{'need':>6}{'code':>5}{'wr ok':>6}{'Ewr':>7}{'Erd':>7}{'Eavg':>7}  (fJ/bit, mV)")
for r in rows:
    print(f"{r['option']:<34}{r['vdd']:>5.2f}{r['snm_m3s_mV']:>8.1f}{r['nbl_need_mV']:>6.0f}{r['nbl_code']:>5d}{str(r['write_ok']):>6}"
          f"{r['E_write_fJ']:>7.2f}{r['E_read_fJ']:>7.2f}{r['E_avg_fJ']:>7.2f}")

# ---- Pareto figure ----
col = ["#eb6834", "#2a78d6", "#1baf7a"]
fig, ax = plt.subplots(figsize=(7.5, 4.8))
for (name, _), c in zip(OPTS.items(), col):
    pts = [r for r in rows if r["option"] == name]
    ax.plot([p["E_avg_fJ"] for p in pts], [p["snm_m3s_mV"] for p in pts], "-", color=c, lw=1.6, label=name)
    for p in pts:
        ax.plot(p["E_avg_fJ"], p["snm_m3s_mV"], "o", color=c, mfc=c if p["write_ok"] else "white", ms=7)
        ax.annotate(f"{p['vdd']:.2f}", (p["E_avg_fJ"], p["snm_m3s_mV"]), textcoords="offset points", xytext=(5, 4), fontsize=7)
ax.axhline(0, color="#555", lw=0.8)
ax.set_xlabel("energy per bit, average of read and write (fJ)")
ax.set_ylabel("worst-case SNM, mean - 3 sigma over tt/sf/fs (mV)")
ax.set_title("SNM versus energy per bit (labels = VDD; hollow = write assist too weak)")
ax.grid(alpha=0.25); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(RES / "phase6_pareto.png", dpi=170)

# ---- CACTI-style tile summary ----
R, C = 128, 128
bits = R * C
out = [f"Tile: {R} rows x {C} columns = {bits} bits, local bitline segment = {NCELL} cells ({R // NCELL} segments per column)",
       f"Bitline cap per segment = {CBL:.1f} fF, write-WL cap per bit = {CWL6:.2f} fF, RWL cap per bit = {CRWL:.2f} fF", ""]
cell = {"iso 6T": A6ISO / A6MIN, "8T": A8 / A6MIN}
out.append("Relative cell area (proxy): min 6T = 1.00, 8T = %.2f, iso 6T = %.2f" % (cell["8T"], cell["iso 6T"]))
bank_um2 = 7 * CC_UNIT / MIM_FF_PER_UM2
cell_um2 = CELL_UM2_6TMIN * A8 / A6MIN
tile_um2 = bits * cell_um2
out.append(f"ASSUMED cell area: 8T/iso 6T = {cell_um2:.2f} um^2, tile array = {tile_um2:,.0f} um^2")
out.append(f"NBL bank (code 7, {MIM_FF_PER_UM2:g} fF/um^2 assumed) = {bank_um2:.1f} um^2 per column -> {C*bank_um2:,.0f} um^2 = {100*C*bank_um2/tile_um2:.1f}% of the array")
out.append("")
out.append(f"{'VDD':>5} {'8T Eword read (fJ)':>20} {'8T Eword write (fJ)':>21} {'read delay tt (ns)':>20}")
for v in VDDS:
    r8 = [r for r in rows if r["option"].startswith("8T, full") and r["vdd"] == float(v)][0]
    out.append(f"{float(v):>5.2f} {C * r8['E_read_fJ']:>20.1f} {C * r8['E_write_fJ']:>21.1f} {T_READ_NS.get(v, float('nan')):>20.1f}")
open(RES / "phase6_tile.txt", "w").write("\n".join(out))
print("\n" + "\n".join(out))
print("\nwrote results/phase6_pareto.png, phase6_table.csv, phase6_tile.txt")
