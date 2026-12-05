#!/usr/bin/env python3
"""run_leak.py : standby leakage of one cell (hold state, wordlines off, bitlines at VDD). No mismatch.
Writes results/leak_cell.csv with columns core,corner,temp,vdd,i_A  (total current drawn from the supplies).
Usage: python3 run_leak.py"""
import csv, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"; BUILD.mkdir(exist_ok=True)
(HERE / "results").mkdir(exist_ok=True)
VDDS = [0.4, 0.45, 0.5, 0.55, 0.6]
CONDS = [("tt", 27), ("tt", 85), ("sf", -40), ("fs", 125)]
N, P, NL = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8", "sky130_fd_pr__nfet_01v8_lvt"
# name: (pull-down W, pull-up W, pull-up L, access W, has read stack)
CORES = {"new 8T": (0.42, 0.42, 0.30, 0.42, True), "iso 6T": (1.06, 0.42, 0.15, 0.70, False)}

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def deck(name, corner, temp, lib):
    wn, wp, lp, wa, stack = CORES[name]
    s = f"""* standby leakage: {name}, {corner}, {temp} C
.lib "{lib}" {corner}
.temp {temp}
.options reltol=1e-4 gmin=1e-14
Vdd vdd 0 DC 0.4
Vbl bl 0 DC 0.4
Vblb blb 0 DC 0.4
Vrbl rbl 0 DC 0.4
XM1 q  qb 0   0   {N} w={wn} l=0.15
XM2 qb q  0   0   {N} w={wn} l=0.15
XM3 q  qb vdd vdd {P} w={wp} l={lp}
XM4 qb q  vdd vdd {P} w={wp} l={lp}
XM5 bl  0 q  0 {N} w={wa} l=0.15
XM6 blb 0 qb 0 {N} w={wa} l=0.15
"""
    if stack:
        s += f"XR1 n1  qb 0  0 {NL} w=0.42 l=0.15\nXR2 rbl 0  n1 0 {NL} w=0.42 l=0.15\n"
    s += """.nodeset v(q)=0.6 v(qb)=0
.control
foreach v 0.4 0.45 0.5 0.55 0.6
  alter Vdd = $v
  alter Vbl = $v
  alter Vblb = $v
  alter Vrbl = $v
  op
  let itot = -(vdd#branch + vbl#branch + vblb#branch + vrbl#branch)
  echo RES vdd=$v i=$&itot
end
.endc
.end
"""
    return s

def main():
    lib = libpath(); rows = []
    for name in CORES:
        for corner, temp in CONDS:
            tag = re.sub(r"[^a-z0-9]+", "_", name.lower()) + f"_{corner}_{temp}"
            path = BUILD / f"leak_{tag}.cir"
            path.write_text(deck(name, corner, temp, lib))
            out = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True).stdout
            (BUILD / f"leak_{tag}.log").write_text(out)
            got = 0
            for line in out.splitlines():
                if line.startswith("RES"):
                    kv = dict(p.split("=", 1) for p in line.split()[1:] if "=" in p)
                    try:
                        rows.append([name, corner, temp, kv["vdd"], f"{float(kv['i']):.4e}"]); got += 1
                    except (KeyError, ValueError):
                        pass
            print(f"{name:<8} {corner} {temp:>4} C : {got} values", flush=True)
    with open(HERE / "results" / "leak_cell.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["core", "corner", "temp", "vdd", "i_A"]); w.writerows(rows)
    print("\nI per cell (pA)   core / condition        " + "  ".join(f"{v:>7.2f}V" for v in VDDS))
    for name in CORES:
        for corner, temp in CONDS:
            vals = {float(r[3]): float(r[4]) for r in rows if r[0] == name and r[1] == corner and int(r[2]) == temp}
            print(f"  {name:<8} {corner} {temp:>4} C              " + "  ".join(f"{vals.get(v, float('nan')) * 1e12:8.2f}" for v in VDDS))
    print("\nwrote results/leak_cell.csv")

if __name__ == "__main__":
    main()
