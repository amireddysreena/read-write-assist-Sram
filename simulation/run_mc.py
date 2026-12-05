#!/usr/bin/env python3
"""run_mc.py : Monte Carlo hold SNM with random mismatch (sky130 *_mm corners).
Each sample is a cell made of two independently randomized inverters (plus off access transistors).
Usage: python3 run_mc.py [samples] [seed]        e.g.  python3 run_mc.py 200 1"""
import csv, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from snm import snm

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
VDDS = ["0.4", "0.45", "0.5", "0.55", "0.6"]
N, P = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"
# name: (pull-down W, pull-up W, pull-up L, access W)
CORES = {"new 8T (PU L=0.30)": (0.42, 0.42, 0.30, 0.42), "iso 6T": (1.06, 0.42, 0.15, 0.70)}
CONDS = [("tt", 27), ("sf", -40), ("fs", 125)]

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def run_one(job):
    name, corner, temp, ns, seed, lib = job
    wn, wp, lp, wa = CORES[name]
    tag = re.sub(r"[^a-z0-9]+", "_", name.lower()) + f"_{corner}_{temp}"
    out = BUILD / f"mc_{tag}"
    for v in VDDS:
        f = pathlib.Path(f"{out}_{v}")
        if f.exists():
            f.unlink()
    deck = f"""* MC hold SNM: {name}, {corner}_mm, {temp} C
.lib "{lib}" {corner}_mm
.temp {temp}
.options reltol=1e-4 gmin=1e-14
Vdd vdd 0 DC 0.4
Vin in 0 DC 0
XN1 o1 in 0 0 {N} w={wn} l=0.15
XP1 o1 in vdd vdd {P} w={wp} l={lp}
XA1 vdd 0 o1 0 {N} w={wa} l=0.15
XN2 o2 in 0 0 {N} w={wn} l=0.15
XP2 o2 in vdd vdd {P} w={wp} l={lp}
XA2 vdd 0 o2 0 {N} w={wa} l=0.15
.control
set wr_singlescale
set appendwrite
setseed {seed}
repeat {ns}
  reset
  foreach v {' '.join(VDDS)}
    alter Vdd = $v
    dc Vin 0 $v 0.004
    wrdata {out}_$v v(o1) v(o2)
  end
end
.endc
.end
"""
    path = BUILD / f"mc_{tag}.cir"
    path.write_text(deck)
    log = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True).stdout
    (BUILD / f"mc_{tag}.log").write_text(log)
    res = {}
    for v in VDDS:
        f = pathlib.Path(f"{out}_{v}")
        if not f.exists():
            res[v] = np.array([])
            continue
        d = np.loadtxt(f)
        cuts = [0] + [i for i in range(1, len(d)) if d[i, 0] < d[i - 1, 0]] + [len(d)]
        res[v] = np.array([snm(d[a:b, 0], d[a:b, 1], d[a:b, 0], d[a:b, 2])[0] * 1e3
                           for a, b in zip(cuts[:-1], cuts[1:]) if b - a > 5])
    return (name, corner, temp), res

def main():
    ns = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    lib = libpath()
    jobs = [(n, c, T, ns, seed, lib) for n in CORES for c, T in CONDS]
    print(f"running {len(jobs)} Monte Carlo runs of {ns} samples each (seed {seed}) ...", flush=True)
    with ThreadPoolExecutor(max_workers=3) as ex:
        res = dict(ex.map(run_one, jobs))
    rows = []
    print("\n== Hold SNM with mismatch (mV).  zeros = samples that are not bistable ==")
    print(f" {'core':<20} {'corner':>6} {'T':>5} {'VDD':>5} | {'n':>4} {'mean':>7} {'sigma':>7} {'min':>7} {'mean-3s':>8} {'zeros':>6}")
    for (name, corner, temp), r in res.items():
        for v in VDDS:
            s = r[v]
            if len(s) == 0:
                print(f" {name:<20} {corner:>6} {temp:>5} {v:>5} |  no data (see build/*.log)")
                continue
            print(f" {name:<20} {corner:>6} {temp:>5} {v:>5} | {len(s):>4} {s.mean():7.1f} {s.std(ddof=1):7.1f} "
                  f"{s.min():7.1f} {s.mean() - 3 * s.std(ddof=1):8.1f} {int((s <= 0).sum()):>6}")
            rows += [[name, corner, temp, v, i, f"{x:.2f}"] for i, x in enumerate(s)]
    with open(HERE / "phase5_mc_hold.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["core", "corner", "temp", "vdd", "sample", "snm_mV"])
        w.writerows(rows)
    print("\nwrote phase5_mc_hold.csv")

if __name__ == "__main__":
    main()
