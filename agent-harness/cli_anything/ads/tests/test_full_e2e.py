"""End-to-end: runs the installed command against the real ADS simulator, checked against theory."""
import csv
import json
import math
import os
import shutil
import subprocess
import sys

import pytest


def _resolve_cli(name):
    path = shutil.which(name, path=os.path.dirname(sys.executable)) or shutil.which(name)
    if path:
        return [path]
    if os.environ.get("CLI_ANYTHING_FORCE_INSTALLED") == "1":
        raise RuntimeError(f"{name} is not installed")
    return [sys.executable, "-m", "cli_anything.ads"]


CLI = _resolve_cli("cli-anything-ads")


def run(*args, ok=True, stdin=""):
    r = subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                       input=stdin, timeout=120)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r.stdout


@pytest.fixture
def ads(tmp_path):
    path = tmp_path / "my circuit.json"
    run("project", "new", path)

    def call(line, ok=True):
        return json.loads(run("--json", "-p", path, *line.split(), ok=ok))
    call.path, call.tmp = path, tmp_path
    return call


def lowpass(ads):
    for line in ("PORT P1 in 0 Num=1", "PORT P2 out 0 Num=2", "L L1 in out L=10nH", "C C1 out 0 C=2pF"):
        ads("component add " + line)


def s21(f, c=2e-12):
    w = 2 * math.pi * f
    zl, yc = 1j * w * 10e-9, 1j * w * c
    return 2 / ((1 + zl * yc) + zl / 50 + yc * 50 + 1)


def test_dc_and_undo(ads):
    for line in ("VDC V1 in 0 V=10V", "R R1 in out R=1kOhm", "R R2 out 0 R=1kOhm"):
        ads("component add " + line)
    ads("analysis dc")
    ads("simulate run")
    assert ads("results at vout 0", ok=False)["ok"] is False
    assert ads("results at out 0")["values"][0]["value"] == pytest.approx(5)
    ads("component set R2 R=3kOhm")
    ads("simulate run")
    assert ads("results at out 0")["values"][0]["value"] == pytest.approx(7.5)
    ads("project undo")
    ads("simulate run")
    assert ads("results at out 0")["values"][0]["value"] == pytest.approx(5)


def test_sparameters_and_exports(ads):
    lowpass(ads)
    ads("analysis sp --start 100MHz --stop 3GHz --points 30")
    ads("simulate run")
    rows = ads("results show S[2,1] --limit 0")["traces"][0]["rows"]
    assert len(rows) == 30
    for row in rows:
        assert complex(*row["S[2,1]"]) == pytest.approx(s21(row["freq"]), abs=1e-9)
    want = 20 * math.log10(abs(s21(2e9)))
    assert ads("results at S[2,1] 2e9 --format db")["values"][0]["value"] == pytest.approx(want)
    for name, extra in (("a.csv", []), ("a.s2p", []), ("a.png", ["S[1,1]", "S[2,1]", "--format", "db"])):
        out = ads.tmp / name
        run("-p", ads.path, "results", "export", out, *extra)
        run("-p", ads.path, "results", "export", out, *extra, ok=False)  # no silent overwrite
        print(f"\n  {out} ({out.stat().st_size:,} bytes)")
    with open(ads.tmp / "a.csv", newline="") as f:
        assert len(list(csv.DictReader(f))) == 30
    line = (ads.tmp / "a.s2p").read_text().splitlines()[2].split()
    assert complex(float(line[3]), float(line[4])) == pytest.approx(s21(float(line[0])), abs=1e-9)
    assert (ads.tmp / "a.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_parameter_sweep(ads):
    lowpass(ads)
    ads("var Cx=2pF")
    ads("component set C1 C=Cx")
    ads("analysis sp --start 1GHz --stop 2GHz --step 1GHz")
    ads("analysis sweep Cx --target SP1 --start 1pF --stop 3pF --step 1pF")
    ads("simulate run")
    values = ads("results at S[2,1] 1e9")["values"]
    assert [v["outer"]["Cx"] for v in values] == pytest.approx([1e-12, 2e-12, 3e-12])
    for v in values:
        assert complex(*v["value"]) == pytest.approx(s21(1e9, v["outer"]["Cx"]), abs=1e-9)


def test_ac(ads):
    for line in ("VAC V1 in 0 V=1V", "R R1 in out R=1kOhm", "C C1 out 0 C=1pF"):
        ads("component add " + line)
    ads("analysis ac --start 100MHz --stop 300MHz --step 100MHz")
    ads("simulate run")
    got = complex(*ads("results at out 2e8")["values"][0]["value"])
    assert got == pytest.approx(1 / (1 + 2j * math.pi * 2e8 * 1e-9), abs=1e-9)


def test_transient(ads):
    for line in ("VPULSE V1 in 0 High=1V Width=100ns Period=200ns", "R R1 in out R=1kOhm", "C C1 out 0 C=1pF"):
        ads("component add " + line)
    ads("analysis tran --stop 5ns --max-step 10ps")
    ads("simulate run")
    got = ads("results at out 2e-9")["values"][0]["value"]
    assert got == pytest.approx(1 - math.exp(-2), abs=2e-3)
    shown = ads("results show out")["traces"][0]
    assert shown["shown_points"] == 20 < shown["total_points"]


def test_harmonic_balance(ads):
    for line in ("VTONE V1 in 0 V=1V Freq=1GHz", "R R1 in out R=50Ohm", "R R2 out 0 R=50Ohm"):
        ads("component add " + line)
    ads("analysis hb --freq 1GHz --order 3")
    ads("simulate run")
    rows = ads("results show out")["traces"][0]["rows"]
    assert len(rows) == 4
    assert [abs(complex(*r["out"])) for r in rows] == pytest.approx([0, 0.5, 0, 0], abs=1e-9)


def test_failed_run_leaves_no_old_results(ads):
    ads("component add VDC V1 in 0 V=1V")
    ads("component add R R1 in 0 R=1kOhm")
    ads("analysis dc")
    ads("simulate run")
    ads("component add Bogus X1 in 0")
    error = ads("simulate run", ok=False)["error"]
    assert "Bogus" in error
    assert "simulate run" in ads("results show", ok=False)["error"]


def test_netlist_file_dry_run_and_shell(ads):
    ads("component add VDC V1 in 0 V=2V")
    ads("component add R R1 in 0 R=1kOhm")
    run("-p", ads.path, "--dry-run", "component", "add", "R", "R9", "in", "0", "R=1Ohm")
    ads("analysis dc")
    text = ads("project netlist")["netlist"]
    assert "R9" not in text
    (ads.tmp / "x.net").write_text(text)
    out = json.loads(run("--json", "simulate", "netlist", ads.tmp / "x.net", "--out", ads.tmp / "r"))
    got = json.loads(run("--json", "results", "at", "in", "0", "--dataset", out["dataset"]))
    assert got["values"][0]["value"] == pytest.approx(2)
    shell = run("-p", ads.path, stdin="component add R R5 in 0 R=5Ohm\nbogus\nproject info\nexit\n")
    assert "R R5 (in 0) R=5Ohm" in shell


def test_device_help():
    assert "Resistance" in run("component", "help", "R")


def test_exponent_values_mean_the_same_as_units(ads):
    for line in ("VDC V1 in 0 V=10", "R R1 in out R=1e3", "R R2 out 0 R=3kOhm"):
        ads("component add " + line)
    ads("analysis dc")
    ads("simulate run")
    assert ads("results at out 0")["values"][0]["value"] == pytest.approx(7.5)
