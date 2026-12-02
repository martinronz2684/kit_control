"""Prusa Connect: Anmeldung, WebSocket, Telemetrie und Befehle gegen einen kleinen Ersatz-Server,
der das xBuddy-Protokoll so spricht wie prusa3d/prusa-connect (docs: prusa-xbuddy-websocket-protocol.md)."""
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kitd import connect  # noqa: E402


class FakeWorker:
    def __init__(self):
        self.st = {"connected": True, "state": 8, "printing": True, "surface": 168.7, "chamber": 141.2,
                   "target_surface_print": 170, "target_chamber_print": 140, "percent": 25, "elapsed_s": 600,
                   "layer": 40, "current_job": {"id": "abc", "name": "Kalibrierteil", "layer_mm": 0.1}}
        self.cmds = []

    def snapshot(self):
        return dict(self.st)

    def submit(self, cmd):
        self.cmds.append(cmd)
        return {"ok": True}


def ws_read(conn):
    b0, b1 = conn.recv(2, socket.MSG_WAITALL)
    n = b1 & 0x7F
    if n == 126:
        n = struct.unpack(">H", conn.recv(2, socket.MSG_WAITALL))[0]
    mask = conn.recv(4, socket.MSG_WAITALL)
    data = conn.recv(n, socket.MSG_WAITALL) if n else b""
    assert b1 & 0x80, "Rahmen vom Drucker müssen maskiert sein"
    return b0 & 0x0F, bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def ws_send(conn, text):
    data = text.encode()
    head = bytes([0x81, len(data)]) if len(data) < 126 else bytes([0x81, 126]) + struct.pack(">H", len(data))
    conn.sendall(head + data)


class FakeServer(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.port = self.srv.getsockname()[1]
        self.polls = 0
        self.registered = None
        self.ws_headers = None
        self.received = []
        self.to_send = []
        self.done = threading.Event()

    def run(self):
        while True:
            conn, _ = self.srv.accept()
            req = b""
            while b"\r\n\r\n" not in req:
                req += conn.recv(4096)
            head, body = req.split(b"\r\n\r\n", 1)
            lines = head.decode().split("\r\n")
            method, path = lines[0].split()[:2]
            hdr = {k.strip(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
            if method == "POST" and path == "/p/register":
                n = int(hdr.get("Content-Length", 0))
                while len(body) < n:
                    body += conn.recv(4096)
                self.registered = json.loads(body)
                conn.sendall(b"HTTP/1.1 200 OK\r\nCode: ABCD-EFGH\r\nContent-Length: 0\r\n\r\n")
            elif method == "GET" and path == "/p/register":
                self.polls += 1
                if self.polls < 2:
                    conn.sendall(b"HTTP/1.1 202 Accepted\r\nContent-Length: 0\r\n\r\n")
                else:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nToken: tok123\r\nContent-Length: 0\r\n\r\n")
            elif path == "/p/ws":
                self.ws_headers = hdr
                acc = base64.b64encode(hashlib.sha1(hdr["Sec-WebSocket-Key"].encode()
                                                    + b"258EAFA5-E914-47DA-95CA-C5AB0DC11B65").digest()).decode()
                conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              f"Sec-WebSocket-Accept: {acc}\r\nSec-WebSocket-Protocol: prusa-connect\r\n\r\n").encode())
                conn.settimeout(10)
                try:
                    while not self.done.is_set():
                        op, data = ws_read(conn)
                        if op == 0x1:
                            msg = json.loads(data)
                            self.received.append(msg)
                            if msg.get("event") == "INFO":
                                for t in self.to_send:
                                    ws_send(conn, t)
                except (OSError, ValueError):
                    pass
                conn.close()
                continue
            conn.close()


class ConnectTest(unittest.TestCase):
    def wait(self, cond, t=12):
        end = time.time() + t
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.05)
        return False

    def test_register_telemetry_and_commands(self):
        srv = FakeServer()
        srv.to_send = ['J0000002A{"command":"SEND_STATE_INFO","kwargs":{}}',
                       'J0000002B{"command":"STOP_PRINT","kwargs":{}}',
                       'J0000002C{"command":"START_PRINT","kwargs":{"path":"/usb/x.gcode"}}',
                       'G0000002DG28']
        srv.start()
        d = tempfile.mkdtemp()
        w = FakeWorker()
        c = connect.Connect(w, d, "KIT-1234", "0.2")
        c.install(f"[service::connect]\nhostname = 127.0.0.1\nport = {srv.port}\ntls = 0\n", None)
        c.start()
        self.assertTrue(self.wait(lambda: c.info().get("state") == "connected"), c.info())
        self.assertEqual(srv.registered["sn"], "KIT-1234")
        self.assertEqual(len(srv.registered["fingerprint"]), 50)
        self.assertEqual(srv.ws_headers["Token"], "tok123")
        self.assertEqual(srv.ws_headers["Sec-WebSocket-Protocol"], "prusa-connect")
        self.assertEqual(srv.ws_headers["User-Agent-Printer"], connect.MODEL)
        by_cmd = lambda i: next((m for m in srv.received if m.get("command_id") == i), None)  # noqa: E731
        self.assertTrue(self.wait(lambda: by_cmd(0x2D) is not None and any("progress" in m for m in srv.received)),
                        srv.received)
        tel = next(m for m in srv.received if "progress" in m)
        self.assertEqual((tel["state"], tel["progress"], tel["temp_bed"], tel["chamber"]["temp"]),
                         ("PRINTING", 25, 168.7, 141.2))
        self.assertEqual(tel["time_remaining"], 1800)
        self.assertAlmostEqual(tel["axis_z"], 4.0)
        self.assertEqual(by_cmd(0x2A)["event"], "STATE_CHANGED")
        self.assertEqual(by_cmd(0x2B)["event"], "FINISHED")
        self.assertEqual(w.cmds, [{"cmd": "stop_sintering"}])     # Stopp = Sintern beenden, nie Starten
        self.assertEqual(by_cmd(0x2C)["event"], "REJECTED")
        self.assertEqual(by_cmd(0x2D)["event"], "REJECTED")
        # Token bleibt gespeichert: kein zweites Anmelden
        self.assertEqual(json.load(open(os.path.join(d, "connect", "state.json")))["token"], "tok123")
        srv.done.set()

    def test_settings_are_checked(self):
        c = connect.Connect(FakeWorker(), tempfile.mkdtemp(), "KIT-1", "0.2")
        with self.assertRaises(connect.ConfigError):
            c.install("[service::connect]\nport = 8443\n", None)          # kein hostname
        with self.assertRaises(connect.ConfigError):
            c.install("[service::connect]\nhostname = 10.0.0.30\ncustom_cert = 1\n", None)   # Zertifikat fehlt
        with self.assertRaises(connect.ConfigError):
            c.install("[service::connect]\nhostname = 10.0.0.30\ncustom_cert = 1\n", b"kein zertifikat")
        cfg = connect.parse_settings("[service::connect]\nhostname = 10.0.0.30\nport = 8443\ntls = 1\ncustom_cert = 1\n")
        self.assertEqual((cfg["host"], cfg["port"], cfg["tls"], cfg["custom_cert"]), ("10.0.0.30", 8443, True, True))


if __name__ == "__main__":
    unittest.main()
