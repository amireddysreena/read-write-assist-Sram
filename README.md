# Read/Write Assist Co-Design for a Sub-0.5 V On-Chip KV-Cache SRAM (sky130)

ECE2.414 Advanced Memory Circuits and Systems, Problem 1.
Team: Amireddy Sreena Reddy (2026203006), B Mounika (2026203007), M.Tech VLSIST.

An 8T bitcell with a negative-bitline write assist and a boosted read wordline, set by an adaptive 3-bit trim code, compared with an equal-area 6T in ngspice with the open sky130A models.

## Layout
- `simulation/` Python drivers and SPICE templates (cells, assists, Monte Carlo, tile model, 8x4 array, CACTI inputs).
- `rtl/` Verilog trim controller (`trim_ctrl.v`) and testbench (`tb_trim.v`); checked with Icarus Verilog and Yosys.
- `paper/` IEEE-style paper (LaTeX source, figures, PDF).
- `report/` Project report (LaTeX source and PDF).
- `slides/` Final presentation.

## Running
Requires ngspice 45.2 and sky130A models. Python scripts in `simulation/` generate decks from the `.tmpl.cir` templates, run ngspice and parse the `.meas` output. Paths to the PDK models may need editing for your machine.

```
iverilog -o tb rtl/trim_ctrl.v rtl/tb_trim.v && vvp tb
xelatex paper/paper_full_xelatex.tex   # run from inside paper/
```

## Headline results
Neither cell has positive worst-case margin at -3 sigma below 0.5 V. At 0.6 V the 8T has 55.6 mV against 37.6 mV for the 6T, for about 3% more write energy per row, and leaks 15x less (typical) to 60-70x less (fs, 125 C). Requires full-row writes and an adaptive NBL code. The 8x4 array works from -20 C up and fails at -40 C (cause not isolated).
