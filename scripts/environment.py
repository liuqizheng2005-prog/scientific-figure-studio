"""Report actual local tool availability without changing installations."""
import importlib
import importlib.metadata
import os
import shutil
import subprocess
import sys
from pathlib import Path


TOOLS = ("python", "code", "fiji", "inkscape")
PACKAGES = {"matplotlib": "matplotlib", "numpy": "numpy", "scipy": "scipy", "PIL": "Pillow"}


def probe(tool):
    if tool == "python":
        versions = {}
        for module, distribution in PACKAGES.items():
            try:
                importlib.import_module(module)
                versions[distribution] = importlib.metadata.version(distribution)
            except (ImportError, OSError) as exc:
                return dict(ok=False, executable=sys.executable, error=str(exc), packages=versions)
        return dict(ok=True, executable=sys.executable, version=sys.version.split()[0], packages=versions)

    defaults = {
        "code": shutil.which("code") or "code",
        "fiji": shutil.which("fiji") or "fiji",
        "inkscape": shutil.which("inkscape") or "inkscape",
    }
    command = [os.environ.get(f"SCIENTIFIC_FIGURE_{tool.upper()}", defaults[tool])]
    if not Path(command[0]).is_absolute():
        return dict(ok=False, command=command, error="Use an absolute executable path")
    if tool == "fiji":
        command += ["--heap=512m", "--headless"]
    command.append("--version")
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(ok=False, command=command, error=str(exc))
    stdout, stderr = proc.stdout.strip(), proc.stderr.strip()
    has_version = bool(stdout) or (tool == "fiji" and "Jaunch v" in stderr)
    return dict(ok=proc.returncode == 0 and has_version, command=command,
                returncode=proc.returncode, stdout=stdout, stderr=stderr)
