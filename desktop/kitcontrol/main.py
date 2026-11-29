"""Start der Desktop-App.  python -m kitcontrol.main  [datei.stl …] [--selftest]"""
from __future__ import annotations

import os
import sys


def _base() -> str:
    # PyInstaller entpackt nach sys._MEIPASS, sonst liegt alles neben dieser Datei
    return getattr(sys, "_MEIPASS", None) and os.path.join(sys._MEIPASS, "kitcontrol") or os.path.dirname(os.path.abspath(__file__))


def _settings_file() -> str:
    if sys.platform == "win32":
        d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "KitControl")
    else:
        d = os.path.join(os.path.expanduser("~/.config"), "kitcontrol")
    return os.path.join(d, "settings.json")


def _setting(key, default=None):
    try:
        import json
        with open(_settings_file(), encoding="utf-8") as f:
            return json.load(f).get(key, default)
    except Exception:
        return default


def _splash_texts():
    """Texte des Ladefensters in der eingestellten Sprache (vor dem Laden der App)."""
    lang = "de"
    try:
        import json
        if sys.platform == "win32":
            d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "KitControl")
        else:
            d = os.path.join(os.path.expanduser("~/.config"), "kitcontrol")
        with open(os.path.join(d, "settings.json"), encoding="utf-8") as f:
            lang = json.load(f).get("lang", "de")
    except Exception:
        pass
    en = {"Starte …": "Starting …", "Slicer und Pulverprofile laden …": "Loading slicer and powder profiles …",
          "3D-Ansicht vorbereiten …": "Preparing 3D view …", "Einstellungen laden …": "Loading settings …",
          "Oberfläche wird geladen …": "Loading interface …", "Fertig": "Ready",
          "Suche nach Updates …": "Checking for updates …", "Neue Version ": "New version ",
          " verfügbar – wird gleich angeboten": " available – offered in a moment"}
    return (lambda t: en.get(t, t)) if lang == "en" else (lambda t: t)


