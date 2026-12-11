"""
Background QThread workers for the Command Centre.
All heavy work runs off the GUI thread; results are delivered via signals.
Worker instances are stored on the caller to prevent premature garbage collection.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal


# ── OllamaProbeThread ─────────────────────────────────────────────────────────

class OllamaProbeThread(QThread):
    """Check Ollama availability and return (online: bool, models: list[str])."""

    result = pyqtSignal(bool, list)   # (online, model_names)

    def __init__(self, host: str = "http://127.0.0.1:11434") -> None:
        super().__init__()
        self._host = host

    def run(self) -> None:
        try:
            import urllib.request, json
            with urllib.request.urlopen(
                f"{self._host}/api/tags", timeout=3.0
            ) as resp:
                data = json.loads(resp.read())
            names = [
                e["name"]
                for e in data.get("models", [])
                if "name" in e
            ]
            self.result.emit(True, sorted(names))
        except Exception:
            self.result.emit(False, [])


# ── ScanThread ────────────────────────────────────────────────────────────────

class ScanThread(QThread):
    """
    Runs InventoryService.index_folder() in the background.
    Emits progress(done, total, message) and finished_ok(InventoryResult).
    """

    progress   = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object)   # InventoryResult
    failed     = pyqtSignal(str)

    def __init__(self, inventory_service, folder: Path, recursive: bool) -> None:
        super().__init__()
        self._svc       = inventory_service
        self._folder    = folder
        self._recursive = recursive

    def run(self) -> None:
        try:
            self.progress.emit(0, 1, f"Scanning {self._folder.name}…")
            result = self._svc.index_folder(self._folder, recursive=self._recursive)
            self.progress.emit(1, 1, f"Scan complete: {result.files_seen} files")
            self.finished_ok.emit(result)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


# ── AnalyzeThread ─────────────────────────────────────────────────────────────

class AnalyzeThread(QThread):
    """
    Runs SmartRenamePipeline.analyze_folder() in the background.
    Emits progress(done, total, message) and finished_ok(AnalysisReport).
    """

    progress    = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object)   # AnalysisReport
    failed      = pyqtSignal(str)

    def __init__(
        self,
        pipeline,
        folder: Path,
        recursive: bool,
        move_duplicates: bool,
    ) -> None:
        super().__init__()
        self._pipeline        = pipeline
        self._folder          = folder
        self._recursive       = recursive
        self._move_duplicates = move_duplicates

    def run(self) -> None:
        try:
            report = self._pipeline.analyze_folder(
                self._folder,
                recursive=self._recursive,
                move_duplicates=self._move_duplicates,
                progress=lambda done, total, msg: self.progress.emit(done, total, msg),
                should_cancel=self.isInterruptionRequested,
            )
            self.finished_ok.emit(report)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


# ── ExecuteThread ──────────────────────────────────────────────────────────────

class ExecuteThread(QThread):
    """
    Runs SmartRenamePipeline.execute_approved() in the background.
    Emits progress(done, total, message) and finished_ok(list[ExecutionResult]).
    """

    progress    = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object)   # list[ExecutionResult]
    failed      = pyqtSignal(str)

    def __init__(self, pipeline, operation_ids: list[int]) -> None:
        super().__init__()
        self._pipeline = pipeline
        self._ids      = operation_ids

    def run(self) -> None:
        try:
            results = self._pipeline.execute_approved(
                self._ids,
                progress=lambda done, total, msg: self.progress.emit(done, total, msg),
            )
            self.finished_ok.emit(results)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


# ── UptimeThread ──────────────────────────────────────────────────────────────

class UptimeThread(QThread):
    """Emits tick(elapsed_seconds) every second for the uptime display."""

    tick = pyqtSignal(int)

    def __init__(self) -> None:
        super().__init__()
        self._start = time.monotonic()

    def run(self) -> None:
        while not self.isInterruptionRequested():
            elapsed = int(time.monotonic() - self._start)
            self.tick.emit(elapsed)
            self.msleep(1000)


# ── OllamaServeThread ─────────────────────────────────────────────────────────

class OllamaServeThread(QThread):
    """
    Launches `ollama serve` as a background subprocess and supervises it.

    Signals
    -------
    started_ok   — emitted once the HTTP endpoint becomes reachable (bool True).
    stopped      — emitted when the subprocess exits or is killed (exit_code: int).
    log_line     — each line of stdout/stderr from the ollama process.
    startup_failed — emitted if ollama binary is not found or startup times out.
    """

    started_ok     = pyqtSignal()          # server is reachable
    stopped        = pyqtSignal(int)       # process exit code
    log_line       = pyqtSignal(str)       # stdout/stderr text
    startup_failed = pyqtSignal(str)       # reason string

    # How long to wait for the HTTP endpoint to respond before giving up
    _STARTUP_TIMEOUT_S = 20
    # How often to poll the endpoint during startup
    _POLL_INTERVAL_S   = 0.5

    def __init__(self, host: str = "http://127.0.0.1:11434",
                 models_path: str = "") -> None:
        super().__init__()
        self._host        = host
        self._models_path = models_path  # override OLLAMA_MODELS if set
        self._proc: subprocess.Popen | None = None

    # ── start the subprocess ──────────────────────────────────────────────────

    def run(self) -> None:
        import shutil
        import urllib.request

        # Fast-path: Ollama is already running — no need to launch a subprocess.
        try:
            with urllib.request.urlopen(f"{self._host}/api/tags", timeout=2.0):
                self.log_line.emit("Ollama is already running — connected to existing server.")
                self.started_ok.emit()
                # No subprocess to supervise; return immediately.
                # The stopped signal is not emitted because we did not start anything.
                return
        except Exception:
            pass  # Not reachable yet — proceed to launch.

        # Verify the binary exists before trying to launch it
        if not shutil.which("ollama"):
            self.startup_failed.emit(
                "ollama binary not found in PATH.\n"
                "Install Ollama from https://ollama.com/download and try again."
            )
            return

        try:
            # Build a clean environment, overriding OLLAMA_MODELS if needed
            import os
            env = os.environ.copy()
            if self._models_path:
                env["OLLAMA_MODELS"] = self._models_path

            self._proc = subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,                      # line-buffered
                creationflags=_CREATION_FLAGS,  # Windows: no console window
                env=env,
            )
        except FileNotFoundError:
            self.startup_failed.emit(
                "Could not launch ollama. Make sure it is installed and on PATH."
            )
            return
        except OSError as exc:
            self.startup_failed.emit(f"OS error launching ollama: {exc}")
            return

        # ── wait for the endpoint to respond ─────────────────────────────────
        import urllib.request

        deadline = time.monotonic() + self._STARTUP_TIMEOUT_S
        reachable = False

        while time.monotonic() < deadline:
            if self.isInterruptionRequested():
                self._kill()
                return

            # Check reachability FIRST — if the endpoint is already serving
            # (e.g. another instance started it, or ours started fast and
            # then exited because the port was already bound), treat it as
            # success regardless of the subprocess exit code.
            try:
                with urllib.request.urlopen(
                    f"{self._host}/api/tags", timeout=1.0
                ):
                    reachable = True
                    break
            except Exception:
                pass

            # Only after failing to reach the endpoint, check if our process
            # has already died — that's a genuine early-exit failure.
            if self._proc.poll() is not None:
                # Give the endpoint one final chance: the process may have
                # exited with code 1 because *another* ollama is already
                # listening on the port, which is fine for us.
                try:
                    with urllib.request.urlopen(
                        f"{self._host}/api/tags", timeout=2.0
                    ):
                        reachable = True
                        break
                except Exception:
                    pass
                # Endpoint still not reachable and process died — real failure.
                self.startup_failed.emit(
                    f"ollama exited (code {self._proc.returncode}) and the "
                    f"endpoint is not reachable at {self._host}.\n"
                    "Another service may be occupying the port, or Ollama "
                    "failed to start."
                )
                return

            time.sleep(self._POLL_INTERVAL_S)

        if not reachable:
            self._kill()
            self.startup_failed.emit(
                f"Ollama did not respond within {self._STARTUP_TIMEOUT_S} s."
            )
            return

        self.started_ok.emit()

        # ── stream output until process ends or interruption requested ────────
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            if self.isInterruptionRequested():
                break
            stripped = line.rstrip()
            if stripped:
                self.log_line.emit(stripped)

        self._proc.wait()
        exit_code = self._proc.returncode if self._proc.returncode is not None else -1
        self.stopped.emit(exit_code)

    # ── public stop ───────────────────────────────────────────────────────────

    def stop_server(self) -> None:
        """Request the subprocess to terminate (called from the GUI thread)."""
        self.requestInterruption()
        self._kill()

    # ── internal ─────────────────────────────────────────────────────────────

    def _kill(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                # Give it 3 s to shut down gracefully, then force-kill
                try:
                    self._proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
            except OSError:
                pass


# Windows: CREATE_NO_WINDOW prevents a terminal flash when launching ollama
try:
    _CREATION_FLAGS: int = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
except AttributeError:
    _CREATION_FLAGS = 0  # non-Windows
