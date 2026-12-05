import os, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)
ROWS, COLS = int(os.environ.get("ROWS", 8)), int(os.environ.get("COLS", 4))   # array size
WR, RD = ROWS // 2 - 1, ROWS // 2 + 1    # row written, row read afterwards
TARGET = [c % 2 for c in range(COLS)]    # data written into row WR
INIT = {r: [(r + c) % 2 for c in range(COLS)] for r in range(ROWS)}
INIT[WR] = [1 - t for t in TARGET]       # every bit of the written row must flip
INIT[RD] = [1 - (c // 2) % 2 for c in range(COLS)]
SCALE = {0.40: 6.0, 0.45: 3.5, 0.50: 2.0, 0.55: 1.4, 0.60: 1.0}
NROW, NCOL, NSEG = 128, 128, 32          # same bitline / wordline loads as the single-cell tests
CJ, CWIRE, CG, CWR, CPC, CW, CU, CUR = 0.3e-15, 10e-15, 0.3e-15, 8e-15, 0.36e-15, 5e-15, 6e-15, 2.5e-15

HEAD = """* array {ROWS}x{COLS}: full-row NBL write, then boosted reads
.lib "{lib}" {corner}
.temp {temp}
.options reltol=1e-4 gmin=1e-14
.param L=0.15
.func ramp(t,t0,tr) {{min(max((t-t0)/tr,0),1)}}
.subckt rstack QB RWL RBL vss mult=1 Wr=0.42
XR1 n1  QB  vss vss sky130_fd_pr__nfet_01v8_lvt w={{Wr}} l={{L}} m={{mult}}
XR2 RBL RWL n1  vss sky130_fd_pr__nfet_01v8_lvt w={{Wr}} l={{L}} m={{mult}}
.ends
.subckt cell8t wbl wblb wwl rwl rbl vs
XM1 q  qb 0  0  sky130_fd_pr__nfet_01v8 w=0.42 l={{L}}
XM2 qb q  0  0  sky130_fd_pr__nfet_01v8 w=0.42 l={{L}}
XM3 q  qb vs vs sky130_fd_pr__pfet_01v8 w=0.42 l=0.30
XM4 qb q  vs vs sky130_fd_pr__pfet_01v8 w=0.42 l=0.30
XM5 wbl  wwl q  0 sky130_fd_pr__nfet_01v8 w=0.42 l={{L}}
XM6 wblb wwl qb 0 sky130_fd_pr__nfet_01v8 w=0.42 l={{L}}
XRS qb rwl rbl 0 rstack
.ends
Vdd vdd 0 DC {vdd}
Es  vs 0 vdd 0 1
.model swm sw vt=0.5 vh=0.1 ron=10 roff=1e12
"""
INV = [(4, 2), (8, 4), (16, 8)]          # (PMOS W, NMOS W) of the three bank inverters, units 1, 2, 4


def timing(v):
    f = SCALE[v]
    t = {}
    t["toff"] = 100 * f; t["tb"] = t["toff"] + 10; t["trel"] = t["tb"] + 150 * f
    t["twloff"] = t["trel"] + 10; t["t0"] = t["twloff"] + 100 * f
    for k, start in ((1, t["t0"]), (2, None)):
        if k == 2:
            start = t["tpre1"] + 100 * f
        t[f"up{k}"] = start; t[f"off{k}"] = start + 150 * f; t[f"b{k}"] = t[f"off{k}"] + 5
        t[f"rel{k}"] = t[f"b{k}"] + 600 * f; t[f"rs{k}"] = t[f"rel{k}"] + 10
        if k == 1:
            t["tpre1"] = t["rs1"] + 20
    t["stop"] = t["rs2"] + 10
    return t


def netlist(lib, corner, temp, v, code):
    t = timing(v)
    n = lambda x: f"{x:.1f}n"
    bits = [(code >> k) & 1 for k in range(3)]
    L = [HEAD.format(ROWS=ROWS, COLS=COLS, lib=lib, corner=corner, temp=temp, vdd=v)]
    L.append("Vhold hold 0 DC 1\nVpw prew 0 PWL(0 1 5n 1 5.1n 0)")
    L.append(f"Bwen wen 0 V = v(vdd)*(ramp(time,10n,1n)-ramp(time,{n(t['toff'])},1n))")
    L.append(f"Vpr prer 0 PWL(0 1 {n(t['b1'])} 1 {n(t['b1'] + 0.1)} 0 {n(t['tpre1'])} 0 {n(t['tpre1'] + 0.1)} 1 "
             f"{n(t['b2'])} 1 {n(t['b2'] + 0.1)} 0)")
    for r in range(ROWS):                                        # cells, initial state
        for c in range(COLS):
            L.append(f"Xc_{r}_{c} wbl{c} wblb{c} wwl{r} rwl{r} rbl{c} vs cell8t")
            q = INIT[r][c]
            L.append(f".nodeset v(xc_{r}_{c}.q)={v * q:.2f} v(xc_{r}_{c}.qb)={v * (1 - q):.2f}")
    for r in range(ROWS):                                        # row side
        L.append(f"Crwl{r} rwl{r} 0 {(NCOL - COLS) * CG + CWR:.4e}")
        L.append(f"XDP{r} rwl{r} gp{r} vs vs sky130_fd_pr__pfet_01v8 w=20 l={{L}}")
        L.append(f"XDR{r} rwl{r} gn{r} 0 0 sky130_fd_pr__nfet_01v8 w=2 l={{L}}")
        if r == WR:
            L.append(f"Bwwl{r} wwl{r} 0 V = v(vdd)*(ramp(time,20n,1n)-ramp(time,{n(t['twloff'])},1n))")
        else:
            L.append(f"Vwwl{r} wwl{r} 0 DC 0")
        k = 1 if r == WR else 2 if r == RD else 0
        if k:
            L.append(f"Bgn{r} gn{r} 0 V = v(vdd)*(1-ramp(time,{n(t[f'up{k}'])},1n)+ramp(time,{n(t[f'rs{k}'])},1n))")
            L.append(f"Bgp{r} gp{r} 0 V = v(vdd)*(1-ramp(time,{n(t[f'up{k}'])},1n)+ramp(time,{n(t[f'off{k}'])},1n))")
        else:
            L.append(f"Vgn{r} gn{r} 0 DC {v}\nVgp{r} gp{r} 0 DC {v}")
        for i in range(3):
            L.append(f"Cb{r}_{i} rwl{r} bq{r}_{i} {(2 ** i) * CUR:.4e}")
            if k and bits[i]:
                L.append(f"Bir{r}_{i} ir{r}_{i} 0 V = v(vdd)*(1-(ramp(time,{n(t[f'b{k}'])},1n)-ramp(time,{n(t[f'rel{k}'])},1n)))")
            else:
                L.append(f"Vir{r}_{i} ir{r}_{i} 0 DC {v}")
            L.append(f"XPr{r}_{i} bq{r}_{i} ir{r}_{i} vs vs sky130_fd_pr__pfet_01v8 w={INV[i][0]} l={{L}}")
            L.append(f"XNr{r}_{i} bq{r}_{i} ir{r}_{i} 0 0 sky130_fd_pr__nfet_01v8_lvt w={INV[i][1]} l={{L}}")
    for c in range(COLS):                                        # column side
        lo, hi = (f"wbl{c}", f"wblb{c}") if TARGET[c] == 0 else (f"wblb{c}", f"wbl{c}")
        cwb = (NROW - ROWS) * CJ + CWIRE
        L.append(f"Cwbl{c} wbl{c} 0 {cwb:.4e}\nCwblb{c} wblb{c} 0 {cwb:.4e}")
        L.append(f"Sh{c} vs {hi} hold 0 swm\nSp{c} vs {lo} prew 0 swm")
        L.append(f"XDN{c} {lo} wen 0 0 sky130_fd_pr__nfet_01v8_lvt w=10 l={{L}}")
        for i in range(3):
            L.append(f"Cc{c}_{i} {lo} bp{c}_{i} {(2 ** i) * CU:.4e}")
            L.append(f"Bin{c}_{i} in{c}_{i} 0 V = v(vdd)*{bits[i]}*(ramp(time,{n(t['tb'])},1n)-ramp(time,{n(t['trel'])},1n))")
            L.append(f"XPi{c}_{i} bp{c}_{i} in{c}_{i} vs vs sky130_fd_pr__pfet_01v8 w={INV[i][0]} l={{L}}")
            L.append(f"XNi{c}_{i} bp{c}_{i} in{c}_{i} 0 0 sky130_fd_pr__nfet_01v8_lvt w={INV[i][1]} l={{L}}")
        L.append(f"Cbl{c} rbl{c} 0 {NSEG * CPC + CW:.4e}\nSr{c} vs rbl{c} prer 0 swm")
        L.append(f"XRL{c} vs 0 rbl{c} 0 rstack m={NSEG - ROWS}")
    thr = f"{0.7 * v:.3f}"
    C = [".control", f"tran 0.5n {n(t['stop'])}"]
    for r in range(ROWS):
        for c in range(COLS):
            nd = f"v(xc_{r}_{c}.q)"
            C.append(f"meas tran qf_{r}_{c} find {nd} at={n(t['stop'] - 1)}")
            if r == WR:
                C.append(f"meas tran qw_{r}_{c} find {nd} at={n(t['t0'] - 1)}")
            else:
                C.append(f"meas tran dq_{r}_{c} {'min' if INIT[r][c] else 'max'} {nd} from=1n to={n(t['stop'])}")
    for c in range(COLS):
        lo = f"wbl{c}" if TARGET[c] == 0 else f"wblb{c}"
        C.append(f"meas tran wmin_{c} min v({lo}) from={n(t['tb'])} to={n(t['trel'])}")
        C.append(f"meas tran rb1_{c} find v(rbl{c}) at={n(t['rel1'] - 1)}")
        C.append(f"meas tran rb2_{c} find v(rbl{c}) at={n(t['rel2'] - 1)}")
        C.append(f"meas tran td1_{c} trig v(prer) val=0.5 fall=1 targ v(rbl{c}) val={thr} fall=1")
        C.append(f"meas tran td2_{c} trig v(prer) val=0.5 fall=1 targ v(rbl{c}) val={thr} fall=1 td={n(t['tpre1'] + 1)}")
    C += ["let pwr = -es#branch*v(vs)",
          f"meas tran ewr integ pwr from=0 to={n(t['t0'])}",
          f"meas tran erd1 integ pwr from={n(t['t0'])} to={n(t['up2'])}",
          f"meas tran erd2 integ pwr from={n(t['up2'])} to={n(t['stop'])}"]
    names = [f"qf_{r}_{c}" for r in range(ROWS) for c in range(COLS)]
    names += [f"qw_{WR}_{c}" for c in range(COLS)]
    names += [f"dq_{r}_{c}" for r in range(ROWS) if r != WR for c in range(COLS)]
    for c in range(COLS):
        names += [f"wmin_{c}", f"rb1_{c}", f"rb2_{c}", f"td1_{c}", f"td2_{c}"]
    names += ["ewr", "erd1", "erd2"]
    C += [f"echo RES {nm} $&{nm}" for nm in names]
    C += [".endc", ".end"]
    return "\n".join(L + C) + "\n"


def libpath():
    m = re.search(r'^\.lib\s+"?([^"\s]+)"?', (HERE / "phase2.cir").read_text(), re.M)
    if not m:
        sys.exit("could not find the .lib line in phase2.cir")
    return m.group(1)


def simulate(corner, temp, v, code):
    name = f"array_{ROWS}x{COLS}_{corner}_{temp}_{v}_c{code}"
    (BUILD / f"{name}.cir").write_text(netlist(libpath(), corner, temp, v, code))
    out = subprocess.run(["ngspice", "-b", str(BUILD / f"{name}.cir")], capture_output=True, text=True).stdout
    (BUILD / f"{name}.log").write_text(out)
    R = {}
    for line in out.splitlines():
        p = line.split()
        if len(p) == 3 and p[0] == "RES":
            try:
                R[p[1]] = float(p[2])
            except ValueError:
                pass
    if not R:
        return None
    g = R.get
    bit = lambda x: None if x is None else int(x > 0.5 * v)
    wr = [bit(g(f"qw_{WR}_{c}")) for c in range(COLS)]
    bad = sum(bit(g(f"qf_{r}_{c}")) != (TARGET if r == WR else INIT[r])[c] for r in range(ROWS) for c in range(COLS))
    dist = max(((v - g(f"dq_{r}_{c}")) if INIT[r][c] else g(f"dq_{r}_{c}")) for r in range(ROWS) if r != WR
               for c in range(COLS) if g(f"dq_{r}_{c}") is not None)
    rd = all(bit(g(f"rb{k}_{c}")) == e[c] for k, e in ((1, TARGET), (2, INIT[RD])) for c in range(COLS))
    shift = (timing(v)["b2"] - timing(v)["b1"]) * 1e-9
    dl = [g(f"td1_{c}") for c in range(COLS) if TARGET[c] == 0 and g(f"td1_{c}") is not None]
    dl += [g(f"td2_{c}") - shift for c in range(COLS) if INIT[RD][c] == 0 and g(f"td2_{c}") is not None]
    wm = min(g(f"wmin_{c}") for c in range(COLS) if g(f"wmin_{c}") is not None)
    return ("OK" if wr == TARGET else "FAIL", bad, dist * 1e3, wm * 1e3, "OK" if rd else "FAIL",
            max(dl) * 1e9 if dl else None, g("ewr") * 1e15 / COLS if g("ewr") is not None else None)


CASES = [("tt", 27, 0.6, 5), ("tt", 27, 0.5, 7), ("fs", 125, 0.6, 5), ("fs", 125, 0.5, 7), ("sf", -40, 0.5, 0), ("sf", -40, 0.6, 0)]
if len(sys.argv) > 4:
    CASES = [(sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]))]
print(f"{ROWS}x{COLS} array: full-row NBL write of row {WR}, then boosted reads of rows {WR} and {RD}")
print("corner   T   VDD code | write  bad  disturb(mV)  WBLmin(mV) | read  delay(ns) | Ewr fJ/bit")
for cn, T, v, code in CASES:
    r = simulate(cn, str(T), v, code)
    if r is None:
        print(f"{cn:>6} {T:>4} {v:>5} {code:>3} | no result (see build/*.log)", flush=True)
        continue
    d = "-" if r[5] is None else f"{r[5]:.1f}"
    e = "-" if r[6] is None else f"{r[6]:.1f}"
    print(f"{cn:>6} {T:>4} {v:>5} {code:>3} | {r[0]:>5} {r[1]:>4} {r[2]:>11.1f} {r[3]:>11.0f} | {r[4]:>4} {d:>9} | {e:>9}", flush=True)