def main() -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # desktop/
    if here not in sys.path:
        sys.path.insert(0, here)
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    if "--selftest-slice" in sys.argv:
        return _selftest_slice()

    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QFont, QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine

    selftest = "--selftest" in sys.argv
    shots = None
    mouse = None
    if "--selftest-mouse" in sys.argv:
        mouse = shots = sys.argv[sys.argv.index("--selftest-mouse") + 1]
        os.environ["KIT_PROFILE_DIR"] = os.path.join(shots, "_profile")
    elif "--screenshots" in sys.argv:
        shots = sys.argv[sys.argv.index("--screenshots") + 1]
        os.environ["KIT_PROFILE_DIR"] = os.path.join(shots, "_profile")
    files = [a for a in sys.argv[1:] if not a.startswith("--") and a != shots]

    try:                                                   # Widgets für Ladefenster und Windows-Benachrichtigung
        from PySide6.QtWidgets import QApplication
        app = QApplication(sys.argv)
    except ImportError:
        app = QGuiApplication(sys.argv)
    app.setApplicationName("Kit Control")
    app.setOrganizationName("Kit Control")
    app.setWindowIcon(QIcon(os.path.join(_base(), "assets", "mark.png")))
    if sys.platform == "win32":
        app.setFont(QFont("Segoe UI", 10))

    # Ladefenster (nicht in den automatischen Prüfungen)
    from kitcontrol.version import __version__
    splash = None
    tr = _splash_texts()
    if not (selftest or shots or "--no-splash" in sys.argv):
        try:
            from kitcontrol.splash import Splash
            splash = Splash(os.path.join(_base(), "assets"), __version__)
            splash.show()
            splash.step(0.05, tr("Starte …"))
        except Exception as e:                      # ohne Widgets geht es auch ohne Ladefenster
            print("Ladefenster:", e, file=sys.stderr)
            splash = None

    def step(v, t):
        if splash is not None:
            splash.step(v, tr(t))

    if "--splash-shot" in sys.argv:                 # Bild des Ladefensters für die Prüfung
        from kitcontrol.splash import Splash
        sp = Splash(os.path.join(_base(), "assets"), __version__)
        sp.value, sp.text = 0.62, tr("Oberfläche wird geladen …")
        sp.grab().save(sys.argv[sys.argv.index("--splash-shot") + 1])
        return 0

    # Update-Suche läuft parallel zum Laden; das Ergebnis steht im Ladefenster
    upd = {"v": None, "done": False}
    want_update = not (selftest or shots) and _setting("check_updates", True)
    if want_update:
        import threading

        def _check():
            try:
                from kitcontrol import updater
                upd["v"] = updater.check(__version__, timeout=4.0)
            except Exception:
                pass
            upd["done"] = True
        threading.Thread(target=_check, daemon=True).start()

    step(0.15, "Slicer und Pulverprofile laden …")
    from kitcontrol.backend import Backend
    step(0.40, "3D-Ansicht vorbereiten …")
    try:
        from kitcontrol import geometry  # noqa: F401  (registriert MeshGeometry/LineGeometry für QML)
    except Exception as e:               # ohne Qt Quick 3D bleibt die einfache Ansicht
        print("3D-Ansicht ohne Grafikkarte:", e, file=sys.stderr)
    step(0.55, "Einstellungen laden …")

    backend = Backend()
    engine = QQmlApplicationEngine()
    problems = []
    engine.warnings.connect(lambda ws: problems.extend(w.toString() for w in ws))
    engine.rootContext().setContextProperty("backend", backend)
    engine.rootContext().setContextProperty("assetDir", QUrl.fromLocalFile(os.path.join(_base(), "assets")).toString())
    if want_update:
        import time as _t
        step(0.62, "Suche nach Updates …")
        t_end = _t.time() + 4.0
        while not upd["done"] and _t.time() < t_end:
            app.processEvents()
            _t.sleep(0.03)
        if upd["v"]:
            backend._update = upd["v"]
            step(0.66, tr("Neue Version ") + upd["v"] + tr(" verfügbar – wird gleich angeboten"))
    step(0.70, "Oberfläche wird geladen …")
    engine.load(QUrl.fromLocalFile(os.path.join(_base(), "qml", "Main.qml")))
    if splash is not None:
        step(1.0, "Fertig")
        roots = engine.rootObjects()
        if roots:
            # sobald das Hauptfenster sein erstes Bild gezeichnet hat: Ladefenster weg
            done = {"x": False}

            def _close():
                if not done["x"]:
                    done["x"] = True
                    splash.close()
            roots[0].frameSwapped.connect(_close)
            QTimer.singleShot(3000, _close)                   # Sicherheitsnetz
        else:
            splash.close()
    if not engine.rootObjects():
        print("\n".join(problems) or "Oberfläche lädt nicht", file=sys.stderr)
        return 1

    projects = [f for f in files if f.lower().endswith(".kcp")]
    if projects:
        backend.loadProject(projects[0])
    stls = [f for f in files if f.lower().endswith(".stl")]
    if stls:
        backend.addUrls(stls)
    if mouse:
        _selftest_mouse(app, engine, backend, mouse)
        return app.exec()
    if shots:
        _screenshots(app, engine, backend, shots)
        return app.exec()
    if selftest:
        # Für die automatische Prüfung beim Bauen: Oberfläche laden, alle Seiten einmal zeigen, Fehler melden
        root = engine.rootObjects()[0]
        pages = [0]

        def step():
            if pages[0] < 5:
                root.setProperty("page", pages[0])
                pages[0] += 1
                return
            timer.stop()
            import re
            bad = [p for p in problems if re.search(
                r"is not a type|Cannot assign|Invalid property|Expected token|Syntax error|failed to load|"
                r"Non-existent|is not installed|ReferenceError|TypeError|is not defined|Unable to assign|without a camera|"
                r"Illegal property name|Illegal method name|Duplicate", p)]
            for p in problems:
                print(("FEHLER " if p in bad else "Hinweis ") + p, file=sys.stderr)
            app.exit(1 if bad else 0)
        timer = QTimer()
        timer.timeout.connect(step)
        timer.start(400)
    else:
        st = backend.core.settings
        try:
            from PySide6.QtWidgets import QSystemTrayIcon
            if QSystemTrayIcon.isSystemTrayAvailable():
                tray = QSystemTrayIcon(app.windowIcon(), app)
                tray.setToolTip("Kit Control")
                tray.show()
                backend.tray = tray
        except Exception:
            pass
        if st.get("check_updates", True) and not upd.get("done"):
            backend.check_update()
        if st.get("auto_connect", True) and st.get("host"):
            backend.connectHost(st["host"])                # zuletzt verwendeter Kit
        backend.discover()
    return app.exec()


