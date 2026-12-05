#!/usr/bin/env python3
"""run_phase3.py : run the Phase 3 assist-circuit decks over VDD (and corners) and summarize.

Usage (in ~/sram, with phase2.cir and the three phase3_*.tmpl.cir files):
    python3 run_phase3.py nbl            # NBL driver only, TT, 27C
    python3 run_phase3.py write tt,ss,sf # NBL + cells + replica, three corners
    python3 run_phase3.py rwl tt
    python3 run_phase3.py all tt,ss,ff,sf,fs 27

The sky130 library path is read from the .lib line of phase2.cir.
Timing is scaled per VDD (SCALE) because subthreshold circuits are slow; check the warnings.
"""
import csv
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)

VDDS = [0.40, 0.45, 0.50, 0.60]
SCALE = {0.40: 6.0, 0.45: 3.5, 0.50: 2.0, 0.60: 1.0}
C_RBL = 32 * 0.5e-15 + 5e-15            # keep in sync with Ncell, Cpc, Cw in the rwl template


def libpath():
    txt = (HERE / "phase2.cir").read_text()
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', txt, re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)


def ns(x):
    return f"{x:.1f}n"


def timing(deck, vdd):
    f = SCALE[vdd]
    if deck in ("nbl", "write"):
        toff = 100 * f
        tb = toff + 10
        trel = tb + 150 * f
        tstop = trel + 100 * f
        t = dict(TOFF=toff, TB=tb, TBM1=tb - 1, TREL=trel, TWLOFF=trel + 10,
                 TSTOP=tstop, TSTOPM1=tstop - 1)
    else:
        tup = 20
        toff = tup + 150 * f
        tb = toff + 5
        trel = tb + 1500 * f
        t = dict(TUP=tup, TOFF=toff, TB=tb, TBM1=tb - 1, TBP=tb + 0.1,
                 TREL=trel, TSTOP=trel + 10)
    return {k: ns(v) for k, v in t.items()}


def run_one(deck, corner, vdd, temp, lib):
    text = (HERE / f"phase3_{deck}.tmpl.cir").read_text()
    subs = dict(LIBPATH=lib, CORNER=corner, TEMP=str(temp), VDD=f"{vdd}",
                HALF=f"{0.5 * vdd}", THR=f"{0.7 * vdd}")
    subs.update(timing(deck, vdd))
    for k, v in subs.items():
        text = text.replace(f"@{k}@", v)
    name = f"{deck}_{corner}_{vdd}"
    (BUILD / f"{name}.cir").write_text(text)
    out = subprocess.run(["ngspice", "-b", str(BUILD / f"{name}.cir")],
                         capture_output=True, text=True).stdout
    (BUILD / f"{name}.log").write_text(out)
    rows = {}
    for line in out.splitlines():
        if not line.startswith("RES"):
            continue
        kv = {}
        for p in line.split()[1:]:
            if "=" in p:
                a, b = p.split("=", 1)
                try:
                    kv[a] = float(b)
                except ValueError:
                    pass
        if "code" in kv:
            rows.setdefault(int(kv["code"]), {}).update(kv)
    if not rows:
        print(f"  !! no results from {name} (see build/{name}.log)")
    return rows


def f1(x, fmt="{:7.1f}"):
    return "      -" if x is None else fmt.format(x)


def summarize_nbl(res, corner):
    print(f"\n== NBL driver, corner {corner}: achieved dV_NBL (mV) vs trim code ==")
    print("  VDD  | " + " ".join(f"{c:>7d}" for c in range(8)))
    for v in VDDS:
        r = res.get(v, {})
        print(f" {v:4.2f}  | " + " ".join(f1(r.get(c, {}).get("dv_mv")) for c in range(8)))
    print("  boost energy above code 0 (fJ):")
    for v in VDDS:
        r = res.get(v, {})
        e0 = r.get(0, {}).get("eboost")
        cells = []
        for c in range(8):
            e = r.get(c, {}).get("eboost")
            cells.append(f1(None if e is None or e0 is None else (e - e0) * 1e15))
        print(f" {v:4.2f}  | " + " ".join(cells))
    for v in VDDS:
        for c, d in res.get(v, {}).items():
            if d.get("wbl_pre") is not None and d["wbl_pre"] > 0.03:
                print(f"  warning: VDD={v} WBL not settled to 0 before boost "
                      f"({d['wbl_pre']*1e3:.0f} mV); increase timing scale")
                break


