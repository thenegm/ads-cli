---
name: "cli-anything-ads"
description: "Build, simulate and analyse RF/analog circuits in Keysight ADS from the command line (DC, AC, S-parameters, transient, harmonic balance, sweeps). Not for editing ADS schematics or layouts."
---

# cli-anything-ads

Put `--json` and `-p FILE` before the command: `cli-anything-ads --json -p lpf.json simulate run`.
Errors exit 1; with `--json` they print `{"ok": false, "error": "..."}`.

1. `project new FILE`
2. `component add KIND NAME NODES... KEY=VALUE...` (node 0 = ground). KIND is any ADS device, or VDC (V), VAC (V), VTONE (V, Freq), VPULSE (High, Width, Period), PORT (Num, Z).
3. `component help DEVICE` prints ADS's own parameter list.
4. `var NAME=VALUE`, then use NAME as a parameter value.
5. `analysis dc | ac | sp | tran | hb | sweep` (see `--help`).
6. `simulate run`, or `simulate netlist FILE --out FOLDER` for an existing netlist.
7. `results show [NAMES] --format ri|db|mag|phase`, `results at NAME X`, `results export FILE` (.csv, .sNp, .png).

Values look like `10nH`, `2pF`, `50Ohm`, `1GHz`. `results show` prints 20 evenly spaced rows unless `--limit 0`.
`project undo` / `redo` reverse circuit edits. `--dry-run` shows a change without saving.
Check results against a hand estimate: ADS exiting without errors does not mean the circuit is what was intended.
