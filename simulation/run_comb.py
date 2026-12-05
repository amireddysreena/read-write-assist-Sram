#!/usr/bin/env python3
"""run_comb.py : NBL write then boosted read on a real 8T cell (one code drives both assists).
Usage: python3 run_comb.py [corner] [temp]      e.g.  python3 run_comb.py tt 27"""
import pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
VDDS = [0.40, 0.45, 0.50, 0.60]
SCALE = {0.40: 6.0, 0.45: 3.5, 0.50: 2.0, 0.60: 1.0}

def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)

def timing(v):
    f = SCALE[v]
    toff = 100 * f; tb = toff + 10; trel = tb + 150 * f; twloff = trel + 10
    t0 = twloff + 100 * f; toff2 = t0 + 150 * f; tb2 = toff2 + 5
    trel2 = tb2 + 1500 * f; tstop = trel2 + 10
    t = dict(TOFF=toff, TB=tb, TREL=trel, TWLOFF=twloff, T0=t0, T0M1=t0 - 1, TUP=t0,
             TOFF2=toff2, TB2=tb2, TBP2=tb2 + 0.1, TREL2=trel2, TSTOP=tstop, TSTOPM1=tstop - 1)
    return {k: f"{x:.1f}n" for k, x in t.items()}

def run_one(corner, v, temp, lib):
    text = (HERE / "phase3_comb.tmpl.cir").read_text()
    subs = dict(LIBPATH=lib, CORNER=corner, TEMP=str(temp), VDD=f"{v}", THR=f"{0.7 * v}")
    subs.update(timing(v))
    for k, s in subs.items():
        text = text.replace(f"@{k}@", s)
    left = set(re.findall(r"@[A-Z0-9]+@", text))
    if left:
        sys.exit(f"unfilled placeholders: {left}")
    name = f"comb_{corner}_{v}"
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

def num(x, scale, fmt="{:8.1f}"):
    return "       -" if x is None else fmt.format(x * scale)

def main():
    corner = sys.argv[1] if len(sys.argv) > 1 else "tt"
    temp = sys.argv[2] if len(sys.argv) > 2 else "27"
    lib = libpath()
    for v in VDDS:
        print(f"running comb {corner} VDD={v} ...", flush=True)
        r = run_one(corner, v, temp, lib)
        print(f"== VDD={v}  ({corner}, {temp}C): write 0 with NBL, then boosted read ==")
        print("code | WBLmin mV | write | Q after read mV | Q bump mV | QB min mV | tread ns | Ewr fJ | Erd fJ")
        for c in range(8):
            d = r.get(c, {})
            qw = d.get("q_w")
            ok = qw is not None and qw < 0.5 * v
            tread = d.get("tread") if ok else None
            print(f"  {c}  | {num(d.get('wbl_min'), 1e3)}  | {'OK  ' if ok else 'FAIL'}  | "
                  f"{num(d.get('q_r'), 1e3)}        | {num(d.get('q_bump'), 1e3)}  | "
                  f"{num(d.get('qb_min'), 1e3)}  | {num(tread, 1e9)} | "
                  f"{num(d.get('ewr'), 1e15, '{:6.1f}')} | {num(d.get('erd'), 1e15, '{:6.1f}')}")
        print()

if __name__ == "__main__":
    main()
