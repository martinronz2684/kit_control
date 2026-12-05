"""Kit Control (PC) gegen einen Demo-kitd: koppeln, zur Druckseite, „Aufheizen“ und „Heizen aus“ mit der Maus
klicken und nachsehen, was beim Pi ankommt und was Kit Control meldet. Ausgabe: Zeilen „STEUERUNG …“."""
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
home = tempfile.mkdtemp(prefix="pc-home-")
os.environ.update(HOME=home, KIT_STATE_DIR=tempfile.mkdtemp(prefix="kitd-"), KIT_DEMO="1", KIT_REMOTE="1",
                  KIT_LOOPBACK_TRUSTED="0", KIT_UPDATE_REPO="invalid/none", QT_QPA_PLATFORM="offscreen")
sys.path[:0] = [ROOT, os.path.join(ROOT, "desktop")]

from http.server import ThreadingHTTPServer  # noqa: E402
import secrets  # noqa: E402
from kitd import diag, server  # noqa: E402

diag.capture()
server.WORKER.start()
srv = ThreadingHTTPServer(("127.0.0.1", 8080), server.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cid, key = secrets.token_hex(8), secrets.token_hex(32)
server.PAIR.data["clients"][cid] = {"name": "Test-PC", "kind": "pc", "key": key, "created": 0, "last_seen": 0, "peer": ""}
server.PAIR._write()
cfg = os.path.join(home, ".config", "kitcontrol")
os.makedirs(cfg)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"host": "127.0.0.1", "check_updates": False, "auto_connect": True, "lang": "de",
               "pairings": {server.PAIR.device_id: {"client_id": cid, "key": key}}}, f)

from PySide6.QtCore import QEvent, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from kitcontrol import main as M  # noqa: E402

def say(t):
    print("STEUERUNG " + t, flush=True)


def run(app, engine, backend):
    root = engine.rootObjects()[0]
    root.setProperty("width", 1360)
    root.setProperty("height", 860)
    toasts = []
    backend.message.connect(lambda t, k: toasts.append(f"{k}: {t}"))

    def find(text):
        for it in root.findChildren(QQuickItem):
            try:
                if it.property("text") == text and it.isVisible() and it.metaObject().indexOfSignal("clicked()") >= 0:
                    return it
            except Exception:
                pass
        return None

    def click(text):
        b = find(text)
        if b is None:
            say(f"FEHLER: Knopf „{text}“ nicht gefunden"); return
        pt = b.mapToScene(QPointF(b.width() / 2, b.height() / 2))
        say(f"„{text}“: enabled={b.property('enabled')} bei {pt.x():.0f},{pt.y():.0f}")
        for kind, btns in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
            app.sendEvent(root, QMouseEvent(kind, pt, root.mapToGlobal(pt), Qt.LeftButton, btns, Qt.NoModifier))
            app.processEvents()

    def report(text):
        n = len(diag.CMDS)
        say(f"nach „{text}“: Pi bekam {[e['cmd'] for e in diag.CMDS]} → {[e['result'] for e in diag.CMDS]}")
        say(f"Kit Control meldet: {toasts[-3:]}")
        say(f"Protokoll Pi: {[ln for _, ln in list(diag.LOG)[-4:]]}")
        return n

    backend.connectHost("127.0.0.1")
    t0 = time.time()

    def wait_connected():
        if not backend.connected or not backend.kit.get("remote_control"):
            if time.time() - t0 > 20:
                say(f"FEHLER: nicht verbunden (connected={backend.connected}, kit={dict(backend.kit) if backend.kit else {}})")
                app.exit(1); return
            QTimer.singleShot(300, wait_connected); return
        say(f"verbunden, remote_control={backend.kit.get('remote_control')}, Kit-Zustand {backend.kit.get('state')}")
        root.setProperty("page", 4)
        QTimer.singleShot(800, lambda: (click("Aufheizen"), QTimer.singleShot(2500, step2)))

    def step2():
        report("Aufheizen")
        click("Heizen aus")
        QTimer.singleShot(2500, lambda: (report("Heizen aus"), root.grabWindow().save("pc-steuerung.png"), app.exit(0)))
    wait_connected()


M._selftest_mouse = lambda app, engine, backend, out: run(app, engine, backend)
sys.argv += ["--selftest-mouse", tempfile.mkdtemp()]
sys.exit(M.main())
