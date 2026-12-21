"""Run each assertion script in a separate interpreter from the project root."""
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
# Hardware mocks replace modules and mutate settings. Never share them across suites.
env = {k: v for k, v in os.environ.items() if not k.startswith(("WEEWX_", "CIRCUITPY_"))}
env.pop("PYTHONOPTIMIZE", None)
env["TZ"] = "UTC"
scripts = sorted((root / "tests").glob("test_*.py"))
if not scripts:
    raise SystemExit("No test scripts found")
for script in scripts:
    print("Running", script.name, flush=True)
    subprocess.run([sys.executable, str(script)], cwd=root, env=env, check=True)
print(f"Passed all {len(scripts)} test scripts.")
