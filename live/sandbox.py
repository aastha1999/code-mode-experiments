"""Run model-written Python in a network-free Docker container.

The host process never executes the generated string. The container can read
the mounted issue file and the two runtime files. It has no credentials and
no network.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent / "sandbox_runtime"
IMAGE = "python:3.12-slim"


def _socket_from(value: str) -> Path | None:
    if value.startswith("unix://"):
        return Path(value.removeprefix("unix://"))
    return None


def docker_host() -> str | None:
    """Use a Docker socket that exists. A stale DOCKER_HOST is ignored."""
    candidates = []
    configured = os.environ.get("DOCKER_HOST")
    if configured:
        candidates.append(configured)
    candidates.append("unix://" + str(Path.home() / ".colima" / "default" / "docker.sock"))
    candidates.append("unix://" + str(Path.home() / ".docker" / "run" / "docker.sock"))
    for candidate in candidates:
        socket = _socket_from(candidate)
        if socket is not None and socket.exists():
            return candidate
        if socket is None:
            return candidate
    return None


def _docker_env() -> dict[str, str]:
    env = {key: os.environ[key] for key in ("PATH", "HOME") if os.environ.get(key)}
    host = docker_host()
    if host:
        env["DOCKER_HOST"] = host
    return env


def docker_ready() -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            ["docker", "image", "inspect", IMAGE],
            capture_output=True,
            text=True,
            env=_docker_env(),
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if completed.returncode != 0:
        return False, completed.stderr.strip() or "python:3.12-slim is not present"
    return True, ""


def run_program(code: str, issues: list[dict]) -> dict:
    """Return the program's stdout payload. Failures stay inside the result."""
    ready, detail = docker_ready()
    if not ready:
        return {"ok": False, "error": f"sandbox unavailable: {detail}", "sandbox": True}
    # Colima mounts the home directory into the VM. /var/folders is not visible there,
    # and Docker then creates the mount target as an empty directory.
    scratch = Path.home() / ".cache" / "code-mode-experiment"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=scratch) as directory:
        root = Path(directory)
        (root / "program.py").write_text(code, encoding="utf-8")
        (root / "issues.json").write_text(json.dumps(issues), encoding="utf-8")
        command = [
            "docker", "run", "--rm",
            "--network", "none",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", "256m",
            "--pids-limit", "64",
            "--user", "65534:65534",
            "-v", f"{root / 'issues.json'}:/data/issues.json:ro",
            "-v", f"{root / 'program.py'}:/work/program.py:ro",
            "-v", f"{RUNTIME / 'api.py'}:/work/api.py:ro",
            "-v", f"{RUNTIME / 'runner.py'}:/work/runner.py:ro",
            "-e", "ISSUES_PATH=/data/issues.json",
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", "HOME=/tmp",
            "--tmpfs", "/tmp:rw,nosuid,size=16m",
            "--workdir", "/work",
            IMAGE,
            "python", "-s", "runner.py",
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                env=_docker_env(),
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "sandbox timed out after 30 seconds", "sandbox": True}
    stdout = completed.stdout.strip()
    if not stdout:
        return {
            "ok": False,
            "error": completed.stderr.strip() or f"container exited {completed.returncode}",
            "sandbox": True,
        }
    try:
        payload = json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError:
        payload = {"ok": False, "error": stdout[-2000:], "sandbox": True}
    payload["sandbox"] = True
    return payload
