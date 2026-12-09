#!/usr/bin/env python3
"""Run: python3 tests/test_inspect.py (from the skill folder). Exit 0 = pass."""
import json, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
script = here.parent / "scripts" / "inspect_replays.py"


def run(*extra):
    out = subprocess.run([sys.executable, "-I", str(script), str(here / "fixture"), *extra],
                         check=True, capture_output=True, text=True).stdout
    return {c["scene"]: c for c in json.loads(out)["replay_candidates"]}


plain = run()
assert set(plain) == {"lake", "missing_label"}, plain
assert plain["lake"]["suggested_target"] == "lake"
assert plain["missing_label"]["suggested_target"] is None

full = run("--hook", "register_scene", "--suffix", "_scene")
assert set(full) == {"lake", "missing_label", "picnic", "rooftop"}, sorted(full)
assert full["picnic"]["suggested_target"] == "picnic_scene"
assert full["picnic"]["target_declarations"][0]["parameters"] == "fast=False"
assert full["picnic"]["registrations"][0]["hook"] == "register_scene"
assert "commented_out" not in full
print("ok")
