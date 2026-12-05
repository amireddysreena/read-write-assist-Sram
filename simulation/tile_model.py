#!/usr/bin/env python3
"""tile_model.py : CACTI-style area / energy / delay model of one KV-cache tile, iso 6T against 8T.
Inputs : results/phase6_table.csv (NBL code and SNM per option and VDD), results/leak_cell.csv (standby leakage, optional).
Outputs: results/tile_table.csv, results/tile_report.txt, results/tile_energy.png
Usage  : python3 tile_model.py [results_dir]
Every constant marked ASSUMPTION is a placeholder to be replaced by layout or by a SPICE measurement."""
import csv, math, sys, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "results")
VDDS = [0.4, 0.45, 0.5, 0.55, 0.6]

# ---- the representative tile: one attention head chunk, INT8 keys ----
ROWS, COLS = 256, 512          # 256 tokens x (64 dims x 8 bit): one row = one token vector, written and read as a whole row
NSEG = 32                      # cells per local bitline segment (limit from the column-height study)

# ---- values taken from the SPICE decks ----
CPC, CW = 0.36, 5.0            # fF per cell on a bitline, wire per segment
CG, CWR_PER_BIT = 0.3, 8.0 / 128   # fF gate load per cell, row wire per bit
CC_UNIT, CUR_UNIT = 6.0, 2.5   # fF: NBL bank unit, RWL boost bank unit
DV6, DV8 = 0.100, 0.3          # bitline swing: 6T (V, assumed), 8T (fraction of VDD, from decks)
T_READ_8T_NS = {0.4: 1384.5, 0.45: 455.4, 0.5: 152.5, 0.6: 18.9}   # 8T read delay, tt 27 C, code 0 (Phase 3)
SPEEDUP = {0.4: 1.46, 0.45: 1.44, 0.5: 1.40, 0.6: 1.33}           # RWL boost at top code
RATIO_125C_AT_32 = 19.5        # I_read / I_leak at 0.4 V, 125 C, 32 cells (column-height study); scales as 1/N

# ---- ASSUMPTIONS (replace with layout / SPICE) ----
A_CELL_6TMIN = 1.5             # um^2, minimum 6T cell
PROXY = {"iso 6T": 7.36 / 5.52, "8T": 7.36 / 5.52}   # cell area relative to the minimum 6T (proxy formula): both 1.33
C_DEC_PER_ADDR_BIT = 4.0       # fF switched per row-address bit in the decoder
C_SA = 2.0                     # fF switched per sense amplifier per read
A_SA, A_WDRV = 30.0, 15.0      # um^2 per column: sense amp + precharge, write driver
A_ROWDRV = 10.0                # um^2 per row: wordline driver and decoder slice
MIM = 2.0                      # fF/um^2 for the assist capacitor banks

ser = lambda a, b: a * b / (a + b)

def table():
    p = RES / "phase6_table.csv"
    if not p.exists():
        sys.exit(f"missing {p} (run phase6_model.py first)")
    d = {}
    for r in csv.DictReader(open(p)):
        key = "iso 6T" if r["option"].startswith("iso") else ("8T" if "full-row" in r["option"] else None)
        if key:
            d[(key, round(float(r["vdd"]), 2))] = dict(code=int(r["nbl_code"]), snm=float(r["snm_m3s_mV"]), ok=r["write_ok"] == "True")
    return d

def leak():
    p = RES / "leak_cell.csv"
    d = {}
    if p.exists():
        for r in csv.DictReader(open(p)):
            core = "iso 6T" if r["core"].startswith("iso") else "8T"
            d[(core, r["corner"], int(r["temp"]), round(float(r["vdd"]), 2))] = float(r["i_A"])
    return d

def model(opt, V, code, nseg=NSEG):
    cbl = nseg * CPC + CW
    cwl6 = 2 * CG + CWR_PER_BIT
    crwl = CG + CWR_PER_BIT
    e_nbl = ser(code * CC_UNIT, cbl) * V**2 if code else 0.0
    dec = C_DEC_PER_ADDR_BIT * math.log2(ROWS) * V**2                      # fJ per row access
    ew = COLS * ((cbl + cwl6) * V**2 + e_nbl) + dec
    if opt == "iso 6T":
        er = COLS * (cbl * V * DV6 + cwl6 * V**2 + C_SA * V**2) + dec
    else:
        crow = COLS * CG + CWR_PER_BIT * COLS
        e_rwl = ser(7 * CUR_UNIT, crow) * V**2
        er = COLS * (cbl * V * (DV8 * V) + crwl * V**2 + C_SA * V**2) + e_rwl + dec
    return ew, er

def area(opt):
    cell = A_CELL_6TMIN * PROXY[opt]
    arr = ROWS * COLS * cell
    bank_nbl = 7 * CC_UNIT / MIM                                            # per column, designed for code 7
    bank_rwl = 7 * CUR_UNIT / MIM if opt == "8T" else 0.0                   # per row
    per = COLS * (A_SA + A_WDRV + bank_nbl) + ROWS * (A_ROWDRV + bank_rwl)
    return arr, per

