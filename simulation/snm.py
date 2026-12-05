"""snm.py : static noise margin = side of the largest square inside each butterfly lobe.

Usage:
    python3 snm.py vtc_file            (2-column file: sweep, vout)
Used by phase2_post.py via snm(x, y) or snm(x1, y1, x2, y2).

Inverter 1: y = f1(x).  Inverter 2: x = f2(y).  A square with corner (x0, y0) and side s fits in
a lobe if  y0 = g2(x0)  (g2 = inverse of f2)  and  f1(x0 + s) - g2(x0) >= s.
The VTCs are resampled to a fine grid first, so a coarse sweep step does not limit the answer.
Returns 0 if an inverter does not invert (output never falls below VDD/2): the cell is not bistable.
"""
import sys
import numpy as np

NFINE = 2001


def load(path):
    d = np.loadtxt(path)
    return d[:, 0], d[:, 1]


def _lobe(xs, ya, yb, n=1001):
    v = xs.max()
    ya = np.minimum.accumulate(ya)
    yb = np.minimum.accumulate(yb)
    fa = lambda x: np.interp(x, xs, ya)
    g = lambda x: np.interp(x, yb[::-1], xs[::-1])
    x0 = xs[:, None]
    s = np.linspace(0.0, v, n)[None, :]
    ok = (fa(x0 + s) - g(x0) - s >= 0) & (x0 + s <= v)
    return float(np.where(ok, s, 0.0).max())


def snm(x1, y1, x2=None, y2=None):
    if x2 is None:
        x2, y2 = x1, y1
    v = float(max(x1.max(), x2.max()))
    xf = np.linspace(0.0, v, NFINE)
    a = np.interp(xf, x1, y1)
    b = np.interp(xf, x2, y2)
    if a.min() > 0.5 * v or b.min() > 0.5 * v or a.max() < 0.5 * v or b.max() < 0.5 * v:
        return 0.0, 0.0, 0.0
    l1 = _lobe(xf, a, b)
    l2 = _lobe(xf, b, a)
    return min(l1, l2), l1, l2


if __name__ == "__main__":
    f = sys.argv[1:]
    if len(f) == 1:
        res = snm(*load(f[0]))
    elif len(f) == 2:
        res = snm(*load(f[0]), *load(f[1]))
    else:
        sys.exit(__doc__)
    print(f"SNM = {res[0]*1e3:.1f} mV   (lobes: {res[1]*1e3:.1f} mV, {res[2]*1e3:.1f} mV)")
