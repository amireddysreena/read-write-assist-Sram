"""area_iso.py : first-order sizing of the iso-area 6T against the 8T (Phase 2).

THIS IS ONLY A PROXY. Cell area is set by the layout, not by transistor widths.
Use it to pick a starting 6T size, draw all three cells in Magic, then replace
area6()/area8() results with the real layout areas and iterate.

Proxy: each transistor costs (W + W0) of cell height-equivalent, where W0 lumps
spacing, contacts and diffusion breaks (placeholder, calibrate from your layout).
"""
W0 = 0.5          # um, placeholder overhead per device

def area6(Wpd, Wax, Wpu):
    return 2*(Wpd + W0) + 2*(Wax + W0) + 2*(Wpu + W0)

def area8(Wpd, Wax, Wpu, Wr):
    return area6(Wpd, Wax, Wpu) + 2*(Wr + W0)

# 8T core and read stack (min sizes)
core8 = dict(Wpd=0.42, Wax=0.42, Wpu=0.42)
Wr = 0.42
A8 = area8(**core8, Wr=Wr)

# minimum 6T (all min width, beta ~ 1: read-unstable by design, it is the floor)
min6 = dict(Wpd=0.42, Wax=0.42, Wpu=0.42)
A6min = area6(**min6)

# iso-area 6T: keep PU at min, keep PD:AX ratio, scale PD and AX together
ratio = 1.5                       # beta ratio Wpd/Wax, adjust if you want
Wpu = 0.42
# 2*(Wpd+W0) + 2*(Wax+W0) = A8 - 2*(Wpu+W0), with Wpd = ratio*Wax
rest = A8 - 2*(Wpu + W0) - 4*W0
Wax = rest / (2*(ratio + 1))
Wpd = ratio * Wax
snap = lambda w: round(w / 0.01) * 0.01      # snap to 10 nm
Wax, Wpd = snap(Wax), snap(Wpd)
A6iso = area6(Wpd, Wax, Wpu)

print(f"{'cell':<12}{'Wpd':>7}{'Wax':>7}{'Wpu':>7}{'area (proxy)':>15}{'vs 6T-min':>11}")
print(f"{'6T min':<12}{0.42:>7.2f}{0.42:>7.2f}{0.42:>7.2f}{A6min:>15.2f}{1.0:>11.2f}")
print(f"{'8T':<12}{0.42:>7.2f}{0.42:>7.2f}{0.42:>7.2f}{A8:>15.2f}{A8/A6min:>11.2f}")
print(f"{'6T iso':<12}{Wpd:>7.2f}{Wax:>7.2f}{Wpu:>7.2f}{A6iso:>15.2f}{A6iso/A6min:>11.2f}")
print()
print("Paste into phase2.cir:")
print(f".param Wpd_i={Wpd:.2f} Wax_i={Wax:.2f} Wpu_i={Wpu:.2f}")
