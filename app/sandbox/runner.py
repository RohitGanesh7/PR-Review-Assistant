"""Isolated test runner supporting ephemeral Docker containers and local temp sandboxes."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from app.config import Settings, get_settings
from app.models.schemas import SandboxRunResult


class SandboxRunner:
    """Executes test commands in an isolated temp directory or Docker container."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _docker_available(self) -> bool:
        if not shutil.which("docker"):
            return False
        try:
            proc = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    def _materialize_files(self, root: Path, files: dict[str, str]) -> None:
        root_resolved = root.resolve()
        for rel_path, content in files.items():
            clean_rel = rel_path.lstrip("/\\")
            target = (root_resolved / clean_rel).resolve()
            if not str(target).startswith(str(root_resolved)):
                raise ValueError(f"Unsafe file path outside sandbox: {rel_path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def run_tests(self, files: dict[str, str], command: str) -> SandboxRunResult:
        """Run `command` against `files` in Docker (if enabled/available) or local temp dir."""
        mode = self.settings.sandbox_mode
        use_docker = mode == "docker" or (mode == "auto" and self._docker_available())

        with tempfile.TemporaryDirectory(prefix="pr_triage_sbx_") as tmp:
            workdir = Path(tmp)
            self._materialize_files(workdir, files)

            start = time.perf_counter()
            if use_docker:
                return self._run_docker(workdir, command, start)
            return self._run_local(workdir, command, start)

    def _run_docker(self, workdir: Path, command: str, start: float) -> SandboxRunResult:
        docker_cmd = [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--memory=512m",
            "--cpus=1",
            "-v",
            f"{workdir.resolve()}:/workspace",
            "-w",
            "/workspace",
            self.settings.sandbox_docker_image,
            "sh",
            "-c",
            command,
        ]
        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=self.settings.sandbox_timeout_seconds,
                check=False,
            )
            duration_ms = int((time.perf_counter() - start) * 1000)
            return SandboxRunResult(
                mode="docker",
                command=command,
                exit_code=proc.returncode,
                passed=proc.returncode == 0,
                stdout=proc.stdout[-4000:],
                stderr=proc.stderr[-4000:],
                duration_ms=duration_ms,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            return SandboxRunResult(
                mode="docker",
                command=command,
                exit_code=124,
                passed=False,
                stdout=(exc.stdout or "")[-2000:] if isinstance(exc.stdout, str) else "",
                stderr=f"Sandbox timed out after {self.settings.sandbox_timeout_seconds}s",
                duration_ms=duration_ms,
            )

    def _run_local(self, workdir: Path, command: str, start: float) -> SandboxRunResult:
        args = shlex.split(command, posix=(os.name != "nt"))
        if args and args[0] == "pytest":
            args = ["python", "-m", "pytest", *args[1:]]

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(workdir.resolve())

        try:
            proc = subprocess.run(
                args,
                cwd=str(workdir),
                env=env,
                capture_output=True,
                text=True,
                timeout=self.settings.sandbox_timeout_seconds,
                check=False,
            )
            duration_ms = int((time.perf_counter() - start) * 1000)
            return SandboxRunResult(
                mode="local",
                command=command,
                exit_code=proc.returncode,
                passed=proc.returncode == 0,
                stdout=proc.stdout[-4000:],
                stderr=proc.stderr[-4000:],
                duration_ms=duration_ms,
            )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.perf_counter() - start) * 1000)
            return SandboxRunResult(
                mode="local",
                command=command,
                exit_code=124,
                passed=False,
                stderr=f"Local sandbox timed out after {self.settings.sandbox_timeout_seconds}s",
                duration_ms=duration_ms,
            )
