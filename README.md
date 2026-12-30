# ads-cli

Build circuits, run them in Keysight ADS and read the results, all from the command line. It can be used by people or by AI coding agents.

It drives the simulator that comes with ADS (`hpeesofsim`), so you need Windows, your own ADS installation and a licence that covers the simulator. It does not open or edit ADS schematics or layouts.

![S-parameters of the example low-pass filter](example/lowpass.png)

## Install

Needs Python 3.10 or newer.

    git clone https://github.com/thenegm/ads-cli
    cd ads-cli
    python -m venv .venv
    .venv\Scripts\python -m pip install -e "agent-harness[plot,test]"
    .venv\Scripts\cli-anything-ads status

## Use

See the [guide and worked example](agent-harness/cli_anything/ads/README.md). AI agents should read [SKILL.md](agent-harness/cli_anything/ads/skills/SKILL.md). [ADS.md](agent-harness/ADS.md) explains how it talks to ADS, and [TEST.md](agent-harness/cli_anything/ads/tests/TEST.md) lists what has been tested.

## Credits

Unofficial: not made or endorsed by Keysight. Contains no Keysight software.
Built with the [CLI-Anything](https://github.com/HKUDS/CLI-Anything) method; `utils/repl_skin.py` is copied from that project. Apache License 2.0, see [LICENSE](agent-harness/LICENSE).
