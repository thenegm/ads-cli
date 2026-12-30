"""Unit tests: no ADS needed."""
import math

import pytest

from cli_anything.ads.core import netlist as nl, project as pj, results as rs

DUMP = '''####
* Vectorset name: "Sweep1.SP1.SP"
* Independent number of variables: 2
    0: "Cx" 0 r
    1: "freq" 0 r
* Dependent number of variables: 2
    0: "S[1,1]" 0 c
    1: "PortName[1]" 0 s
----------
* Leaf node name: "DN=2=0,0"
Ivalue 1: "Cx" = 1
* Number of points: 2
0: 100
(1, 0)
"P1"
1: 200
(0, -1)
"P1"
----------
* Leaf node name: "DN=2=0,1"
Ivalue 1: "Cx" = 2
* Number of points: 1
0: 100
(0.1, 0)
"P1"
'''


@pytest.mark.parametrize("text,want", [("10nH", "10 nH"), ("1.5e3Ohm", "1.5e3 Ohm"), ("-2V", "-2 V"),
                                       ("1e9", "1e9"), ("Cx", "Cx"), ("polar(1,0) V", "polar(1,0) V")])
def test_units(text, want):
    assert nl.value(text) == want


def test_component_lines():
    line = lambda k, n, **p: nl.component_line({"type": k, "name": "X1", "nodes": n, "params": p})
    assert line("R", ["a", "0"], R="50Ohm") == "R:X1 a 0 R=50 Ohm"
    assert line("PORT", ["a", "0"], Num="1") == "Port:X1 a 0 Num=1 Z=50 Ohm Noise=yes"
    with pytest.raises(pj.ProjectError, match="needs V"):
        line("VDC", ["a", "0"])
    with pytest.raises(pj.ProjectError, match="unknown Volts"):
        line("VDC", ["a", "0"], V="1", Volts="2")


@pytest.mark.parametrize("name,nodes", [("R 1", ["a"]), ("R1\nX", ["a"]), ("R1", ["a b"]), ("R1", [])])
def test_bad_names_rejected(name, nodes):
    with pytest.raises(pj.ProjectError):
        pj.add_component(pj.new("t"), "R", name, nodes, {})


def test_undo_redo_and_save(tmp_path):
    p = pj.new("t")
    pj.checkpoint(p)
    pj.add_component(p, "R", "R1", ["a", "0"], {"R": "1"})
    pj.step(p, "undo", "redo")
    assert p["components"] == []
    pj.step(p, "redo", "undo")
    pj.save(tmp_path / "t.json", p)
    assert pj.load(tmp_path / "t.json") == p
    with pytest.raises(pj.ProjectError, match="Nothing to redo"):
        pj.step(p, "redo", "undo")


def test_duplicate_and_in_use():
    p = pj.new("t")
    pj.add_analysis(p, "dc", None, {})
    with pytest.raises(pj.ProjectError, match="already used"):
        pj.add_analysis(p, "dc", "DC1", {})
    pj.add_analysis(p, "sweep", "S1", {"target": "DC1"})
    with pytest.raises(pj.ProjectError, match="used by sweep"):
        pj.remove(p, "analyses", "DC1")


def test_parse_and_interpolate():
    name, r = rs.pick(rs.parse_dump(DUMP))
    assert name == "Sweep1.SP1.SP" and [t["outer"] for t in r["traces"]] == [{"Cx": 1}, {"Cx": 2}]
    r["traces"].pop()
    got = rs.at(r, "S[1,1]", 150)[0]
    assert got["interpolated"] and got["value"] == pytest.approx(0.5 - 0.5j)
    assert not rs.at(r, "S[1,1]", 200)[0]["interpolated"]
    with pytest.raises(rs.ResultError, match="outside"):
        rs.at(r, "S[1,1]", 201)
    with pytest.raises(rs.ResultError, match="No numeric"):
        rs.at(r, "PortName[1]", 100)


def test_formats():
    assert rs.fmt(0.1 + 0j, "db") == pytest.approx(-20)
    assert rs.fmt(0j, "db") is None
    assert rs.fmt(1j, "phase") == pytest.approx(90)
    assert math.isinf(rs.db(0))


@pytest.mark.parametrize("ports", [2, 3, 5])
def test_touchstone_layout(tmp_path, ports):
    data = {f"S[{r},{c}]": [complex(r, c)] for r in range(1, ports + 1) for c in range(1, ports + 1)}
    s = {"independent": ["freq"], "variables": dict.fromkeys(data, "c"),
         "traces": [{"outer": {}, "x": [1e9], "data": data}]}
    path = tmp_path / f"a.s{ports}p"
    rs.write_touchstone(s, path)
    nums = [float(v) for v in " ".join(path.read_text().splitlines()[2:]).split()][1:]
    got = [complex(*nums[i:i + 2]) for i in range(0, len(nums), 2)]
    want = [1 + 1j, 2 + 1j, 1 + 2j, 2 + 2j] if ports == 2 else list(map(lambda v: v[0], data.values()))
    assert got == want
    assert all(len(l.split()) <= 9 for l in path.read_text().splitlines()[2:])
