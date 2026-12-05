#!/usr/bin/env python3
"""run_mc_write.py : Monte Carlo DC write trip voltage with random mismatch (sky130 *_mm corners).
Full 6-transistor cell per sample, all six devices randomized. WL = VDD, BLB = VDD, BL swept from VDD down to -0.3 V.
Trip = BL voltage at which Q falls through VDD/2 (higher = easier write). No flip down to -0.3 V is counted as a failure.
Usage: python3 run_mc_write.py [samples] [seed]"""
import csv, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
VDDS = ["0.4", "0.45", "0.5", "0.55", "0.6"]
N, P = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"
CORES = {"new 8T (PU L=0.30)": (0.42, 0.42, 0.30, 0.42), "iso 6T": (1.06, 0.42, 0.15, 0.70)}
CONDS = [("tt", 27), ("fs", 125), ("fs", -40), ("sf", -40)]
FLOOR = -300.0   # mV, value recorded when the cell never flips

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def run_one(job):
    name, corner, temp, ns, seed, lib = job
    wn, wp, lp, wa = CORES[name]
    tag = re.sub(r"[^a-z0-9]+", "_", name.lower()) + f"_{corner}_{temp}"
    out = BUILD / f"mcw_{tag}"
    for v in VDDS:
        f = pathlib.Path(f"{out}_{v}")
        if f.exists():
            f.unlink()
    deck = f"""* MC write trip: {name}, {corner}_mm, {temp} C
.lib "{lib}" {corner}_mm
.temp {temp}
.options reltol=1e-4 gmin=1e-14
Vdd vdd 0 DC 0.4
Vbl bl 0 DC 0.4
XM1 q  qb 0   0   {N} w={wn} l=0.15
XM2 qb q  0   0   {N} w={wn} l=0.15
XM3 q  qb vdd vdd {P} w={wp} l={lp}
XM4 qb q  vdd vdd {P} w={wp} l={lp}
XM5 bl  vdd q  0  {N} w={wa} l=0.15
XM6 vdd vdd qb 0  {N} w={wa} l=0.15
.nodeset v(q)=0.6 v(qb)=0
.control
set wr_singlescale
set appendwrite
setseed {seed}
repeat {ns}
  reset
  foreach v {' '.join(VDDS)}
    alter Vdd = $v
    dc Vbl $v -0.3 -0.004
    wrdata {out}_$v v(q)
  end
end
.endc
.end
"""
    path = BUILD / f"mcw_{tag}.cir"
    path.write_text(deck)
    log = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True).stdout
    (BUILD / f"mcw_{tag}.log").write_text(log)
    res = {}
    for v in VDDS:
        f = pathlib.Path(f"{out}_{v}")
        if not f.exists():
            res[v] = (np.array([]), 0)
            continue
        d = np.loadtxt(f)
        cuts = [0] + [i for i in range(1, len(d)) if d[i, 0] > d[i - 1, 0]] + [len(d)]
        trips, unstable = [], 0
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a < 5:
                continue
            x, q = d[a:b, 0], d[a:b, 1]
            half = 0.5 * float(v)
            if q[0] < half:                 # cell not holding 1 before the sweep starts
                unstable += 1; trips.append(float(v) * 1e3)
                continue
            below = np.nonzero(q < half)[0]
            if len(below) == 0:
                trips.append(FLOOR)
            else:
                i = below[0]
                xt = x[i - 1] + (half - q[i - 1]) * (x[i] - x[i - 1]) / (q[i] - q[i - 1])
                trips.append(xt * 1e3)
        res[v] = (np.array(trips), unstable)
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
    print("\n== DC write trip with mismatch (mV; higher = easier). noflip = never flips down to -300 mV; unst = cell not holding 1 ==")
    print(f" {'core':<20} {'corner':>6} {'T':>5} {'VDD':>5} | {'n':>4} {'mean':>7} {'sigma':>7} {'min':>7} {'mean-3s':>8} {'noflip':>6} {'unst':>5} {'assist@-3s':>11}")
    for (name, corner, temp), r in res.items():
        for v in VDDS:
            s, uns = r[v]
            if len(s) == 0:
                print(f" {name:<20} {corner:>6} {temp:>5} {v:>5} |  no data (see build/mcw_*.log)")
                continue
            m3 = s.mean() - 3 * s.std(ddof=1)
            print(f" {name:<20} {corner:>6} {temp:>5} {v:>5} | {len(s):>4} {s.mean():7.1f} {s.std(ddof=1):7.1f} "
                  f"{s.min():7.1f} {m3:8.1f} {int((s <= FLOOR).sum()):>6} {uns:>5} {max(0.0, -m3):11.1f}")
            rows += [[name, corner, temp, v, i, f"{x:.2f}"] for i, x in enumerate(s)]
    with open(HERE / "phase5_mc_write.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["core", "corner", "temp", "vdd", "sample", "trip_mV"])
        w.writerows(rows)
    print("\nwrote phase5_mc_write.csv")

if __name__ == "__main__":
    main()
