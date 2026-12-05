#!/usr/bin/env python3
"""run_corners.py : Phase 5 step 1. DC write trip and half-select trip over corners and temperature.
One cell per run. Usage: python3 run_corners.py"""
import csv, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
CORNERS = ["tt", "ss", "ff", "sf", "fs"]
TEMPS = [-40, 27, 125]
VDDS = [0.40, 0.45, 0.50, 0.60]
CELLS = {"min": ("0.42", "0.42"), "iso": ("1.06", "0.70")}
TESTS = {"wtrip": "phase2_wt1.tmpl.cir", "hs_trip": "phase4_hs1.tmpl.cir"}
NBL7 = {0.40: -170, 0.45: -190, 0.50: -211, 0.60: -250}

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def run_one(job):
    test, corner, temp, v, cell, lib = job
    wpd, wax = CELLS[cell]
    text = (HERE / TESTS[test]).read_text()
    text = text.replace('"@LIB@" tt', f'"{lib}" {corner}')
    for k, s in dict(TEMP=str(temp), VDD=f"{v}", HALF=f"{v / 2}", WPD=wpd, WAX=wax).items():
        text = text.replace(f"@{k}@", s)
    path = BUILD / f"c_{test}_{corner}_{temp}_{v}_{cell}.cir"
    path.write_text(text)
    out = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True).stdout
    m = re.search(rf"^{test}\s*=\s*([-+0-9.eE]+)", out, re.M)
    return job[:5], (float(m.group(1)) * 1e3 if m else None)

def main():
    lib = libpath()
    jobs = [(t, c, T, v, cell, lib) for t in TESTS for c in CORNERS for T in TEMPS
            for v in VDDS for cell in CELLS]
    print(f"running {len(jobs)} DC sweeps ...", flush=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = dict(ex.map(run_one, jobs))
    with open(HERE / "phase5_dc.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["test", "corner", "temp", "vdd", "cell", "mV"])
        for k, val in res.items():
            w.writerow(list(k) + [val])
    for cell in CELLS:
        print(f"\n== cell {cell}: write trip (mV) by corner and temperature. '<-300' = no write down to -300 mV ==")
        print(" corner  temp | " + " ".join(f"{v:>7.2f}V" for v in VDDS))
        for c in CORNERS:
            for T in TEMPS:
                vals = [res[("wtrip", c, T, v, cell)] for v in VDDS]
                print(f"  {c:<5} {T:>5} | " + " ".join("   <-300" if x is None else f"{x:8.0f}" for x in vals))
    print("\n== worst cases over all corners and temperatures ==")
    print(" cell  VDD | hardest write: trip mV (corner,T) | easiest half-select flip: mV (corner,T) | NBL code 7 mV")
    for cell in CELLS:
        for v in VDDS:
            wt = [(res[("wtrip", c, T, v, cell)], c, T) for c in CORNERS for T in TEMPS]
            hs = [(res[("hs_trip", c, T, v, cell)], c, T) for c in CORNERS for T in TEMPS]
            wt_w = min(wt, key=lambda x: -1e9 if x[0] is None else x[0])
            hs_ok = [x for x in hs if x[0] is not None]
            hs_w = max(hs_ok, key=lambda x: x[0]) if hs_ok else (None, "-", "-")
            a = "<-300" if wt_w[0] is None else f"{wt_w[0]:.0f}"
            b = "none to -500" if hs_w[0] is None else f"{hs_w[0]:.0f}"
            print(f"  {cell:<4} {v:.2f} | {a:>6} ({wt_w[1]},{wt_w[2]})".ljust(46)
                  + f"| {b:>6} ({hs_w[1]},{hs_w[2]})".ljust(42) + f"| {NBL7[v]}")
    print("\nwrote phase5_dc.csv")

if __name__ == "__main__":
    main()
