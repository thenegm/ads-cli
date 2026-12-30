"""Reads dsdump output, and exports CSV, Touchstone and plots."""
import bisect
import cmath
import csv
import math
import re


class ResultError(ValueError):
    pass


def _convert(text, kind):
    if kind == "c":
        re_, im = text.strip("() ").split(",")
        return complex(float(re_), float(im))
    if kind == "i":
        return int(text)
    if kind == "r":
        return float(text)
    return text.strip('"')


def parse_dump(text):
    """-> {set name: {"independent": [...], "variables": {name: kind}, "traces": [...]}}

    Each trace is one inner sweep: its outer-sweep values, x values and data columns.
    """
    sets, current, section, lines, i = {}, None, None, text.splitlines(), 0
    var = re.compile(r'^\s+\d+: "(.*)" \d+ ([a-z])\s*$')
    while i < len(lines):
        line = lines[i]
        i += 1
        if m := re.match(r'\* Vectorset name: "(.*)"', line):
            current = sets[m[1]] = {"independent": [], "kinds": [], "variables": {}, "traces": []}
            outer = {}
        elif line.startswith("* Independent number of variables"):
            section = "independent"
        elif line.startswith("* Dependent number of variables"):
            section = "dependent"
        elif line.startswith("* Leaf node name"):
            outer, section = {}, None
        elif (m := var.match(line)) and section and current is not None:
            if section == "independent":
                current["independent"].append(m[1])
                current["kinds"].append(m[2])
            else:
                current["variables"][m[1]] = m[2]
        elif m := re.match(r'Ivalue \d+: "(.*)" = (.*)$', line):
            outer[m[1]] = float(m[2])
        elif m := re.match(r"\* Number of points: (\d+)", line):
            names = list(current["variables"])
            trace = {"outer": outer, "x": [], "data": {n: [] for n in names}}
            for k in range(int(m[1])):
                index, _, x = lines[i].partition(": ")
                if index != str(k):
                    raise ResultError(f"Unexpected dataset text: {lines[i]!r}")
                trace["x"].append(_convert(x, current["kinds"][-1]))
                for offset, n in enumerate(names, 1):
                    trace["data"][n].append(_convert(lines[i + offset], current["variables"][n]))
                i += 1 + len(names)
            current["traces"].append(trace)
    if not sets:
        raise ResultError("The dataset has no results.")
    return sets


def pick(sets, name=None):
    if name is None:
        if len(sets) > 1:
            raise ResultError(f"Several result sets, choose one with --set: {', '.join(sets)}")
        name = next(iter(sets))
    matches = [n for n in sets if n == name or n.split(".")[0] == name]
    if len(matches) != 1:
        raise ResultError(f"No single result set {name!r}. Available: {', '.join(sets)}")
    return matches[0], sets[matches[0]]


def numeric(rs, wanted=()):
    names = list(wanted) or [n for n, k in rs["variables"].items() if k in "rc"]
    for n in names:
        if rs["variables"].get(n) not in ("r", "c", "i"):
            raise ResultError(f"No numeric result {n!r}. Available: {', '.join(rs['variables'])}")
    return names


def db(v):
    return 20 * math.log10(abs(v)) if v else -math.inf


def fmt(v, style):
    if style == "db":
        d = db(v)
        return d if math.isfinite(d) else None
    if style == "mag":
        return abs(v)
    if style == "phase":
        return math.degrees(cmath.phase(v))
    return [v.real, v.imag] if isinstance(v, complex) else v


def at(rs, name, x):
    """Value at x for each trace, linearly interpolated between simulated points."""
    numeric(rs, [name])
    out = []
    for t in rs["traces"]:
        xs, ys = t["x"], t["data"][name]
        tol = 1e-9 * max(abs(xs[0]), abs(xs[-1]))
        if not xs[0] - tol <= x <= xs[-1] + tol:
            raise ResultError(f"{x:g} is outside the simulated range {xs[0]:g} to {xs[-1]:g}.")
        k = min(max(bisect.bisect_left(xs, x), 1), len(xs) - 1) if len(xs) > 1 else 0
        near = min((k - 1, k), key=lambda j: abs(xs[j] - x)) if k else 0
        if abs(xs[near] - x) <= tol:
            y, exact = ys[near], True
        else:
            w = (x - xs[k - 1]) / (xs[k] - xs[k - 1])
            y, exact = ys[k - 1] * (1 - w) + ys[k] * w, False
        out.append({"outer": t["outer"], "value": y, "interpolated": not exact})
    return out