def mincode(rows, key, vdd):
    for c in range(8):
        val = rows.get(c, {}).get(key)
        if val is not None and val < 0.5 * vdd:
            return c
    return None


def summarize_write(res, corner):
    print(f"\n== Write with NBL, corner {corner}: minimum trim code that flips the cell ==")
    print("  VDD  | 6T-min/8T | 6T-iso | replica | replica conservative? | wbl_min(mV) | vgs_max(V)")
    for v in VDDS:
        r = res.get(v, {})
        cm, ci, cr = mincode(r, "qa", v), mincode(r, "qb", v), mincode(r, "qr", v)
        need = [c for c in (cm, ci) if c is not None]
        if cr is None:
            cons = "replica never flips"
        elif not need:
            cons = "main cells never flip"
        else:
            cons = "OK" if cr >= max(need) else "NO (replica too easy)"
        c_show = cr if cr is not None else 7
        d = r.get(c_show, {})
        wm = d.get("wbl_min")
        flag = "  <-- below -300 mV" if wm is not None and wm < -0.3 else ""
        print(f" {v:4.2f}  | {str(cm):>9} | {str(ci):>6} | {str(cr):>7} | {cons:<22} | "
              f"{f1(None if wm is None else wm*1e3)} | {f1(d.get('vgs_max'), '{:8.2f}')}{flag}")


def summarize_rwl(res, corner):
    print(f"\n== RWL boost, corner {corner} ==")
    print("  achieved dV_RWL (mV) vs trim code:")
    for v in VDDS:
        r = res.get(v, {})
        print(f" {v:4.2f}  | " + " ".join(f1(r.get(c, {}).get("dv_mv")) for c in range(8)))
    print("  read delay from boost to RBL=0.7*VDD (ns); speedup vs code 0 in brackets:")
    for v in VDDS:
        r = res.get(v, {})
        t0 = r.get(0, {}).get("tread")
        out = []
        for c in range(8):
            t = r.get(c, {}).get("tread")
            if t is None:
                out.append("      -")
            else:
                sp = f"({t0 / t:.1f}x)" if t0 else ""
                out.append(f"{t*1e9:6.1f}{sp}")
        print(f" {v:4.2f}  | " + " ".join(out))
    print("  boost-window energy above code 0 (fJ):")
    for v in VDDS:
        r = res.get(v, {})
        e0 = r.get(0, {}).get("eb")
        cells = []
        for c in range(8):
            e = r.get(c, {}).get("eb")
            cells.append(f1(None if e is None or e0 is None else (e - e0) * 1e15))
        print(f" {v:4.2f}  | " + " ".join(cells))
    for v in VDDS:
        d = res.get(v, {}).get(0, {})
        if d.get("rwl_pre") is not None and d["rwl_pre"] < 0.95 * v:
            print(f"  warning: VDD={v} RWL only reached {d['rwl_pre']:.3f} V before the boost; "
                  "increase timing scale")


SUMMARY = dict(nbl=summarize_nbl, write=summarize_write, rwl=summarize_rwl)


def main():
    deck = sys.argv[1] if len(sys.argv) > 1 else "nbl"
    corners = (sys.argv[2] if len(sys.argv) > 2 else "tt").split(",")
    temp = sys.argv[3] if len(sys.argv) > 3 else "27"
    decks = ["nbl", "write", "rwl"] if deck == "all" else [deck]
    lib = libpath()
    for d in decks:
        allrows = []
        for corner in corners:
            res = {}
            for v in VDDS:
                print(f"running {d} {corner} VDD={v} ...", flush=True)
                res[v] = run_one(d, corner, v, temp, lib)
                for code, kv in res[v].items():
                    allrows.append(dict(deck=d, corner=corner, temp=temp, **kv))
            SUMMARY[d](res, corner)
        if allrows:
            keys = sorted({k for r in allrows for k in r})
            with open(HERE / f"phase3_{d}.csv", "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=keys)
                w.writeheader()
                w.writerows(allrows)
            print(f"\nwrote phase3_{d}.csv")


if __name__ == "__main__":
    main()
