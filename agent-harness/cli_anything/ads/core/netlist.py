"""Turns a project into an ADS netlist."""
import re

from .project import ProjectError

_NUMBER_UNIT = re.compile(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-z]\w*)$")

# Shortcuts: type -> (required settings, optional settings with defaults)
SOURCES = {
    "VDC": (["V"], {}),
    "VAC": (["V"], {}),
    "VTONE": (["V", "Freq"], {}),
    "VPULSE": (["High", "Width", "Period"],
               {"Low": "0V", "Delay": "0s", "Rise": "1ps", "Fall": "1ps"}),
    "PORT": (["Num"], {"Z": "50Ohm"}),
}


def value(text):
    """ADS wants a space between number and unit: '10nH' -> '10 nH'."""
    try:
        float(text)
        return text  # plain numbers such as 1e9 have no unit
    except ValueError:
        pass
    m = _NUMBER_UNIT.match(text)
    return f"{m[1]} {m[2]}" if m else text


def component_line(c):
    kind, params = c["type"], {k: value(v) for k, v in c["params"].items()}
    if kind in SOURCES:
        required, optional = SOURCES[kind]
        missing = [k for k in required if k not in params]
        unknown = [k for k in params if k not in required and k not in optional]
        if missing or unknown:
            raise ProjectError(f"{kind} {c['name']}: needs {', '.join(required)}"
                               + (f"; optional {', '.join(optional)}" if optional else "")
                               + (f"; unknown {', '.join(unknown)}" if unknown else ""))
        g = {k: value(v) for k, v in optional.items()} | params
        kind, params = {
            "VDC": lambda: ("V_Source", {"Type": '"V_DC"', "Vdc": g["V"]}),
            "VAC": lambda: ("V_Source", {"Type": '"V_AC"', "Vac": g["V"]}),
            "VTONE": lambda: ("V_Source", {"Type": '"V_1Tone"', "V[1]": g["V"],
                                           "Freq[1]": g["Freq"]}),
            "VPULSE": lambda: ("V_Source", {"Type": '"V_Tran"', "V_Tran": "pulse(time, " + ", ".join(
                g[k] for k in ("Low", "High", "Delay", "Rise", "Fall", "Width", "Period")) + ")"}),
            "PORT": lambda: ("Port", {"Num": g["Num"], "Z": g["Z"], "Noise": "yes"}),
        }[kind]()
    settings = " ".join(f"{k}={v}" for k, v in params.items())
    return f"{kind}:{c['name']} {' '.join(c['nodes'])} {settings}".rstrip()


def _plan(name, g):
    grid = f"Step={value(g['step'])}" if g.get("step") else f"Lin={g['points']}"
    return f"SweepPlan: {name}_plan Start={value(g['start'])} Stop={value(g['stop'])} {grid}"


def analysis_lines(a):
    n, g = a["name"], a["params"]
    if a["type"] == "dc":
        return [f"DC:{n}"]
    if a["type"] == "ac":
        return [f'AC:{n} SweepVar="freq" SweepPlan="{n}_plan"', _plan(n, g)]
    if a["type"] == "sp":
        return [f'S_Param:{n} CalcS=yes SweepVar="freq" SweepPlan="{n}_plan"', _plan(n, g)]
    if a["type"] == "tran":
        return [f"Tran:{n} StartTime=0 s StopTime={value(g['stop'])} MaxTimeStep={value(g['max_step'])}"]
    if a["type"] == "hb":
        return [f"HB:{n} Freq[1]={value(g['freq'])} Order[1]={g['order']}"]
    if a["type"] == "sweep":
        return [f'ParamSweep:{n} SimInstanceName[1]="{g["target"]}" SweepVar="{g["variable"]}" '
                f'SweepPlan="{n}_plan"', _plan(n, g)]
    raise ProjectError(f"Unknown analysis type {a['type']!r}")


def build(p):
    if not p["components"]:
        raise ProjectError("The circuit is empty. Add parts with 'component add'.")
    if not p["analyses"]:
        raise ProjectError("No analysis to run. Add one with 'analysis dc', 'analysis sp', etc.")
    lines = [f'Options ResourceUsage=yes UseNutmegFormat=no TopDesignName="{p["name"]}"']
    lines += [f"{k}={value(v)}" for k, v in p["variables"].items()]
    lines += [component_line(c) for c in p["components"]]
    for a in p["analyses"]:
        lines += analysis_lines(a)
    return "\n".join(lines) + "\n"