def write_csv(rs, path, names):
    outer, inner = rs["independent"][:-1], rs["independent"][-1]
    header = outer + [inner]
    for n in names:
        header += [f"{n}.re", f"{n}.im"] if rs["variables"][n] == "c" else [n]
    rows = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for t in rs["traces"]:
            for k, x in enumerate(t["x"]):
                row = [t["outer"][o] for o in outer] + [x]
                for n in names:
                    v = t["data"][n][k]
                    row += [v.real, v.imag] if isinstance(v, complex) else [v]
                w.writerow(row)
                rows += 1
    return rows


def write_touchstone(rs, path):
    if len(rs["traces"]) != 1:
        raise ResultError("Touchstone holds one sweep; this result has several. Use CSV.")
    ports = max((int(m[1]) for n in rs["variables"] if (m := re.match(r"S\[(\d+),\d+\]$", n))),
                default=0)
    if not ports:
        raise ResultError("No S-parameters in this result set.")
    if not re.search(rf"\.s{ports}p$", str(path), re.I):
        raise ResultError(f"A {ports}-port file must end in .s{ports}p")
    data, xs = rs["traces"][0]["data"], rs["traces"][0]["x"]
    z = {data[f"PortZ[{p}]"][0] for p in range(1, ports + 1) if f"PortZ[{p}]" in data} or {50 + 0j}
    if len(z) != 1 or (z0 := z.pop()).imag:
        raise ResultError("Touchstone v1 needs the same real impedance on every port. Use CSV.")
    pairs = [(r, c) for r in range(1, ports + 1) for c in range(1, ports + 1)]
    if ports == 2:  # the format's odd case: S11 S21 S12 S22
        pairs = [(1, 1), (2, 1), (1, 2), (2, 2)]
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(f"! Simulated with Keysight ADS\n# Hz S RI R {z0.real:.12g}\n")
        for k, x in enumerate(xs):
            cells = [f"{data[f'S[{r},{c}]'][k].real:.12g} {data[f'S[{r},{c}]'][k].imag:.12g}"
                     for r, c in pairs]
            if ports <= 2:
                f.write(" ".join([f"{x:.12g}", *cells]) + "\n")
                continue
            for r in range(ports):  # one matrix row per line, at most 4 values each
                row = cells[r * ports:(r + 1) * ports]
                for j in range(0, ports, 4):
                    lead = f"{x:.12g} " if r == j == 0 else "  "
                    f.write(lead + " ".join(row[j:j + 4]) + "\n")
    return len(xs)


def plot(rs, path, names, style, title):
    try:
        import matplotlib
    except ImportError:
        raise ResultError("Plotting needs matplotlib: pip install matplotlib")
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import EngFormatter
    inner = rs["independent"][-1]
    if all(len(t["x"]) == 1 for t in rs["traces"]) and len(rs["independent"]) == 2:
        # Swept single-point results (e.g. DC): the outer sweep is the x axis.
        merged = {"outer": {}, "x": [t["outer"][rs["independent"][0]] for t in rs["traces"]],
                  "data": {n: [t["data"][n][0] for t in rs["traces"]] for n in names}}
        traces, inner = [merged], rs["independent"][0]
    else:
        traces = rs["traces"]
    fig, ax = plt.subplots(figsize=(8, 4.8), layout="constrained")
    for t in traces:
        for n in names:
            suffix = ", ".join(f"{k}={v:g}" for k, v in t["outer"].items())
            y = [v if (v := fmt(p, style)) is not None else math.nan for p in t["data"][n]]
            ax.plot(t["x"], y, "." if len(y) == 1 else "-", label=f"{n} ({suffix})" if suffix else n)
    unit = {"freq": "Hz", "time": "s"}.get(inner, "")
    ax.xaxis.set_major_formatter(EngFormatter(unit=unit))
    ax.set(xlabel=inner, title=title, ylabel={"db": "Magnitude (dB)", "mag": "Magnitude",
                                              "phase": "Phase (degrees)", "ri": "Value"}[style])
    ax.grid(alpha=0.3)
    ax.legend()
    fig.savefig(path, dpi=150)
    plt.close(fig)
