"""cli-anything-ads: build, simulate and read Keysight ADS circuits from the command line."""
import json
import os
import shlex
import sys
import tempfile

import click

from . import __version__
from .core import netlist as nl
from .core import project as pj
from .core import results as rs
from .utils import ads_backend as ads

ERRORS = (pj.ProjectError, rs.ResultError, ads.AdsError, OSError)


class State:
    path = None
    as_json = False
    dry_run = False


class Group(click.Group):
    """Reports known errors as one message (JSON with --json) and exit code 1."""

    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except ERRORS as e:
            if ctx.find_object(State).as_json:
                click.echo(json.dumps({"ok": False, "error": str(e)}))
                ctx.exit(1)
            raise click.ClickException(str(e))


def emit(st, data, text):
    click.echo(json.dumps(data, indent=2) if st.as_json else text)


def need_path(st):
    if not st.path:
        raise pj.ProjectError("Say which project: cli-anything-ads --project FILE ...")
    return st.path


def edit(st, change):
    """Load, checkpoint for undo, change, save (unless --dry-run)."""
    path = need_path(st)
    p = pj.load(path)
    pj.checkpoint(p)
    result = change(p)
    if not st.dry_run:
        pj.save(path, p)
    return result


def run_dir(path):
    return os.path.splitext(os.path.abspath(path))[0] + "_run"


