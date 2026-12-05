#!/usr/bin/env python3
"""run_col.py : Phase 4 column-height study. Cells per read bitline N = 16..128, at 27C and 125C.
Usage: python3 run_col.py [corner]        e.g.  python3 run_col.py tt"""
import csv, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
VDDS = [0.40, 0.45, 0.50, 0.60]
NS = [16, 32, 64, 128]
TEMPS = [27, 125]
BASE_NS = {0.40: 1600.0, 0.45: 520.0, 0.50: 180.0, 0.60: 25.0}

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def run_one(corner, temp, v, n, lib):
    tstop = BASE_NS[v] * n / 32 * 3 + 20
    subs = dict(LIBPATH=lib, CORNER=corner, TEMP=str(temp), VDD=f"{v}", N=str(n),
                THR=f"{0.7 * v}", TSTOP=f"{tstop:.1f}n", TSTEP=f"{tstop / 4000:.4f}n")
    text = (HERE / "phase4_col.tmpl.cir").read_text()
    for k, s in subs.items():
        text = text.replace(f"@{k}@", s)
    name = f"col_{corner}_{temp}_{v}_{n}"
    (BUILD / f"{name}.cir").write_text(text)
    out = subprocess.run(["ngspice", "-b", str(BUILD / f"{name}.cir")],
                         capture_output=True, text=True).stdout
    (BUILD / f"{name}.log").write_text(out)
    d = {}
    for line in out.splitlines():
        if line.startswith("RES"):
            for p in line.split()[1:]:
                if "=" in p:
                    a, b = p.split("=", 1)
                    try:
                        d[a] = float(b)
                    except ValueError:
                        pass
    if "iread" not in d:
        print(f"  !! no results from {name} (see build/{name}.log)")
    return d

def main():
    corner = sys.argv[1] if len(sys.argv) > 1 else "tt"
    lib = libpath()
    rows = []
    for temp in TEMPS:
        res = {}
        for v in VDDS:
            for n in NS:
                print(f"running col {corner} {temp}C VDD={v} N={n} ...", flush=True)
                d = run_one(corner, temp, v, n, lib)
                res[(v, n)] = d
                rows.append(dict(corner=corner, temp=temp, vdd=v, n=n, iread=d.get("iread"),
                                 ileak=d.get("ileak"), tread=d.get("tread")))
        head = "  VDD  | " + " ".join(f"{'N=' + str(n):>9}" for n in NS)
        print(f"\n== Column height, corner {corner}, {temp}C ==")
        print(" read delay to 0.7*VDD (ns):\n" + head)
        for v in VDDS:
            cells = [res[(v, n)].get("tread") for n in NS]
            print(f" {v:4.2f}  | " + " ".join("        -" if t is None else f"{t * 1e9:9.1f}" for t in cells))
        print(" I_read / I_leak (selected cell current over worst-case bitline leakage):\n" + head)
        for v in VDDS:
            cells = []
            for n in NS:
                d = res[(v, n)]
                ok = d.get("iread") and d.get("ileak")
                cells.append(f"{d['iread'] / d['ileak']:9.1f}" if ok else "        -")
            print(f" {v:4.2f}  | " + " ".join(cells))
        print(" I_read (nA): " + "  ".join(f"{v}V: {res[(v, 32)].get('iread', float('nan')) * 1e9:.2f}"
                                           for v in VDDS))
    with open(HERE / "phase4_col.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\nwrote phase4_col.csv")

if __name__ == "__main__":
    main()
