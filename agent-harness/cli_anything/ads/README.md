# cli-anything-ads

Builds circuits, simulates them in the real Keysight ADS simulator (`hpeesofsim`) and reads the results, all from the command line. Built with the [CLI-Anything](https://github.com/HKUDS/CLI-Anything) method (Apache 2.0).

Needs Keysight ADS with a simulator licence. ADS is found automatically under `C:\Program Files\Keysight`; set `ADS_DIR` to choose another copy.

## Install

From `agent-harness`:

    python -m venv ..\.venv
    ..\.venv\Scripts\python -m pip install -e .[plot,test]

## Example: low-pass filter

    cli-anything-ads project new lpf.json
    cli-anything-ads -p lpf.json component add PORT P1 in 0 Num=1
    cli-anything-ads -p lpf.json component add PORT P2 out 0 Num=2
    cli-anything-ads -p lpf.json component add L L1 in out L=10nH
    cli-anything-ads -p lpf.json component add C C1 out 0 C=2pF
    cli-anything-ads -p lpf.json analysis sp --start 10MHz --stop 5GHz --points 200
    cli-anything-ads -p lpf.json simulate run
    cli-anything-ads -p lpf.json results at "S[2,1]" 2e9 --format db
    cli-anything-ads -p lpf.json results export lpf.png "S[1,1]" "S[2,1]" --format db

`simulate netlist FILE --out FOLDER` runs a netlist that ADS itself saved. Relative file paths inside it are resolved from FOLDER.

## Limits

- It does not open, read or edit ADS schematics or layouts, and does not control the ADS window.
- Analyses: DC, AC, S-parameters, transient, single-tone harmonic balance, and one-variable sweeps. For anything else, write a netlist and use `simulate netlist`.
- Each run replaces the project's previous results in `<project>_run`.

## Tests

    ..\.venv\Scripts\python -m pytest cli_anything/ads/tests -n 4
