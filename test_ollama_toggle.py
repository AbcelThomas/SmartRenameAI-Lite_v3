"""
Scenario tests for OllamaServeThread — no real Ollama needed.
Run with: python test_ollama_toggle.py
"""
import os, sys, subprocess as _sp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)

import urllib.request
import shutil
from gui.command_centre.workers import OllamaServeThread


def _run(thread, timeout_ms=5000):
    signals = []
    thread.started_ok.connect(lambda: signals.append("ok"))
    thread.startup_failed.connect(lambda r: signals.append(f"fail:{r[:30]}"))
    thread.start()
    thread.wait(timeout_ms)
    # Process queued cross-thread signals before returning
    app.processEvents()
    return signals


# ─── helpers ──────────────────────────────────────────────────────────────────

class _MockSuccess:
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read(self): return b"{}"

def _success_urlopen(url, timeout=None):
    return _MockSuccess()

def _fail_urlopen(url, timeout=None):
    raise OSError("refused")

_real_urlopen = urllib.request.urlopen
_real_which   = shutil.which
_real_Popen   = _sp.Popen


class _FakePopen:
    """Simulates `ollama serve` that exits immediately (port already bound)."""
    returncode = 1
    stdout = iter([])
    def poll(self): return 1
    def terminate(self): pass
    def kill(self): pass
    def wait(self, timeout=None): return 1


# ─── Scenario 1: already running (fast-path) ──────────────────────────────────

urllib.request.urlopen = _success_urlopen

t1 = OllamaServeThread("http://127.0.0.1:11434")
sig1 = _run(t1)

urllib.request.urlopen = _real_urlopen

print(f"Scenario 1 (already running, fast-path):         {sig1}")
assert sig1 == ["ok"], f"FAIL: {sig1}"
print("  PASS")


# ─── Scenario 2: binary not found ─────────────────────────────────────────────

urllib.request.urlopen = _fail_urlopen
shutil.which = lambda name: None

t2 = OllamaServeThread("http://127.0.0.1:11434")
sig2 = _run(t2)

urllib.request.urlopen = _real_urlopen
shutil.which = _real_which

print(f"Scenario 2 (binary not found):                   {sig2}")
assert sig2 and sig2[0].startswith("fail:"), f"FAIL: {sig2}"
print("  PASS")


# ─── Scenario 3: process exits code 1 but endpoint IS reachable ───────────────
# This was the original bug — ollama exits with 1 because port is in use,
# but the endpoint is still reachable.

call_count = [0]

def _fail_then_succeed(url, timeout=None):
    call_count[0] += 1
    if call_count[0] <= 2:
        raise OSError("not ready")
    return _MockSuccess()

urllib.request.urlopen = _fail_then_succeed
_sp.Popen = lambda *a, **kw: _FakePopen()

t3 = OllamaServeThread("http://127.0.0.1:11434")
sig3 = _run(t3, timeout_ms=8000)

urllib.request.urlopen = _real_urlopen
_sp.Popen = _real_Popen

print(f"Scenario 3 (exit code 1, port already in use):   {sig3}")
assert sig3 == ["ok"], f"FAIL: {sig3}"
print("  PASS")


# ─── Scenario 4: process exits code 1 AND endpoint unreachable ────────────────
# This is a genuine failure — should emit startup_failed.

urllib.request.urlopen = _fail_urlopen
_sp.Popen = lambda *a, **kw: _FakePopen()

t4 = OllamaServeThread("http://127.0.0.1:11434")
sig4 = _run(t4, timeout_ms=8000)

urllib.request.urlopen = _real_urlopen
_sp.Popen = _real_Popen

print(f"Scenario 4 (exit code 1, endpoint unreachable):  {sig4}")
assert sig4 and sig4[0].startswith("fail:"), f"FAIL: {sig4}"
print("  PASS")


print()
print("=" * 48)
print("  ALL 4 OLLAMA SCENARIOS PASS")
print("=" * 48)
