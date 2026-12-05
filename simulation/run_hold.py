#!/usr/bin/env python3
"""run_hold.py : hold SNM of candidate cell cores over the five corners (27 C by default).
Each core is one inverter plus its off access transistor (bitline at VDD), as in phase2.cir.
Usage: python3 run_hold.py [temp]"""
import pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from snm import snm

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
CORNERS = ["tt", "ss", "ff", "sf", "fs"]
VDDS = [0.40, 0.45, 0.50]
N, P = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"
# name: (pull-down model, W, pull-up model, W, L, access W)
CORES = {
    "min (8T core now)": (N, 0.42, P, 0.42, 0.15, 0.42),
    "iso 6T":            (N, 1.06, P, 0.42, 0.15, 0.70),
    "wide PD 0.84":      (N, 0.84, P, 0.42, 0.15, 0.42),
    "long PU L=0.5":     (N, 0.42, P, 0.42, 0.50, 0.42),
    "LVT PD":            (N + "_lvt", 0.42, P, 0.42, 0.15, 0.42),
    "HVT PU":            (N, 0.42, P + "_hvt", 0.42, 0.15, 0.42),
}

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def run_one(job):
    name, corner, v, temp, lib = job
    nm, wn, pm, wp, lp, wa = CORES[name]
    tag = re.sub(r"[^a-z0-9]+", "_", name.lower()) + f"_{corner}_{v}"
    out = BUILD / f"hold_{tag}.txt"
    if out.exists():
        out.unlink()
    deck = f"""* hold VTC: {name}, {corner}, {v} V
.lib "{lib}" {corner}
.temp {temp}
.options reltol=1e-4 gmin=1e-14
Vdd vdd 0 DC {v}
Vin in 0 DC 0
XN o in 0 0 {nm} w={wn} l=0.15
XP o in vdd vdd {pm} w={wp} l={lp}
XA vdd 0 o 0 {N} w={wa} l=0.15
.control
set wr_singlescale
dc Vin 0 {v} 0.002
wrdata {out} v(o)
.endc
.end
"""
    path = BUILD / f"hold_{tag}.cir"
    path.write_text(deck)
    subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True)
    if not out.exists():
        return (name, corner, v), None
    d = np.loadtxt(out)
    return (name, corner, v), snm(d[:, 0], d[:, 1])[0] * 1e3

def main():
    temp = sys.argv[1] if len(sys.argv) > 1 else "27"
    lib = libpath()
    jobs = [(n, c, v, temp, lib) for n in CORES for c in CORNERS for v in VDDS]
    print(f"running {len(jobs)} VTC sweeps at {temp} C ...", flush=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = dict(ex.map(run_one, jobs))
    for v in VDDS:
        print(f"\n== Hold SNM (mV) at VDD = {v} V, {temp} C.  0 = not bistable, 'fail' = model error ==")
        print(f" {'core':<18} | " + " ".join(f"{c:>6}" for c in CORNERS) + " |  worst")
        for n in CORES:
            vals = [res[(n, c, v)] for c in CORNERS]
            cells = " ".join("  fail" if x is None else f"{x:6.1f}" for x in vals)
            good = [x for x in vals if x is not None]
            worst = f"{min(good):6.1f}" if len(good) == len(vals) else "     -"
            print(f" {n:<18} | {cells} | {worst}")

if __name__ == "__main__":
    main()
