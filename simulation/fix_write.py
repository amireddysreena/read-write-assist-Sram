#!/usr/bin/env python3
"""fix_write.py : write-MC table with 'cell flipped/unstable at start' samples (trip == VDD) excluded.
Usage: python3 fix_write.py results/mc_write_200.csv"""
import csv, sys, collections
import numpy as np
d = collections.defaultdict(list)
for r in csv.DictReader(open(sys.argv[1])):
    d[(r["core"], int(r["temp"]), r["corner"] if False else r["vdd"], r["core"])].append(float(r["trip_mV"]))
rows = collections.defaultdict(list)
for r in csv.DictReader(open(sys.argv[1])):
    rows[(r["core"], r["corner"], int(r["temp"]), r["vdd"])].append(float(r["trip_mV"]))
print(f" {'core':<20} {'corner':>6} {'T':>5} {'VDD':>5} | {'kept':>4} {'excl':>4} {'mean':>7} {'sigma':>7} {'min':>7} {'mean-3s':>8} {'assist@-3s':>11}")
for (c, co, T, v), x in rows.items():
    x = np.array(x); lim = float(v) * 1e3
    keep = x[x < lim - 0.01]
    if len(keep) < 5: continue
    m3 = keep.mean() - 3 * keep.std(ddof=1)
    print(f" {c:<20} {co:>6} {T:>5} {v:>5} | {len(keep):>4} {len(x)-len(keep):>4} {keep.mean():7.1f} {keep.std(ddof=1):7.1f} {keep.min():7.1f} {m3:8.1f} {max(0,-m3):11.1f}")
