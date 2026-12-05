"""Diagnose ohne SSH: die letzten Zeilen von kitd und die letzten Bedienbefehle mit Ergebnis und Dauer.

Kit Control (PC) holt das über GET /api/diag und legt es als Textdatei ab."""
import collections
import sys
import threading
import time

LOG: collections.deque = collections.deque(maxlen=400)   # (Zeit, Zeile)
CMDS: collections.deque = collections.deque(maxlen=60)   # je Befehl: Zeiten und Ergebnis
_lock = threading.Lock()


class _Tee:
    """Schreibt weiter ins Journal und merkt sich die letzten Zeilen."""

    def __init__(self, out):
        self.out, self.buf = out, ""

    def write(self, s):
        self.out.write(s)
        with _lock:
            self.buf += s
            *lines, self.buf = self.buf.split("\n")
            for ln in lines:
                if ln.strip():
                    LOG.append((time.time(), ln))
        return len(s)

    def flush(self):
        self.out.flush()

    def __getattr__(self, name):
        return getattr(self.out, name)


def capture():
    if not isinstance(sys.stdout, _Tee):
        sys.stdout = _Tee(sys.stdout)
        sys.stderr = _Tee(sys.stderr)


def cmd_queued(cmd: dict) -> dict:
    """Eintrag für einen Befehl; der Worker trägt Start, Ende und Ergebnis nach."""
    e = {"cmd": {k: v for k, v in cmd.items() if k != "data"}, "queued": time.time(), "start": None, "end": None,
         "result": None}
    CMDS.append(e)
    return e


def snapshot() -> dict:
    with _lock:
        log = [f"{time.strftime('%H:%M:%S', time.localtime(t))} {ln}" for t, ln in LOG]
    return {"log": log, "commands": list(CMDS)}