@click.group(cls=Group, invoke_without_command=True, context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--project", "-p", "path", type=click.Path(dir_okay=False), help="Project JSON file.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
@click.option("--dry-run", is_flag=True, help="Show the change without saving it.")
@click.version_option(__version__)
@click.pass_context
def cli(ctx, path, as_json, dry_run):
    """Build, simulate and read Keysight ADS circuits. No command starts an interactive shell."""
    if ctx.obj is None:
        ctx.obj = State()
    st = ctx.obj
    st.path = path or st.path
    st.as_json, st.dry_run = as_json, dry_run
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


# -- project ---------------------------------------------------------------
@cli.group()
def project():
    """Create and inspect projects."""


@project.command("new")
@click.argument("file", type=click.Path(dir_okay=False))
@click.option("--name", help="Design name (default: from the file name).")
@click.option("--overwrite", is_flag=True)
@click.pass_obj
def project_new(st, file, name, overwrite):
    """Create an empty project FILE."""
    if os.path.exists(file) and not overwrite:
        raise pj.ProjectError(f"{file} already exists. Use --overwrite to replace it.")
    p = pj.new(name or os.path.splitext(os.path.basename(file))[0].replace("-", "_").replace(" ", "_"))
    if not st.dry_run:
        pj.save(file, p)
    st.path = file
    emit(st, {"ok": True, "project": file, "name": p["name"]}, f"Created {file}")


@project.command("info")
@click.pass_obj
def project_info(st):
    """Show the circuit and analyses."""
    p = pj.load(need_path(st))
    data = {k: p[k] for k in ("name", "variables", "components", "analyses")}
    lines = [f"Project {p['name']}"] + [f"  var {k} = {v}" for k, v in p["variables"].items()]
    for c in p["components"]:
        lines.append(f"  {c['type']} {c['name']} ({' '.join(c['nodes'])}) "
                     + " ".join(f"{k}={v}" for k, v in c["params"].items()))
    for a in p["analyses"]:
        lines.append(f"  analysis {a['name']} [{a['type']}] "
                     + " ".join(f"{k}={v}" for k, v in a["params"].items() if v is not None))
    emit(st, data, "\n".join(lines))


@project.command("netlist")
@click.pass_obj
def project_netlist(st):
    """Print the ADS netlist this project produces."""
    text = nl.build(pj.load(need_path(st)))
    emit(st, {"netlist": text}, text.rstrip())


@project.command("undo")
@click.pass_obj
def project_undo(st):
    """Undo the last change."""
    _step(st, "undo", "redo")


@project.command("redo")
@click.pass_obj
def project_redo(st):
    """Redo the last undone change."""
    _step(st, "redo", "undo")


def _step(st, source, target):
    p = pj.load(need_path(st))
    pj.step(p, source, target)
    if not st.dry_run:
        pj.save(st.path, p)
    emit(st, {"ok": True, "undo_left": len(p["undo"]), "redo_left": len(p["redo"])}, f"{source} done")


# -- circuit ---------------------------------------------------------------
@cli.group()
def component():
    """Add and change circuit parts."""


@component.command("add")
@click.argument("kind")
@click.argument("name")
@click.argument("rest", nargs=-1, required=True)
@click.pass_obj
def component_add(st, kind, name, rest):
    """Add a part: KIND NAME NODES... KEY=VALUE...

    KIND is any ADS device (R, L, C, ...) or a shortcut: VDC, VAC, VTONE, VPULSE, PORT.
    Node 0 is ground.

    \b
    component add R R1 in out R=50Ohm
    component add PORT P1 in 0 Num=1 Z=50Ohm
    component add VPULSE V1 in 0 High=1V Width=5ns Period=10ns
    """
    nodes = [r for r in rest if "=" not in r]
    params = pj.parse_params([r for r in rest if "=" in r])
    item = {"name": name, "type": kind, "nodes": nodes, "params": params}
    nl.component_line(item)  # rejects bad shortcut settings before saving
    item = edit(st, lambda p: pj.add_component(p, kind, name, nodes, params))
    emit(st, {"ok": True, "component": item}, f"Added {kind} {name}")


@component.command("set")
@click.argument("name")
@click.argument("params", nargs=-1, required=True)
@click.pass_obj
def component_set(st, name, params):
    """Change settings of a part: NAME KEY=VALUE..."""
    def change(p):
        item = pj.find(p, "components", name)
        item["params"].update(pj.parse_params(params))
        nl.component_line(item)
        return item
    emit(st, {"ok": True, "component": edit(st, change)}, f"Updated {name}")


@component.command("remove")
@click.argument("name")
@click.pass_obj
def component_remove(st, name):
    """Remove a part."""
    edit(st, lambda p: pj.remove(p, "components", name))
    emit(st, {"ok": True, "removed": name}, f"Removed {name}")


@component.command("help")
@click.argument("device", required=False)
@click.pass_obj
def component_help(st, device):
    """ADS's own parameter list for DEVICE, or every device it knows."""
    text = ads.device_help(device)
    emit(st, {"help": text}, text)


@cli.command("var")
@click.argument("pairs", nargs=-1, required=True)
@click.pass_obj
def var(st, pairs):
    """Set variables, e.g. var Cx=2pF. Use them in parts: C=Cx."""
    values = pj.parse_params(pairs)
    for k in values:
        pj.check(pj.NAME, k, "variable")
    edit(st, lambda p: p["variables"].update(values))
    emit(st, {"ok": True, "variables": values}, "Set " + ", ".join(pairs))


# -- analyses --------------------------------------------------------------
@cli.group()
def analysis():
    """Choose what to simulate."""


def _add_analysis(st, kind, name, params, guard=None):
    def change(p):
        if guard:
            guard(p)
        return pj.add_analysis(p, kind, name, params)
    item = edit(st, change)
    emit(st, {"ok": True, "analysis": item}, f"Added {kind} analysis {item['name']}")


def _grid(step, points):
    if (step is None) == (points is None):
        raise pj.ProjectError("Give either --step or --points.")
    return {"step": step, "points": points}


def grid_options(f):
    for option in (click.option("--points", type=click.IntRange(min=2), help="Number of points."),
                   click.option("--step", help="Step size, e.g. 10MHz."),
                   click.option("--stop", required=True), click.option("--start", required=True)):
        f = option(f)
    return f


@analysis.command("dc")
@click.option("--name")
@click.pass_obj
def analysis_dc(st, name):
    """DC operating point."""
    _add_analysis(st, "dc", name, {})


@analysis.command("ac")
@grid_options
@click.option("--name")
@click.pass_obj
def analysis_ac(st, start, stop, step, points, name):
    """Small-signal frequency sweep."""
    _add_analysis(st, "ac", name, {"start": start, "stop": stop, **_grid(step, points)})


@analysis.command("sp")
@grid_options
@click.option("--name")
@click.pass_obj
def analysis_sp(st, start, stop, step, points, name):
    """S-parameters (needs PORT parts)."""
    _add_analysis(st, "sp", name, {"start": start, "stop": stop, **_grid(step, points)})


@analysis.command("tran")
@click.option("--stop", required=True, help="End time, e.g. 5ns.")
@click.option("--max-step", required=True, help="Largest time step, e.g. 10ps.")
@click.option("--name")
@click.pass_obj
def analysis_tran(st, stop, max_step, name):
    """Transient (time domain)."""
    _add_analysis(st, "tran", name, {"stop": stop, "max_step": max_step})


@analysis.command("hb")
@click.option("--freq", required=True, help="Fundamental, e.g. 1GHz.")
@click.option("--order", type=click.IntRange(min=1), default=5, show_default=True)
@click.option("--name")
@click.pass_obj
def analysis_hb(st, freq, order, name):
    """Single-tone harmonic balance."""
    _add_analysis(st, "hb", name, {"freq": freq, "order": order})


@analysis.command("sweep")
@click.argument("variable")
@click.option("--target", required=True, help="Analysis to repeat, e.g. SP1.")
@grid_options
@click.option("--name")
@click.pass_obj
def analysis_sweep(st, variable, target, start, stop, step, points, name):
    """Repeat an analysis while VARIABLE changes."""
    def guard(p):
        if pj.find(p, "analyses", target)["type"] == "sweep":
            raise pj.ProjectError("Nested sweeps are not supported.")
        if variable not in p["variables"]:
            raise pj.ProjectError(f"No variable {variable!r}. Set it first with 'var {variable}=...'.")
    _add_analysis(st, "sweep", name, {"variable": variable, "target": target, "start": start,
                                      "stop": stop, **_grid(step, points)}, guard)


@analysis.command("remove")
@click.argument("name")
@click.pass_obj
def analysis_remove(st, name):
    """Remove an analysis."""
    edit(st, lambda p: pj.remove(p, "analyses", name))
    emit(st, {"ok": True, "removed": name}, f"Removed {name}")


# -- simulate --------------------------------------------------------------
@cli.group()
def simulate():
    """Run the real ADS simulator."""


def _simulate(st, text, folder, timeout):
    if st.dry_run:
        return emit(st, {"ok": True, "dry_run": True, "netlist": text}, text.rstrip())
    out = ads.simulate(text, folder, timeout)
    sets = rs.parse_dump(ads.dump_dataset(out["dataset"]))
    out |= {"ok": True, "sets": {n: list(s["variables"]) for n, s in sets.items()}}
    emit(st, out, "\n".join([f"Dataset: {out['dataset']}"] + out["warnings"]
                            + [f"  {n}: {', '.join(v)}" for n, v in out["sets"].items()]))


@simulate.command("run")
@click.option("--timeout", default=300, show_default=True, help="Seconds.")
@click.pass_obj
def simulate_run(st, timeout):
    """Simulate the project."""
    path = need_path(st)
    _simulate(st, nl.build(pj.load(path)), run_dir(path), timeout)


@simulate.command("netlist")
@click.argument("file", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", required=True, type=click.Path(file_okay=False), help="Folder for the results.")
@click.option("--timeout", default=300, show_default=True, help="Seconds.")
@click.pass_obj
def simulate_netlist(st, file, out, timeout):
    """Simulate an existing netlist FILE, such as one saved by ADS."""
    with open(file, encoding="utf-8", errors="replace") as f:
        _simulate(st, f.read(), out, timeout)


# -- results ---------------------------------------------------------------
@cli.group()
def results():
    """Read, export and plot results."""


def result_options(f):
    f = click.option("--set", "set_name", help="Result set, e.g. SP1.")(f)
    return click.option("--dataset", type=click.Path(dir_okay=False),
                        help="Read this .ds file, not the project's last run.")(f)


STYLE = click.option("--format", "style", type=click.Choice(["ri", "db", "mag", "phase"]),
                     default="ri", show_default=True, help="ri = real/imaginary.")


def _load(st, dataset, set_name):
    if not dataset:
        path = need_path(st)
        dataset = os.path.join(run_dir(path), pj.load(path)["name"] + ".ds")
    return rs.pick(rs.parse_dump(ads.dump_dataset(dataset)), set_name)


@results.command("show")
@click.argument("names", nargs=-1)
@STYLE
@click.option("--limit", default=20, show_default=True, help="Rows per trace, evenly spaced. 0 = all.")
@result_options
@click.pass_obj
def results_show(st, names, style, limit, dataset, set_name):
    """Print values of NAMES (default: all)."""
    title, r = _load(st, dataset, set_name)
    names = rs.numeric(r, names)
    x_name, traces, lines = r["independent"][-1], [], []
    for t in r["traces"]:
        total = len(t["x"])
        keep = range(total)
        if limit and total > limit:
            keep = sorted({round(k * (total - 1) / max(limit - 1, 1)) for k in range(limit)})
        rows = [{x_name: t["x"][k], **{n: rs.fmt(t["data"][n][k], style) for n in names}} for k in keep]
        traces.append({"outer": t["outer"], "total_points": total, "shown_points": len(rows), "rows": rows})
        lines.append(f"{title} {t['outer'] or ''} ({len(rows)} of {total} points, {style})")
        lines.append("  ".join(f"{h:>24}" for h in [x_name, *names]))
        for row in rows:
            lines.append("  ".join(f"{_cell(v):>24}" for v in row.values()))
    emit(st, {"set": title, "format": style, "traces": traces}, "\n".join(lines))


def _cell(v):
    if v is None:
        return "-inf"
    return f"{v[0]:.6g}{v[1]:+.6g}j" if isinstance(v, list) else f"{v:.6g}"


@results.command("at")
@click.argument("name")
@click.argument("x", type=float)
@STYLE
@result_options
@click.pass_obj
def results_at(st, name, x, style, dataset, set_name):
    """Value of NAME at X (Hz or seconds), e.g. at 'S[2,1]' 2e9 --format db."""
    title, r = _load(st, dataset, set_name)
    values = [{**v, "value": rs.fmt(v["value"], style)} for v in rs.at(r, name, x)]
    emit(st, {"set": title, "name": name, "x": x, "format": style, "values": values},
         "\n".join(f"{name} at {x:g} = {_cell(v['value'])}" + (f" {v['outer']}" if v["outer"] else "")
                   + (" (interpolated)" if v["interpolated"] else "") for v in values))


@results.command("export")
@click.argument("file", type=click.Path(dir_okay=False))
@click.argument("names", nargs=-1)
@STYLE
@click.option("--overwrite", is_flag=True)
@result_options
@click.pass_obj
def results_export(st, file, names, style, overwrite, dataset, set_name):
    """Save to FILE: .csv, Touchstone (.s1p, .s2p, ...) or a plot (.png, .svg, .pdf).

    --format applies to plots only; CSV and Touchstone hold real/imaginary values.
    """
    if os.path.exists(file) and not overwrite:
        raise rs.ResultError(f"{file} already exists. Use --overwrite to replace it.")
    title, r = _load(st, dataset, set_name)
    ext = os.path.splitext(file)[1].lower()
    if ext == ".csv":
        rs.write_csv(r, file, rs.numeric(r, names))
    elif ext in (".png", ".svg", ".pdf"):
        names = rs.numeric(r, names)
        if style == "ri" and any(r["variables"][n] == "c" for n in names):
            raise rs.ResultError("Complex results need --format db, mag or phase to plot.")
        rs.plot(r, file, names, style, title)
    elif ext[:2] == ".s" and ext[-1] == "p":
        rs.write_touchstone(r, file)
    else:
        raise rs.ResultError(f"Unknown file type {ext!r}. Use .csv, .sNp, .png, .svg or .pdf.")
    size = os.path.getsize(file)
    emit(st, {"ok": True, "file": os.path.abspath(file), "bytes": size}, f"Saved {file} ({size:,} bytes)")


@cli.command("status")
@click.pass_obj
def status(st):
    """Check that ADS is installed."""
    root = ads.find_ads()
    emit(st, {"ok": True, "ads_dir": root, "project": st.path}, f"ADS: {root}\nProject: {st.path or 'none'}")


@cli.command("repl", hidden=True)
@click.pass_obj
def repl(st):
    """Interactive shell."""
    from .utils.repl_skin import ReplSkin
    skin = ReplSkin("ads", version=__version__,
                    history_file=os.path.join(tempfile.gettempdir(), "cli-anything-ads-history"))
    click.echo(f"cli-anything-ads {__version__}. Type 'help' or 'exit'.")
    session = skin.create_prompt_session() if sys.stdin.isatty() else None
    while True:
        try:
            line = skin.get_input(session, project_name=st.path or "") if session else input()
        except (EOFError, KeyboardInterrupt):
            break
        if line.strip() in ("exit", "quit"):
            break
        try:
            args = shlex.split(line, posix=True) if "\\" not in line else shlex.split(line.replace("\\", "/"))
            if args:
                cli.main(["--help"] if args == ["help"] else args, obj=st, standalone_mode=False,
                         prog_name="ads")
        except click.ClickException as e:
            e.show()
        except (click.exceptions.Exit, click.Abort):
            pass
        except ValueError as e:
            click.echo(f"Error: {e}", err=True)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    cli(prog_name="cli-anything-ads")


if __name__ == "__main__":
    main()