rows, T, L = [], table(), leak()
for opt in ("iso 6T", "8T"):
    for V in VDDS:
        t = T.get((opt, V))
        if not t:
            continue
        ew, er = model(opt, V, t["code"])
        tread = T_READ_8T_NS.get(V)
        cyc = None if tread is None else tread / SPEEDUP[V]          # 8T cycle time at the top RWL code, tt 27 C
        lk = {}
        for cond in (("tt", 27), ("fs", 125)):
            i = L.get((opt, cond[0], cond[1], V))
            lk[cond] = None if (i is None or cyc is None) else ROWS * COLS * i * V * cyc * 1e-9 * 1e15   # fJ leaked by the tile in one cycle
        arr, per = area(opt)
        rows.append(dict(option=opt, vdd=V, nbl_code=t["code"], write_ok=t["ok"], snm_m3s_mV=t["snm"],
                         E_write_row_pJ=ew / 1000, E_read_row_pJ=er / 1000,
                         E_write_bit_fJ=ew / COLS, E_read_bit_fJ=er / COLS,
                         t_cycle_ns=cyc, leak_tt27_fJ_per_cycle=lk[("tt", 27)], leak_fs125_fJ_per_cycle=lk[("fs", 125)],
                         array_um2=arr, periph_um2=per, tile_um2=arr + per, periph_frac=per / (arr + per)))
with open(RES / "tile_table.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

f = lambda x, fmt="{:8.2f}": "       -" if x is None else fmt.format(x)
out = [f"Tile: {ROWS} rows x {COLS} columns = {ROWS*COLS/1024:.0f} Kb  (one row = one token vector of {COLS//8} INT8 values, written and read as a whole row)",
       f"Local bitline segments: {NSEG} cells ({ROWS//NSEG} per column), bitline cap {NSEG*CPC+CW:.1f} fF per segment", "",
       f"Column-height check: I_read/I_leak at 125 C and 0.4 V = {RATIO_125C_AT_32*32/NSEG:.1f} for {NSEG} cells (rule: at least 10); the largest segment that passes is {int(RATIO_125C_AT_32*32/10)} cells", "",
       f"{'option':<7}{'VDD':>5}{'code':>5}{'wr ok':>6}{'SNM-3s':>8}{'Ewr row pJ':>11}{'Erd row pJ':>11}{'Ewr/bit fJ':>11}{'Erd/bit fJ':>11}{'cycle ns':>10}{'leak tt fJ':>11}{'leak fs125 fJ':>14}"]
for r in rows:
    out.append(f"{r['option']:<7}{r['vdd']:>5.2f}{r['nbl_code']:>5d}{str(r['write_ok']):>6}{r['snm_m3s_mV']:>8.1f}{r['E_write_row_pJ']:>11.2f}{r['E_read_row_pJ']:>11.2f}"
               f"{r['E_write_bit_fJ']:>11.2f}{r['E_read_bit_fJ']:>11.2f}{f(r['t_cycle_ns'], '{:10.1f}')}{f(r['leak_tt27_fJ_per_cycle'], '{:11.1f}')}{f(r['leak_fs125_fJ_per_cycle'], '{:14.1f}')}")
a6, p6 = area("iso 6T"); a8, p8 = area("8T")
out += ["", f"Area (ASSUMED cell {A_CELL_6TMIN} um^2 for a minimum 6T, {MIM:g} fF/um^2 banks):",
        f"  iso 6T : array {a6:,.0f} + periphery {p6:,.0f} = {a6+p6:,.0f} um^2  ({100*p6/(a6+p6):.0f}% periphery)",
        f"  8T     : array {a8:,.0f} + periphery {p8:,.0f} = {a8+p8:,.0f} um^2  ({100*p8/(a8+p8):.0f}% periphery)",
        "  The two arrays are equal by construction (iso-area); the 8T periphery is larger by the RWL boost banks.",
        "  Cycle time = 8T read delay at the top RWL code, tt 27 C, used for both cells (the 6T read delay is not measured).",
        "  Leakage columns: energy leaked by the whole tile during one cycle. '-' = no leakage file or no delay at that VDD."]
open(RES / "tile_report.txt", "w").write("\n".join(out))
print("\n".join(out))

col = {"iso 6T": "#eb6834", "8T": "#2a78d6"}
fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
for opt in ("iso 6T", "8T"):
    rr = [r for r in rows if r["option"] == opt]
    ax[0].plot([r["vdd"] for r in rr], [r["E_write_row_pJ"] for r in rr], "-o", color=col[opt], label=f"{opt} write")
    ax[0].plot([r["vdd"] for r in rr], [r["E_read_row_pJ"] for r in rr], "--s", color=col[opt], label=f"{opt} read")
ax[0].set_xlabel("VDD (V)"); ax[0].set_ylabel("energy per row access (pJ)"); ax[0].set_title(f"{ROWS}x{COLS} tile: energy per row"); ax[0].grid(alpha=.25); ax[0].legend(fontsize=8)
for k, opt in enumerate(("iso 6T", "8T")):
    rr = [r for r in rows if r["option"] == opt]
    ax[1].bar([i + (0.2 if opt == "8T" else -0.2) for i in range(len(rr))], [100 * r["periph_frac"] for r in rr], 0.4, color=col[opt], label=opt)
ax[1].set_xticks(range(len(VDDS))); ax[1].set_xticklabels([f"{v:.2f}" for v in VDDS]); ax[1].set_xlabel("VDD (V)")
ax[1].set_ylabel("periphery share of tile area (%)"); ax[1].set_title("Area split (assumed periphery)"); ax[1].legend(fontsize=8); ax[1].grid(alpha=.25, axis="y")
fig.tight_layout(); fig.savefig(RES / "tile_energy.png", dpi=170)
print("\nwrote results/tile_table.csv, tile_report.txt, tile_energy.png")
