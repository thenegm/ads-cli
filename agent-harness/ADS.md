# How this wraps ADS

ADS is closed source, so nothing was generated from its code. The tool uses two programs ADS ships:

- `bin\hpeesofsim.exe netlist.net`: the simulator. Writes `<TopDesignName>.ds`. Exit code 1 on error.
- `bin\dsdump.exe file.ds`: prints a dataset as text, which `core/results.py` parses.

Both need `HPEESOF_DIR` set and `bin` plus `tools\python` on PATH (for `python314.dll`). The tool sets these only for the programs it starts.

ADS does its own licence checks. The official ADS MCP and standalone ADS Python need licence features this tool does not use or provide.

Departures from CLI-Anything's HARNESS.md: not published to PyPI, not added to PATH, no preview bundles, saves by atomic file swap (its file lock does nothing on Windows), and its start-up banner is not shown because it advertises an install command that does not exist for this tool.
