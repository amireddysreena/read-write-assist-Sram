"""phase2_post.py : SNM table for 6T-min, 6T-iso and 8T from phase2.cir output.

Run in the folder containing vtc_hold_<VDD> / vtc_read_<VDD> and snm.py:
    python phase2_post.py
Columns in each file (wr_singlescale): sweep, o_min, o_iso, o_8t.
"""
import glob
import numpy as np
from snm import snm

names = ["6T-min", "6T-iso", "8T"]

def vdd_of(path):
    return float(path.split("_")[-1].replace(".txt", ""))

holds = sorted(glob.glob("vtc_hold_*"), key=vdd_of)
print(f"{'VDD':>5} | " + " | ".join(f"HSNM {n:<7}" for n in names)
      + " | " + " | ".join(f"RSNM {n:<7}" for n in names) + "   (mV)")
for hp in holds:
    v = vdd_of(hp)
    rp = hp.replace("hold", "read")
    h, r = np.loadtxt(hp), np.loadtxt(rp)
    hs = [snm(h[:, 0], h[:, k])[0] * 1e3 for k in (1, 2, 3)]
    rs = [snm(r[:, 0], r[:, k])[0] * 1e3 for k in (1, 2, 3)]
    print(f"{v:>5.2f} | " + " | ".join(f"{x:>12.1f}" for x in hs)
          + " | " + " | ".join(f"{x:>12.1f}" for x in rs))
