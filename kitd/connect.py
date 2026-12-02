"""Prusa Connect (Local): der Kit meldet sich beim Connect-Server an wie ein Prusa-Drucker.

Protokoll wie die Buddy-Firmware (prusa3d/prusa-connect, docs: prusa-xbuddy-websocket-protocol.md):
POST /p/register → Code, warten bis jemand den Drucker in Connect hinzufügt (GET /p/register → Token),
dann WebSocket /p/ws mit Unterprotokoll „prusa-connect“: der Kit schickt Telemetrie und Ereignisse,
Connect schickt Befehle („J“ + 8 Hex-Ziffern + JSON).

Einrichtung wie bei einem Prusa-Drucker: prusa_printer_settings.ini ([service::connect] hostname, port,
tls, custom_cert) und bei eigenem Zertifikat connect.der (DER, die Root-CA des Servers). Beide liegen
in STATE_DIR/connect. Die Verbindung geht nur vom Kit nach außen; der Kit öffnet dafür keinen Port.

Bewusst nur Beobachten und Stoppen: Starten aus der Ferne würde Laser und Heizung ohne Aufsicht
einschalten. Dateien aus Connect nimmt der Kit deshalb nicht an.
"""
from __future__ import annotations

import base64
import configparser
import hashlib
import http.client
import json
import os
import secrets
import socket
import ssl
import struct
import threading
import time
import zlib

MODEL = "SintratecKit"            # Kopfzeile User-Agent-Printer: so nennt Connect das Gerät
PRINTER_TYPE = "0.1.0"            # kein Prusa-Typcode – Connect führt den Kit dann mit seinem Grundumfang
INI = "prusa_printer_settings.ini"
DER = "connect.der"
GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC11B65"

# Kit-Zustand → Connect-Zustand (IDLE, BUSY, PRINTING, PAUSED, FINISHED, STOPPED, READY, ERROR, ATTENTION)
STATES = {1: "IDLE", 2: "ERROR", 3: "BUSY", 4: "BUSY", 5: "BUSY", 6: "PRINTING", 7: "PRINTING",
          8: "PRINTING", 9: "FINISHED", 10: "ATTENTION", 11: "IDLE", 200: "ATTENTION"}


class ConfigError(ValueError):
    pass


def parse_settings(ini_text: str) -> dict:
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read_string(ini_text)
    except configparser.Error as e:
        raise ConfigError(f"Die Datei {INI} ist nicht lesbar: {e}") from e
    if not cp.has_section("service::connect") or not cp.get("service::connect", "hostname", fallback="").strip():
        raise ConfigError(f"In {INI} fehlt [service::connect] mit hostname")
    sec = cp["service::connect"]
    tls = sec.get("tls", "1").strip() not in ("0", "false", "no")
    try:
        port = int(sec.get("port", "443" if tls else "80"))
    except ValueError as e:
        raise ConfigError("port in der ini ist keine Zahl") from e
    return {"host": sec["hostname"].strip(), "port": port, "tls": tls,
            "custom_cert": sec.get("custom_cert", "0").strip() in ("1", "true", "yes"),
            "token": sec.get("token", "").strip()}


def check_der(der: bytes) -> None:
    try:
        ssl.create_default_context().load_verify_locations(cadata=der)
    except (ssl.SSLError, ValueError) as e:
        raise ConfigError(f"{DER} ist kein Zertifikat im DER-Format") from e


