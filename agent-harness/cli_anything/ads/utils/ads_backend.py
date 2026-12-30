"""Runs the real ADS programs: hpeesofsim (simulate) and dsdump (read datasets)."""
import glob
import os
import re
import subprocess


class AdsError(RuntimeError):
    pass


def find_ads():
    """ADS install folder: $ADS_DIR, then $HPEESOF_DIR, then the newest one installed."""
    candidates = [os.environ.get("ADS_DIR"), os.environ.get("HPEESOF_DIR")]
    installed = glob.glob(r"C:\Program Files\Keysight\ADS*")
    installed.sort(key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(p))],
                   reverse=True)
    for path in candidates + installed:
        if path and os.path.isfile(os.path.join(path, "bin", "hpeesofsim.exe")):
            return path
    raise AdsError("Keysight ADS not found. Install it, or set ADS_DIR to its folder.")


def _run(exe, args, cwd=None, timeout=300):
    root = find_ads()
    env = dict(os.environ, HPEESOF_DIR=root)
    # hpeesofsim needs python314.dll, which ADS keeps in tools\python.
    env["PATH"] = os.pathsep.join(
        [os.path.join(root, "bin"), os.path.join(root, "tools", "python"), env.get("PATH", "")])
    try:
        return subprocess.run([os.path.join(root, "bin", exe), *args], cwd=cwd, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AdsError(f"{exe} was stopped after {timeout} s. Raise --timeout if it needs longer.")


def _messages(log, word):
    """Message blocks starting with e.g. 'Error' or 'Warning', with their indented detail."""
    out, block = [], None
    for line in log.splitlines():
        if re.match(rf"\s*{word}\b", line, re.I):
            block = [line.strip()]
            out.append(block)
        elif block is not None and line.startswith((" ", "\t")) and line.strip():
            block.append(line.strip())
        else:
            block = None
    return [" ".join(b) for b in out]


def simulate(netlist_text, run_dir, timeout=300):
    """Simulate a netlist in run_dir. Returns the dataset path, warnings and log path."""
    os.makedirs(run_dir, exist_ok=True)
    # Clear the previous dataset so a failed run can never show old results.
    for old in glob.glob(os.path.join(glob.escape(run_dir), "*.ds")):
        os.remove(old)
    with open(os.path.join(run_dir, "netlist.net"), "w", encoding="utf-8", newline="\n") as f:
        f.write(netlist_text)
    proc = _run("hpeesofsim.exe", ["netlist.net"], cwd=run_dir, timeout=timeout)
    log_path = os.path.join(run_dir, "simulation.log")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(proc.stdout)
    datasets = glob.glob(os.path.join(glob.escape(run_dir), "*.ds"))
    errors = _messages(proc.stdout, "Error")
    if proc.returncode or errors or not datasets:
        detail = "\n".join(errors) or proc.stdout.strip()[-1500:] or "no output"
        raise AdsError(f"ADS simulation failed (exit {proc.returncode}):\n{detail}\nLog: {log_path}")
    return {"dataset": datasets[0], "warnings": _messages(proc.stdout, "Warning"), "log": log_path}


def dump_dataset(path):
    if not os.path.isfile(path):
        raise AdsError(f"No dataset at {path}. Run 'simulate run' first.")
    proc = _run("dsdump.exe", [os.path.abspath(path)], timeout=120)
    if proc.returncode or "Vectorset name" not in proc.stdout:
        raise AdsError(f"dsdump could not read {path}: {proc.stdout.strip()[:500]}")
    return proc.stdout


def device_help(name=None):
    return _run("hpeesofsim.exe", ["-help", *([name] if name else [])], timeout=60).stdout.strip()
