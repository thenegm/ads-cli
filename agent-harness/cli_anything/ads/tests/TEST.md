# Tests

- `test_core.py`: units, netlist text, validation, undo, dataset parsing, interpolation, Touchstone layout. No ADS needed.
- `test_full_e2e.py`: runs the installed command against real ADS and compares DC, AC, S-parameters, transient, harmonic balance and sweeps with textbook formulas. Also covers exports, failed runs, dry run and the shell. Fails, never skips, without ADS.

Not covered: nonlinear devices, multi-tone harmonic balance, Momentum/EM, design kits, netlists exported from the ADS window.

## Last run

```
PASSED cli_anything/ads/tests/test_core.py::test_bad_names_rejected[R 1-nodes0] 
PASSED cli_anything/ads/tests/test_core.py::test_bad_names_rejected[R1-nodes2] 
PASSED cli_anything/ads/tests/test_core.py::test_bad_names_rejected[R1-nodes3] 
PASSED cli_anything/ads/tests/test_core.py::test_bad_names_rejected[R1\nX-nodes1] 
PASSED cli_anything/ads/tests/test_core.py::test_component_lines 
PASSED cli_anything/ads/tests/test_core.py::test_duplicate_and_in_use 
PASSED cli_anything/ads/tests/test_core.py::test_formats 
PASSED cli_anything/ads/tests/test_core.py::test_parse_and_interpolate 
PASSED cli_anything/ads/tests/test_core.py::test_touchstone_layout[2] 
PASSED cli_anything/ads/tests/test_core.py::test_touchstone_layout[3] 
PASSED cli_anything/ads/tests/test_core.py::test_touchstone_layout[5] 
PASSED cli_anything/ads/tests/test_core.py::test_undo_redo_and_save 
PASSED cli_anything/ads/tests/test_core.py::test_units[-2V--2 V] 
PASSED cli_anything/ads/tests/test_core.py::test_units[1.5e3Ohm-1.5e3 Ohm] 
PASSED cli_anything/ads/tests/test_core.py::test_units[10nH-10 nH] 
PASSED cli_anything/ads/tests/test_core.py::test_units[1e9-1e9] 
PASSED cli_anything/ads/tests/test_core.py::test_units[Cx-Cx] 
PASSED cli_anything/ads/tests/test_core.py::test_units[polar(1,0) V-polar(1,0) V] 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_ac 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_dc_and_undo 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_device_help 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_exponent_values_mean_the_same_as_units 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_failed_run_leaves_no_old_results 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_harmonic_balance 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_netlist_file_dry_run_and_shell 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_parameter_sweep 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_sparameters_and_exports 
PASSED cli_anything/ads/tests/test_full_e2e.py::test_transient 
============================= 28 passed in 21.59s =============================
```