def _screenshots(app, engine, backend, out):
    """Für die Prüfung beim Bauen: Beispielteile laden, slicen und von jeder Seite ein Bild speichern."""
    import numpy as np
    from PySide6.QtCore import QTimer
    from kitslice import stl
    os.makedirs(out, exist_ok=True)

    def box(w, d, h):
        v = np.array([[x, y, z] for x in (0, w) for y in (0, d) for z in (0, h)], float)
        f = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
             (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
        return v[np.array(f)]
    u, v = np.meshgrid(np.linspace(0, np.pi, 40), np.linspace(0, 2 * np.pi, 80))
    P = np.stack([np.sin(u) * np.cos(v) * 12, np.sin(u) * np.sin(v) * 7, np.cos(u) * 5 + 5], -1)
    a, b, c, d = P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]
    ell = np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])
    paths = []
    for name, t in (("Halter", box(30, 20, 12)), ("Linse", ell)):
        pth = os.path.join(out, name + ".stl")
        stl.save_binary(t, pth)
        paths.append(pth)
    backend.addUrls(paths + paths)
    # Laserkorrektur: künstlicher Scan des Kalibriermusters (mit Kissenverzerrung), ausgewertet wie ein echter
    try:
        import math
        from PySide6.QtGui import QImage
        from kitslice import lasercal as LC

        def laser(p):
            x, y = p[:, 0], p[:, 1]
            return np.stack([1.002 * x - 0.0012 * y + 2.5e-6 * x * y * y, 0.999 * y + 2.5e-6 * y * x * x], 1)
        g = LC.synth(600 / 25.4, laser, rot_deg=1.4)
        qi = QImage(g.data, g.shape[1], g.shape[0], g.strides[0], QImage.Format.Format_Grayscale8).copy()
        qi.setDotsPerMeterX(round(600 / 0.0254))
        qi.setDotsPerMeterY(round(600 / 0.0254))
        scan = os.path.join(out, "kalibriermuster-scan.png")
        qi.save(scan)
        backend.lcAddScans([scan])
        backend.lcAnalyze()
        backend._comp = {"enabled": True, "active": True, "scale_x_pct": 0.0, "scale_y_pct": 0.0, "skew_deg": 0.0688,
                         "lean_x_mm_per_100": 0.05, "lean_y_mm_per_100": -0.02, "grid_max_um": 142.0,
                         "info": {"measured": 1764300000, "rms_um": 3.1}}
        backend.compChanged.emit()
    except Exception as e:
        print(f"Laserkorrektur-Beispiel: {e}", flush=True)
    backend.core.slice()
    backend._slice_state = "done"
    backend.sliceChanged.emit()
    root = engine.rootObjects()[0]
    root.setProperty("width", 1360)
    root.setProperty("height", 860)
    steps = list(range(5))
    names = ["1-platzieren", "2-parameter", "3-vorschau", "4-pulver", "5-drucken"]

    def shoot():
        if not steps:
            app.exit(0)
            return
        i = steps[0]
        if root.property("page") != i:
            root.setProperty("page", i)
            QTimer.singleShot(900, shoot)
            return
        steps.pop(0)
        img = root.grabWindow()
        img.save(os.path.join(out, names[i] + ".png"))
        QTimer.singleShot(100, shoot)

    # danach: alle Seiten in mehreren Fenstergrößen auf Darstellungsfehler prüfen
    checks = []
    for lang in ("de", "en", "de-light"):
        sizes = ((1366, 768),) if lang.endswith("light") else ((1120, 720), (1280, 760), (1366, 768), (1920, 1040))
        for (w, h) in sizes:
            for pg in range(5):
                checks.append((w, h, pg, None, lang))
            checks.append((w, h, 0, "packPop", lang))       # Auto-Anordnen-Fenster
            checks.append((w, h, 0, "settingsPop", lang))   # Einstellungen
            checks.append((w, h, 0, "msgPop", lang))        # Meldungsverlauf
            checks.append((w, h, 0, "laserPop", lang))      # Laserkorrektur
            checks.append((w, h, 0, "pairPop", lang))       # Kopplung (Code eingeben)
    found = []

    def check():
        if not checks:
            uniq = list(dict.fromkeys(found))
            with open(os.path.join(out, "layout.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(uniq) or "keine Darstellungsfehler gefunden")
            try:
                sys.stdout.reconfigure(encoding="utf-8")
            except Exception:
                pass
            backend.setSetting("lang", "de")
            backend.setSetting("theme", "dark")
            for t in uniq:
                print("LAYOUT " + t, flush=True)
            print(f"LAYOUT {len(uniq)} Auffälligkeiten", flush=True)
            app.exit(0)
            return
        w, h, pg, pop, lang = checks[0]
        theme = "light" if lang.endswith("light") else "dark"
        ln = lang.split("-")[0]
        if backend.lang != ln or backend.settings.get("theme") != theme:
            backend.setSetting("lang", ln)
            backend.setSetting("theme", theme)
            QTimer.singleShot(600, check)
            return
        if root.property("width") != w or root.property("height") != h or root.property("page") != pg:
            root.setProperty("width", w); root.setProperty("height", h); root.setProperty("page", pg)
            backend.selected = 0
            QTimer.singleShot(700, check)
            return
        from PySide6.QtCore import QObject
        popup = root.findChild(QObject, pop) if pop else None
        if popup is not None and not popup.property("opened"):
            if pop == "pairPop":
                import time as _t
                backend._set_pair("code", expires=_t.time() + 95)
            popup.setProperty("visible", True)
            QTimer.singleShot(600, check)
            return
        checks.pop(0)
        where = f"{lang} {w}×{h} {names[pg]}" + (f" {pop}" if pop else "")
        top = None
        if popup is not None:
            ci = popup.property("contentItem")
            top = ci.parentItem() if ci is not None and ci.parentItem() is not None else ci
        found.extend(_layout_check(root, where, top))
        if w in (1120, 1366):
            root.grabWindow().save(os.path.join(out, f"{lang}-{w}-{names[pg]}{'-' + pop if pop else ''}.png"))
        if popup is not None:
            popup.setProperty("visible", False)
            if pop == "pairPop":
                backend._set_pair("none")
        QTimer.singleShot(200, check)

    _shoot = shoot

    def shoot_then_check():
        if steps:
            return _shoot()
        check()
    shoot = shoot_then_check  # noqa: F811
    QTimer.singleShot(1500, shoot)


def _qml_int(obj, expr, default=0):
    """Enum-Eigenschaft über QML auslesen (PySide kann manche Enums nicht direkt umwandeln)."""
    try:
        from PySide6.QtQml import QQmlEngine, QQmlExpression
        ctx = QQmlEngine.contextForObject(obj)
        if ctx is None:
            return default
        v, err = QQmlExpression(ctx, obj, expr).evaluate()
        return int(v) if v is not None else default
    except Exception:
        return default


def _layout_check(root, where: str, only=None) -> list:
    """Sucht Darstellungsfehler: Texte, die sich überlappen (z. B. Schrift über einer Taste), Texte, die über
    ihren Platz hinausragen, ohne gekürzt zu werden, und Elemente außerhalb des Fensters."""
    from PySide6.QtCore import QRectF
    from PySide6.QtQuick import QQuickItem
    texts, out = [], []
    W, H = root.width(), root.height()

    def walk(it, anc, clip, scroll_x=False):
        if not it.isVisible() or it.opacity() < 0.05:
            return
        if (it.property("contentWidth") or 0) > it.width() + 2 and it.metaObject().className().startswith("QQuickFlickable"):
            scroll_x = True
        cls = it.metaObject().className()
        r = it.mapRectToScene(QRectF(0, 0, it.width(), it.height()))
        if it.clip():
            clip = clip.intersected(r)
        if cls.startswith("QQuickText") and not cls.startswith("QQuickTextInput") and not cls.startswith("QQuickTextEdit"):
            t = (it.property("text") or "").strip()
            if t and it.width() > 1 and it.height() > 1:
                cr = it.property("contentWidth") or 0
                elide = bool(it.property("truncated"))
                wrap = (it.property("lineCount") or 1) > 1
                if not elide and not wrap and cr > it.width() + 2:
                    out.append(f"{where}: Text ragt über seinen Platz: „{t[:40]}“ ({cr:.0f} > {it.width():.0f} px)")
                if elide and not in_list(it):
                    out.append(f"{where}: Text gekürzt („…“): „{t[:40]}“")
                # tatsächlich bemalte Fläche (nicht die ganze Breite eines linksbündigen Felds)
                cw = min(cr, it.width()) if cr else it.width()
                al = _qml_int(it, "effectiveHorizontalAlignment", 1)
                lp = float(it.property("leftPadding") or 0)
                rp = float(it.property("rightPadding") or 0)
                x0 = r.x() + (it.width() - rp - cw if al == 2 else (it.width() - cw) / 2 if al == 4 else lp)
                full = QRectF(x0, r.y(), cw, min(r.height(), (it.property("contentHeight") or r.height())))
                par = it.parentItem()
                if par is not None and par.width() > 0:
                    pr = par.mapRectToScene(QRectF(0, 0, par.width(), par.height()))
                    if full.left() < pr.left() - 3 or full.right() > pr.right() + 3:
                        out.append(f"{where}: Text ragt seitlich aus seinem Feld: „{t[:40]}“")
                vis = full.intersected(clip)
                if full.width() > 4 and vis.height() > 1 and vis.width() < full.width() - 1 and not scroll_x:
                    out.append(f"{where}: Text seitlich abgeschnitten: „{t[:40]}“")
                tr = vis
                if tr.width() > 1 and tr.height() > 1:
                    texts.append((tr, t, anc))
        if cls.startswith("QQuickTextField") or cls.endswith("Button") or "Button" in cls:
            if r.width() > 4 and r.height() > 4:
                vis = r.intersected(clip)
                if vis.height() > 1 and vis.width() < r.width() - 1 and not scroll_x:
                    out.append(f"{where}:   ({r.left():.0f}..{r.right():.0f} sichtbar {vis.left():.0f}..{vis.right():.0f})")
                    nm = it.property("text") or it.property("placeholderText") or cls
                    out.append(f"{where}: Bedienelement seitlich abgeschnitten: {str(nm)[:40]}")
        if r.width() > 2 and r.height() > 2 and (r.right() > W + 2 or r.bottom() > H + 2) and cls.startswith("QQuick") \
                and not cls.startswith("QQuickShaderEffect") and "MultiEffect" not in cls \
                and not anc_clipped(it):
            nm = it.property("text") or it.objectName() or cls
            out.append(f"{where}: außerhalb des Fensters: {str(nm)[:40]} ({r.right():.0f}, {r.bottom():.0f})")
        for c in it.childItems():
            walk(c, anc + (id(it),), clip, scroll_x)

    def in_list(it):
        p = it.parentItem()
        while p is not None:
            if p.metaObject().className().startswith(("QQuickListView", "QQuickGridView")):
                return True
            p = p.parentItem()
        return False

    def anc_clipped(it):
        p = it.parentItem()
        while p is not None:
            if p.clip():
                return True
            p = p.parentItem()
        return False
    walk(only if only is not None else (root.contentItem().parentItem() or root.contentItem()), (), QRectF(0, 0, W, H))
    for a in range(len(texts)):
        for b in range(a + 1, len(texts)):
            ra, ta, _ = texts[a]
            rb, tb, _ = texts[b]
            i = ra.intersected(rb)
            if i.width() > 2 and i.height() > 2 and i.width() * i.height() > 0.15 * min(ra.width() * ra.height(), rb.width() * rb.height()):
                out.append(f"{where}: Texte überlappen: „{ta[:30]}“ / „{tb[:30]}“")
    return out


def _selftest_mouse(app, engine, backend, out):
    """Prüfung mit echter 3D-Darstellung: Auto-Anordnen ansehen, ein Teil anklicken und mit der linken
    Maustaste ziehen (von oben und von vorne). Ergebnis als Zeilen „MAUS …“ und Bilder."""
    import numpy as np
    from PySide6.QtCore import QEvent, QMetaObject, QPointF, Qt, QTimer, Q_ARG, Q_RETURN_ARG
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtQuick import QQuickItem
    from kitslice import stl
    os.makedirs(out, exist_ok=True)

    def box(w, d, h, o=(0, 0, 0)):
        v = np.array([[x, y, z] for x in (0, w) for y in (0, d) for z in (0, h)], float) + o
        f = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
             (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
        return v[np.array(f)]
    big = np.concatenate([box(56, 39, 6), box(14, 39, 20.7, (0, 0, 0)), box(56, 8, 14, (0, 31, 0)),
                          box(10, 10, 20.7, (40, 5, 0))])
    small = np.concatenate([box(10, 14.6, 4), box(10, 4, 19), box(10, 4, 19, (0, 10.6, 0))])
    paths = []
    for name, t in (("gross", big), ("klein", small)):
        pth = os.path.join(out, name + ".stl")
        stl.save_binary(t, pth)
        paths.append(pth)
    backend.addUrls([paths[0]] * 6 + [paths[1]] * 8)
    root = engine.rootObjects()[0]
    root.setProperty("width", 1360)
    root.setProperty("height", 860)
    log = []

    def say(t):
        print("MAUS " + t, flush=True)
        log.append(t)

    def vp():
        return root.findChild(QQuickItem, "viewport")

    def shot(name):
        root.grabWindow().save(os.path.join(out, name + ".png"))

    def screen_of(i):
        lo, hi = backend.core.scene.parts[i].bbox()
        c = (np.asarray(lo) + np.asarray(hi)) / 2
        v = vp()
        r = QMetaObject.invokeMethod(v, "screenPoint", Qt.DirectConnection, Q_RETURN_ARG("QVariant"),
                                     Q_ARG("QVariant", float(c[0])), Q_ARG("QVariant", float(c[1])),
                                     Q_ARG("QVariant", float(hi[2])))
        pt = v.mapToScene(QPointF(r.x(), r.y()))
        return pt

    def send(kind, pt, buttons):
        btn = Qt.LeftButton if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) else Qt.NoButton
        ev = QMouseEvent(kind, pt, root.mapToGlobal(pt), btn, buttons, Qt.NoModifier)
        app.sendEvent(root, ev)

    steps = []

    def drag(view):
        def run():
            v = vp()
            if v is None:
                say("FEHLER: 3D-Ansicht nicht gefunden"); return
            v.setProperty("elev", 90 if view == "top" else 4)
            v.setProperty("yaw", 0)
            QTimer.singleShot(700, lambda: do(view))
        return run

    def do(view):
        i = 0
        p = backend.core.scene.parts[i]
        x0, y0, z0 = p.x, p.y, p.z_lift
        pt = screen_of(i)
        say(f"{view}: Teil 0 bei Bildpunkt {pt.x():.0f},{pt.y():.0f}; Position {x0:.1f},{y0:.1f},{z0:.1f}")
        backend.selected = -1
        before = [(q.x, q.y, q.z_lift) for q in backend.core.scene.parts]
        send(QEvent.MouseButtonPress, pt, Qt.LeftButton)
        say(f"{view}: nach Klick ausgewählt = {backend.selected}")
        for k in range(1, 11):
            send(QEvent.MouseMove, QPointF(pt.x() + 6 * k, pt.y() - 3 * k), Qt.LeftButton)
            app.processEvents()
        send(QEvent.MouseButtonRelease, QPointF(pt.x() + 60, pt.y() - 30), Qt.NoButton)
        app.processEvents()
        after = [(q.x, q.y, q.z_lift) for q in backend.core.scene.parts]
        ch = [(n, b, a) for n, (b, a) in enumerate(zip(before, after)) if sum(abs(u - v) for u, v in zip(b, a)) > 1]
        say(f"{view}: verschoben: " + ("; ".join(f"Teil {n} {tuple(round(v, 1) for v in b)} -> {tuple(round(v, 1) for v in a)}" for n, b, a in ch) or "FEHLER nichts"))
        shot("maus-" + view)
        QTimer.singleShot(300, nxt)

    def pack():
        # wie in der App: über die Oberfläche (eigener Thread, Fortschritt, Meldung)
        backend.message.connect(lambda m, k: say(f"Meldung ({k}): {m}"))
        backend.autoPack({"gap": 1, "wall": 2, "rotate": True, "onlySelected": False, "time": 8, "quality": 0.5})

        def wait():
            if backend.property("packState") == "running":
                QTimer.singleShot(300, wait)
                return
            say(f"Bauhöhe nach Anordnen: {max(p.bbox()[1][2] for p in backend.core.scene.parts):.1f} mm, "
                f"Probleme: {backend.core.problems()[:3]}")
            v = vp()
            if v:
                v.setProperty("elev", 4); v.setProperty("yaw", 0)
            QTimer.singleShot(1500, lambda: (shot("anordnen-vorne"), QTimer.singleShot(200, nxt)))
        QTimer.singleShot(500, wait)

    def iso():
        v = vp()
        if v:
            v.setProperty("elev", 26); v.setProperty("yaw", -32)
        QTimer.singleShot(1200, lambda: (shot("anordnen-3d"), QTimer.singleShot(200, nxt)))

    def ring(axis_k, deg):
        """Drehring ziehen: Teil 0 auswählen, Ring der Achse greifen und entlang des Kreises um deg ziehen."""
        import math

        def run():
            v = vp()
            if v is None:
                say("FEHLER: 3D-Ansicht nicht gefunden"); return
            v.setProperty("elev", 26); v.setProperty("yaw", -32)
            backend.selectPart(0, "set")
            QTimer.singleShot(800, go)

        def go():
            v = vp()
            p = backend.core.scene.parts[0]
            before = (p.rot_x, p.rot_y, p.rot_z)
            c = v.property("ringC"); r = float(v.property("ringR"))
            u = [(0, 1, 0), (0, 0, 1), (1, 0, 0)][axis_k]; w = [(0, 0, 1), (1, 0, 0), (0, 1, 0)][axis_k]

            def at(t):
                t = math.radians(t)
                q = [c.x(), c.y(), c.z()]
                q = [q[j] + r * (math.cos(t) * u[j] + math.sin(t) * w[j]) for j in range(3)]
                sp = QMetaObject.invokeMethod(v, "screenPoint", Qt.DirectConnection, Q_RETURN_ARG("QVariant"),
                                              Q_ARG("QVariant", q[0]), Q_ARG("QVariant", q[1]), Q_ARG("QVariant", q[2]))
                return v.mapToScene(QPointF(sp.x(), sp.y()))
            start = 300 if axis_k == 2 else 45            # Stelle des Rings, die man von schräg vorne gut greift
            send(QEvent.MouseMove, at(start), Qt.NoButton); app.processEvents()
            say(f"Ring {'xyz'[axis_k]}: Maus darüber -> hervorgehoben = {v.property('hoverAxis')}")
            send(QEvent.MouseButtonPress, at(start), Qt.LeftButton); app.processEvents()
            for k in range(1, 13):
                send(QEvent.MouseMove, at(start + deg * k / 12), Qt.LeftButton); app.processEvents()
            say(f"Ring {'xyz'[axis_k]}: Winkel beim Ziehen {v.property('rotDeg'):.1f}°")
            shot(f"maus-ring-{'xyz'[axis_k]}")
            send(QEvent.MouseButtonRelease, at(start + deg), Qt.NoButton); app.processEvents()
            after = (p.rot_x, p.rot_y, p.rot_z)
            say(f"Ring {'xyz'[axis_k]}: Lage {before} -> {after}" + ("" if after != before else " FEHLER nicht gedreht"))
            QTimer.singleShot(400, nxt)
        return run

    steps += [pack, iso, drag("top"), drag("front"), ring(2, 40), ring(0, 30)]

    def nxt():
        if not steps:
            with open(os.path.join(out, "maus.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(log))
            app.exit(0)
            return
        steps.pop(0)()
    QTimer.singleShot(2500, nxt)


def _selftest_slice() -> int:
    """Für die Prüfung beim Bauen: Slicen auf mehreren Kernen in der gebauten App."""
    import numpy as np
    from kitslice import profiles as PR
    from kitslice.slicer import SliceSettings, slice_mesh
    v = np.array([[x, y, z] for x in (-20, 20) for y in (-20, 20) for z in (0, 30)], float)
    f = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
         (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
    tris = v[np.array(f)]
    s = SliceSettings.from_profile(PR.validate(PR.get("pa12")))
    from kitslice import slicer
    layers = slicer.slice_mesh(tris, s, parallel=2)
    ok = len(layers) == 300 and all(L is not None and len(L.hatches) for L in layers)
    print("Selbsttest Slicen auf mehreren Kernen:", "ok" if ok else "FEHLER")
    return 0 if ok else 1


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
