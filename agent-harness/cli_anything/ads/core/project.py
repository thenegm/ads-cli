"""Project file (JSON): circuit, analyses and undo history."""
import copy
import json
import os
import re
import tempfile

NAME = re.compile(r"^[A-Za-z_]\w*$")
NODE = re.compile(r"^\w+$")
KEY = re.compile(r"^[A-Za-z_]\w*(\[\d+(,\d+)?\])?$")
MAX_UNDO = 50


class ProjectError(ValueError):
    pass


def check(pattern, value, what):
    if not pattern.match(value):
        raise ProjectError(f"Invalid {what}: {value!r}")
    return value


def new(name):
    return {"name": check(NAME, name, "project name"), "variables": {}, "components": [],
            "analyses": [], "undo": [], "redo": []}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ProjectError(f"No project at {path}. Create it with 'project new'.")
    except json.JSONDecodeError as e:
        raise ProjectError(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict) or not {"name", "components", "analyses"} <= data.keys():
        raise ProjectError(f"{path} is not an ADS CLI project.")
    return data


def save(path, project):
    """Write to a temporary file and swap it in, so a crash never leaves half a project."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(project, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _state(p):
    return copy.deepcopy({k: p[k] for k in ("variables", "components", "analyses")})


def checkpoint(p):
    p["undo"] = (p["undo"] + [_state(p)])[-MAX_UNDO:]
    p["redo"] = []


def step(p, source, target):
    if not p[source]:
        raise ProjectError(f"Nothing to {source}.")
    p[target].append(_state(p))
    p.update(p[source].pop())


def find(p, kind, name):
    for item in p[kind]:
        if item["name"] == name:
            return item
    raise ProjectError(f"No {kind[:-1] if kind != 'analyses' else 'analysis'} named {name!r}.")


def _unique(p, name):
    if any(i["name"] == name for i in p["components"] + p["analyses"]):
        raise ProjectError(f"{name!r} is already used.")


def parse_params(pairs):
    out = {}
    for pair in pairs:
        key, eq, value = pair.partition("=")
        if not eq or not value.strip() or "\n" in value:
            raise ProjectError(f"Expected KEY=VALUE, got {pair!r}")
        out[check(KEY, key.strip(), "parameter")] = value.strip()
    return out


def add_component(p, kind, name, nodes, params):
    check(NAME, kind, "component type")
    check(NAME, name, "component name")
    if not nodes:
        raise ProjectError("A component needs at least one node.")
    for n in nodes:
        check(NODE, n, "node")
    _unique(p, name)
    item = {"name": name, "type": kind, "nodes": list(nodes), "params": params}
    p["components"].append(item)
    return item


def add_analysis(p, kind, name, params):
    if not name:
        n = 1
        while any(a["name"] == f"{kind.upper()}{n}" for a in p["analyses"] + p["components"]):
            n += 1
        name = f"{kind.upper()}{n}"
    check(NAME, name, "analysis name")
    _unique(p, name)
    item = {"name": name, "type": kind, "params": params}
    p["analyses"].append(item)
    return item


def remove(p, kind, name):
    item = find(p, kind, name)
    if kind == "analyses":
        used = [a["name"] for a in p["analyses"] if a["params"].get("target") == name]
        if used:
            raise ProjectError(f"{name} is used by sweep {used[0]}. Remove that first.")
    p[kind].remove(item)
    return item