class Connect(threading.Thread):
    def __init__(self, worker, state_dir: str, serial: str, firmware: str):
        super().__init__(daemon=True, name="prusa-connect")
        self.worker = worker
        self.dir = os.path.join(state_dir, "connect")
        self.serial = serial
        self.firmware = firmware
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.status = {"state": "off"}
        self.sock = None

    # -- Einstellungen --------------------------------------------------------
    def _path(self, name):
        return os.path.join(self.dir, name)

    def install(self, ini_text: str, der: bytes | None) -> dict:
        """Neue Einstellungen übernehmen (vom USB-Stick oder vom PC). Ein neuer Server heißt neu anmelden."""
        cfg = parse_settings(ini_text)
        if cfg["custom_cert"]:
            if not der:
                raise ConfigError(f"custom_cert = 1, aber {DER} fehlt")
            check_der(der)
        os.makedirs(self.dir, exist_ok=True)
        with self.lock:
            self._write(INI, ini_text.encode())
            if der:
                self._write(DER, der)
            elif os.path.exists(self._path(DER)):
                os.remove(self._path(DER))
            st = self._state()
            st.pop("token", None)
            st.pop("code", None)
            self._save_state(st)
        self.restart()
        return {"host": cfg["host"], "port": cfg["port"], "tls": cfg["tls"]}

    def remove(self):
        with self.lock:
            for n in (INI, DER, "state.json"):
                if os.path.exists(self._path(n)):
                    os.remove(self._path(n))
        self.restart()

    def forget_token(self):
        with self.lock:
            st = self._state()
            st.pop("token", None)
            st.pop("code", None)
            self._save_state(st)
        self.restart()

    def restart(self):
        s = self.sock
        if s:
            try:
                s.close()
            except OSError:
                pass
        self.wake.set()

    def _write(self, name, data: bytes):
        tmp = self._path(name) + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self._path(name))

    def _state(self) -> dict:
        try:
            with open(self._path("state.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_state(self, st: dict):
        os.makedirs(self.dir, exist_ok=True)
        self._write("state.json", json.dumps(st).encode())

    def _settings(self):
        try:
            with open(self._path(INI), encoding="utf-8", errors="replace") as f:
                cfg = parse_settings(f.read())
        except OSError:
            return None
        ctx = None
        if cfg["tls"]:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.check_hostname = True
            if cfg["custom_cert"]:
                with open(self._path(DER), "rb") as f:
                    ctx.load_verify_locations(cadata=f.read())
            else:
                ctx.load_default_certs()
        cfg["ctx"] = ctx
        return cfg

    def _set(self, **kw):
        with self.lock:
            self.status = {**kw, "since": int(time.time())} if kw.get("state") != self.status.get("state") \
                else {**self.status, **kw}

    def info(self) -> dict:
        with self.lock:
            out = dict(self.status)
        try:
            with open(self._path(INI), encoding="utf-8", errors="replace") as f:
                cfg = parse_settings(f.read())
            out.update(configured=True, server=f"{cfg['host']}:{cfg['port']}", tls=cfg["tls"],
                       custom_cert=cfg["custom_cert"])
        except (OSError, ConfigError):
            out["configured"] = False
        return out

    # -- Ablauf ---------------------------------------------------------------
    def run(self):
        while True:
            self.wake.clear()
            try:
                cfg = self._settings()
            except (OSError, ConfigError, ssl.SSLError) as e:
                self._set(state="error", error=str(e))
                self.wake.wait(30)
                continue
            if not cfg:
                self._set(state="off")
                self.wake.wait(30)
                continue
            try:
                token = self._register(cfg)
                if token:
                    self._session(cfg, token)
            except ssl.SSLCertVerificationError as e:
                self._set(state="error", error=f"Zertifikat des Servers nicht vertrauenswürdig: {e.verify_message}")
            except (OSError, ssl.SSLError, http.client.HTTPException, ConnectionError, ValueError) as e:
                self._set(state="error", error=f"{type(e).__name__}: {e}")
            self.wake.wait(10)

    def _http(self, cfg, method, path, body=None, headers=None):
        conn = (http.client.HTTPSConnection(cfg["host"], cfg["port"], timeout=10, context=cfg["ctx"]) if cfg["tls"]
                else http.client.HTTPConnection(cfg["host"], cfg["port"], timeout=10))
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            r.read()
            return r.status, r
        finally:
            conn.close()

    def _ids(self) -> dict:
        with self.lock:
            st = self._state()
            if "fingerprint" not in st:
                st["fingerprint"] = secrets.token_hex(25)       # 50 Zeichen wie die Firmware
                self._save_state(st)
            return st

    def _register(self, cfg):
        """Liefert den Token. Ohne Token: anmelden und warten, bis jemand den Kit in Connect hinzufügt."""
        st = self._ids()
        if cfg["token"] and not st.get("token"):
            st["token"] = cfg["token"]
        if st.get("token"):
            return st["token"]
        code = st.get("code")
        if not code:
            body = json.dumps({"sn": self.serial, "fingerprint": st["fingerprint"],
                               "printer_type": PRINTER_TYPE, "firmware": self.firmware})
            status, r = self._http(cfg, "POST", "/p/register", body, {"Content-Type": "application/json"})
            code = r.getheader("Code")
            if status != 200 or not code:
                raise ConnectionError(f"Anmeldung abgelehnt (HTTP {status})")
            with self.lock:
                st = self._state()
                st["code"] = code
                self._save_state(st)
        self._set(state="code", code=code)
        while not self.wake.is_set():
            status, r = self._http(cfg, "GET", "/p/register", headers={"Code": code})
            if status == 200 and r.getheader("Token"):
                with self.lock:
                    st = self._state()
                    st["token"] = r.getheader("Token")
                    st.pop("code", None)
                    self._save_state(st)
                return st["token"]
            if status == 404:                    # Code verfallen (Server neu gestartet): neu anmelden
                with self.lock:
                    st = self._state()
                    st.pop("code", None)
                    self._save_state(st)
                return None
            self.wake.wait(5)
        return None

    def _session(self, cfg, token):
        st = self._ids()
        ws = WebSocket.open(cfg, "/p/ws", {"Fingerprint": st["fingerprint"], "Token": token,
                                            "User-Agent-Printer": MODEL, "User-Agent-Version": self.firmware})
        if ws.status in (401, 403):
            self.forget_token()                  # in Connect entfernt: neu anmelden
            raise ConnectionError("Connect kennt den Kit nicht mehr – er meldet sich neu an")
        if ws.status != 101:
            raise ConnectionError(f"WebSocket abgelehnt (HTTP {ws.status})")
        self.sock = ws.sock
        self._set(state="connected", error=None, code=None)
        try:
            self._event(ws, "INFO", data=self._info_data(cfg))
            last_tel, last_state, last_rx = 0.0, None, time.time()
            while not self.wake.is_set():
                kit = self.worker.snapshot()
                state = self._state_of(kit)
                busy = state in ("PRINTING", "BUSY")
                now = time.time()
                if state != last_state and last_state is not None:
                    self._event(ws, "STATE_CHANGED", state=state)
                if now - last_tel >= (5 if busy else 15) or (state != last_state and now - last_tel >= 2):
                    ws.send_text(json.dumps(self._telemetry(kit, state)))
                    last_tel = now
                last_state = state
                frame = ws.recv(timeout=1.0)
                if frame is None:
                    if now - last_rx > 70:       # Server pingt alle 54 s; danach ist die Leitung tot
                        raise ConnectionError("Server antwortet nicht mehr")
                    continue
                last_rx = time.time()
                op, data = frame
                if op == 0x8:
                    raise ConnectionError("Server hat die Verbindung geschlossen")
                if op == 0x9:
                    ws.send(0xA, data)
                elif op == 0x1:
                    self._command(ws, data.decode("utf-8", "replace"), kit, cfg)
        finally:
            self.sock = None
            ws.close()

    # -- Inhalt ---------------------------------------------------------------
    def _state_of(self, kit) -> str:
        if not kit.get("connected"):
            return "ERROR"
        return STATES.get(kit.get("state"), "IDLE")

    @staticmethod
    def _job_id(kit):
        job = kit.get("current_job") or {}
        return zlib.crc32(str(job.get("id", "")).encode()) & 0x7FFFFFFF if job.get("id") else None

    def _telemetry(self, kit, state) -> dict:
        printing = kit.get("printing")
        t = {"state": state}
        if kit.get("surface") is not None:
            t["temp_bed"] = round(kit["surface"], 1)
            t["target_bed"] = kit.get("target_surface_print" if printing else "target_surface_warmup") or 0 \
                if kit.get("state") in (4, 5, 6, 7, 8) else 0
        if kit.get("chamber") is not None:
            t["chamber"] = {"temp": round(kit["chamber"], 1),
                            "target_temp": int(kit.get("target_chamber_print" if printing else "target_chamber_warmup") or 0)
                            if kit.get("state") in (4, 5, 6, 7, 8) else 0}
        job = kit.get("current_job") or {}
        if printing and job:
            t["job_id"] = self._job_id(kit)
            pct = kit.get("percent") or 0
            el = kit.get("elapsed_s") or 0
            t["progress"] = int(pct)
            t["time_printing"] = int(el)
            if 0 < pct < 100 and kit.get("state") == 8:
                t["time_remaining"] = int(el * (100 - pct) / pct)
            if kit.get("layer") and job.get("layer_mm"):
                t["axis_z"] = round(kit["layer"] * job["layer_mm"], 2)
        return t

    def _info_data(self, cfg) -> dict:
        st = self._ids()
        return {"sn": self.serial, "fingerprint": st["fingerprint"], "firmware": self.firmware,
                "printer_type": PRINTER_TYPE, "appendix": False, "storages": [],
                "network_info": {"hostname": socket.gethostname()}}

    def _event(self, ws, name, command_id=None, **kw):
        ev = {"event": name, **{k: v for k, v in kw.items() if v is not None}}
        if command_id is not None:
            ev["command_id"] = command_id
        if "state" not in ev:
            ev["state"] = self._state_of(self.worker.snapshot())
        ws.send_text(json.dumps(ev))

    def _command(self, ws, text, kit, cfg):
        if len(text) < 9:
            return
        kind, cid = text[0], text[1:9]
        try:
            cid = int(cid, 16)
        except ValueError:
            return
        if kind in "GF":
            return self._event(ws, "REJECTED", cid, reason="Der Sintratec Kit nimmt keinen G-Code an")
        if kind != "J":
            return                                   # D: Hinweis, T: Dateiblock – nicht für uns
        try:
            cmd = json.loads(text[9:])
            name = cmd["command"]
        except (ValueError, KeyError, TypeError):
            return self._event(ws, "REJECTED", cid, reason="MALFORMED_COMMAND")
        if name == "SEND_INFO":
            return self._event(ws, "INFO", cid, data=self._info_data(cfg))
        if name == "SEND_STATE_INFO":
            return self._event(ws, "STATE_CHANGED", cid)
        if name == "SEND_JOB_INFO":
            job = kit.get("current_job") or {}
            data = {"state": self._state_of(kit), "job_id": self._job_id(kit),
                    "path": "/kit/" + job["name"], "display_name": job["name"]} if job.get("name") else {}
            return self._event(ws, "JOB_INFO", cid, data=data)
        if name == "STOP_PRINT":
            s = kit.get("state")
            if s == 8:
                r = self.worker.submit({"cmd": "stop_sintering"})
            elif s in (6, 7):
                r = self.worker.submit({"cmd": "abort_print"})
            else:
                return self._event(ws, "REJECTED", cid, reason="Der Kit druckt gerade nicht")
            return self._event(ws, "FINISHED" if r.get("ok") else "FAILED", cid, reason=r.get("error"))
        return self._event(ws, "REJECTED", cid, reason="UNSUPPORTED_COMMAND")


class WebSocket:
    """Kleinster RFC-6455-Client: maskierte Rahmen, ein Rahmen pro Nachricht, Ping/Pong."""

    def __init__(self, sock, status, rest=b""):
        self.sock, self.status, self.buf = sock, status, rest

    @classmethod
    def open(cls, cfg, path, headers):
        sock = socket.create_connection((cfg["host"], cfg["port"]), timeout=10)
        if cfg["tls"]:
            sock = cfg["ctx"].wrap_socket(sock, server_hostname=cfg["host"])
        key = base64.b64encode(os.urandom(16)).decode()
        req = [f"GET {path} HTTP/1.1", f"Host: {cfg['host']}:{cfg['port']}", "Upgrade: websocket",
               "Connection: Upgrade", "Sec-WebSocket-Version: 13", f"Sec-WebSocket-Key: {key}",
               "Sec-WebSocket-Protocol: prusa-connect"] + [f"{k}: {v}" for k, v in headers.items()]
        sock.sendall(("\r\n".join(req) + "\r\n\r\n").encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("Server hat die Verbindung beim Aufbau getrennt")
            data += chunk
            if len(data) > 65536:
                raise ConnectionError("Antwort des Servers zu groß")
        head, rest = data.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        status = int(lines[0].split()[1])
        hdr = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
        if status == 101:
            want = base64.b64encode(hashlib.sha1(key.encode() + GUID).digest()).decode()
            if hdr.get("sec-websocket-accept") != want:
                sock.close()
                raise ConnectionError("WebSocket-Antwort des Servers ist ungültig")
        else:
            sock.close()
        return cls(sock, status, rest)

    def send(self, op, payload: bytes):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | op])
        head += bytes([0x80 | n]) if n < 126 else (bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                                  else bytes([0x80 | 127]) + struct.pack(">Q", n))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def send_text(self, text: str):
        self.send(0x1, text.encode())

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("Verbindung getrennt")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self, timeout=1.0):
        """(opcode, Nutzdaten) oder None, wenn in timeout nichts kam. Fortsetzungsrahmen werden zusammengesetzt."""
        if not self.buf:
            self.sock.settimeout(timeout)
            try:
                chunk = self.sock.recv(65536)
            except (socket.timeout, TimeoutError):
                return None
            if not chunk:
                raise ConnectionError("Verbindung getrennt")
            self.buf += chunk
        self.sock.settimeout(30)
        op, parts = None, []
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if n > 8 * 1024 * 1024:
                raise ConnectionError("Rahmen zu groß")
            mask = self._read(4) if b1 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            o = b0 & 0x0F
            if o >= 0x8:                              # Steuerrahmen kommen nie zerteilt
                return o, data
            op = o if o else op
            parts.append(data)
            if b0 & 0x80:
                return op, b"".join(parts)

    def close(self):
        try:
            self.send(0x8, b"")
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
