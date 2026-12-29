#!/usr/bin/env python3
"""Local model router for OpenCode on the RTX 4090 audit machine.

Listens on 127.0.0.1:18095 (OpenAI-compatible /v1) and forwards each request
to the right local backend. When the requested model differs from the running
backend, it calls choose-model.bat <option> to stop the old server and start
the matching one, then streams the response back.

Only Python stdlib is used. Configured OpenCode modelIDs map one-to-one to a
profile below; the backend receives the real model id/alias it expects.
"""
from __future__ import annotations

import http.client
import json
import logging
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_log  # noqa: E402
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH = LOG_DIR / "local-model-router.log"
BAT = ROOT / "choose-model.bat"
PERF_SCRIPT = ROOT / "scripts" / "perf_logger.py"
HOST = "127.0.0.1"
PORT = 18095


def ensure_perf_logger() -> None:
    if not PERF_SCRIPT.exists():
        return
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    if not pyw.exists():
        pyw = exe
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen(
            [str(pyw), str(PERF_SCRIPT)],
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
    except Exception as exc:
        log.error("could not start perf logger: %s", exc)

logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("local-model-router")

# OpenCode modelID -> switch profile (choose-model.bat option), backend port,
# and the model value the backend expects.
PROFILES = {
    "qwen4-swift-iq3s-262k": {"option": 1, "port": 18099, "model": "qwen4-35b-a3b-ukisai-gsq-rco-iq3_s"},
    "qwen4-swift-iq3s-524k": {"option": 2, "port": 18099, "model": "qwen4-35b-a3b-ukisai-gsq-rco-iq3_s"},
    "qwen4-35b-a3b-ud-iq4_xs": {"option": 3, "port": 18099, "model": "qwen4-35b-a3b-ud-iq4_xs"},
    "qwen4-35b-a3b-gsq-rco-q4_k_s": {"option": 4, "port": 18099, "model": "qwen4-35b-a3b-gsq-rco-q4_k_s"},
    "qwen4-35b-a3b-ud-q4_k_xl": {"option": 5, "port": 18099, "model": "qwen4-35b-a3b-ud-q4_k_xl"},
    "qwen4-fast-64k": {"option": 21, "port": 18099, "model": "qwen4-35b-a3b-ud-iq4_xs"},
    "qwen4-fast-128k": {"option": 22, "port": 18099, "model": "qwen4-35b-a3b-ud-iq4_xs"},
    "qwen4-basalt-coding": {"option": 6, "port": 18098, "model": "Qwen4-35B-A3B", "match_any": True},
    "qwen4-basalt-fast": {"option": 6, "port": 18098, "model": "Qwen4-35B-A3B", "match_any": True},
    "muse-q4kxl-32k": {"option": 8, "port": 18097, "model": "muse-glimmer-1.5-30b-ud-q4_k_xl"},
    "muse-q4kxl-262k": {"option": 10, "port": 18097, "model": "muse-glimmer-1.5-30b-ud-q4_k_xl"},
    "muse-q5kxl-32k": {"option": 9, "port": 18097, "model": "muse-glimmer-1.5-30b-ud-q5_k_xl"},
    "muse-q5kxl-131k": {"option": 11, "port": 18097, "model": "muse-glimmer-1.5-30b-ud-q5_k_xl"},
    "muse-strata-q4kxl-262k": {"option": 24, "port": 18097, "model": "glimmer-ud-q4_k_xl"},
    "muse-strata-q4kxl-vision-262k": {"option": 25, "port": 18097, "model": "glimmer-ud-q4_k_xl"},
    "muse-strata-q4kxl-64k": {"option": 26, "port": 18097, "model": "glimmer-ud-q4_k_xl"},
    "muse-strata-gsq-iq3s-262k": {"option": 27, "port": 18097, "model": "glimmer-gsq-rco-iq3_s"},
    "nemochonk-compact-128k": {"option": 13, "port": 18096, "model": "nemochonk-compact"},
    "nemochonk-compact-256k": {"option": 14, "port": 18096, "model": "nemochonk-compact"},
    "nemochonk-compact-256k-mtp": {"option": 15, "port": 18096, "model": "nemochonk-compact"},
    "nemochonk-gsq-rco-iq3s-256k": {"option": 23, "port": 18096, "model": "nemochonk-gsq-rco-iq3_s"},
    "nemochonk-nano-95b-a7b-ud-q8_k_xl": {"option": 16, "port": 18096, "model": "nemochonk-nano-95b-a7b-ud-q8_k_xl"},
    "loyal-6gb": {"option": 17, "port": 18096, "model": "loyal-6gb"},
}

LOCK = threading.Lock()
STATE = {"profile": None, "port": None}


def backend_models(port: int) -> list[str]:
    conn = None
    try:
        conn = http.client.HTTPConnection(HOST, port, timeout=3)
        conn.request("GET", "/v1/models", headers={"Authorization": "Bearer local"})
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status != 200:
            return []
        data = json.loads(raw.decode("utf-8", "replace"))
        return [str(m.get("id", "")) for m in data.get("data", []) if isinstance(m, dict)]
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def backend_ok(profile_key: str) -> bool:
    prof = PROFILES[profile_key]
    ids = backend_models(int(prof["port"]))
    if not ids:
        return False
    if prof.get("match_any"):
        return True
    return prof["model"] in ids


def active_profile_matches(profile_key: str) -> bool:
    prof = PROFILES[profile_key]
    if switch_log.active_option() != int(prof["option"]):
        return False
    return backend_ok(profile_key)


def switch_backend(profile_key: str) -> bool:
    prof = PROFILES[profile_key]
    option = int(prof["option"])
    log.info("switching to %s (choose-model.bat %s)", profile_key, option)
    sw = switch_log.begin("router", option, profile=profile_key)
    cmd = [str(BAT), str(option)]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    switch_log_file = LOG_DIR / "local-model-switch.log"
    child_env = os.environ.copy()
    child_env["LOCAL_MODEL_SWITCH_SOURCE"] = "router"
    child_env["LOCAL_MODEL_SWITCH_LOCKED"] = "1"
    try:
        with open(switch_log_file, "ab") as sf:
            res = subprocess.run(
                ["cmd.exe", "/d", "/c"] + cmd,
                cwd=str(ROOT),
                stdin=subprocess.DEVNULL,
                stdout=sf,
                stderr=subprocess.STDOUT,
                env=child_env,
                timeout=420,
                creationflags=creationflags,
            )
        try:
            lines = switch_log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            for line in lines[-12:]:
                if line.strip():
                    log.info("choose-model: %s", line.strip()[:400])
        except Exception:
            pass
    except Exception as exc:
        log.error("switch command failed for %s: %s", profile_key, exc)
        switch_log.end("router", option, exit_code=1, note="subprocess error")
        return False
    if res.returncode != 0:
        log.error("choose-model.bat %s exited %s", option, res.returncode)
        switch_log.end("router", option, exit_code=res.returncode, note="choose-model nonzero")
        return False
    for _ in range(30):
        if backend_ok(profile_key):
            log.info("backend ready for %s on port %s", profile_key, prof["port"])
            switch_log.end("router", option, exit_code=0)
            return True
        time.sleep(1)
    log.error("backend %s did not report the expected model on port %s", profile_key, prof["port"])
    switch_log.end("router", option, exit_code=1, note="backend not ready")
    return False


def ensure_backend(profile_key: str) -> bool:
    prof = PROFILES[profile_key]
    if STATE.get("profile") == profile_key and backend_ok(profile_key):
        return True
    if active_profile_matches(profile_key):
        STATE.update(profile=profile_key, port=int(prof["port"]))
        return True
    with LOCK:
        if STATE.get("profile") == profile_key and backend_ok(profile_key):
            return True
        if active_profile_matches(profile_key):
            STATE.update(profile=profile_key, port=int(prof["port"]))
            return True
        if not switch_log.acquire_switch_lock(timeout=600.0):
            log.error("timed out waiting for switch lock before %s", profile_key)
            return False
        try:
            # Another bat/router switch may have finished while we waited.
            if active_profile_matches(profile_key):
                STATE.update(profile=profile_key, port=int(prof["port"]))
                return True
            if switch_backend(profile_key):
                STATE.update(profile=profile_key, port=int(prof["port"]))
                return True
            STATE.update(profile=None, port=None)
            return False
        finally:
            switch_log.release_switch_lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        msg = fmt % args
        if "GET /health" in msg or "GET /v1/health" in msg:
            return
        log.info("http %s", msg)

    def _send_json(self, status: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
            self.wfile.flush()
        except Exception:
            pass
        self.close_connection = True

    def _relay(self, resp: http.client.HTTPResponse) -> None:
        self.send_response_only(resp.status, resp.reason)
        upstream_cl = resp.getheader("Content-Length")
        for key, value in resp.getheaders():
            kl = key.lower()
            if kl in ("transfer-encoding", "content-length", "connection", "keep-alive",
                      "proxy-authenticate", "proxy-authorization", "te", "trailer", "upgrade"):
                continue
            self.send_header(key, value)
        if upstream_cl is not None:
            self.send_header("Content-Length", upstream_cl)
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        else:
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            reader = getattr(resp, "read1", resp.read)
            while True:
                try:
                    chunk = reader(8192)
                except Exception:
                    break
                if not chunk:
                    break
                self.wfile.write(("%X\r\n" % len(chunk)).encode("ascii") + chunk + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        self.close_connection = True

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/health", "/v1/health"):
            active = STATE.get("profile")
            healthy = bool(active and backend_ok(active))
            self._send_json(200, {"status": "ok", "router": "local-model-router", "port": PORT,
                                  "active": active if healthy else None,
                                  "last_profile": active,
                                  "backend": "running" if healthy else "stopped",
                                  "backend_port": STATE.get("port") if healthy else None})
            return
        if path in ("/v1/models", "/models"):
            data = [{"id": key, "object": "model", "created": 0, "owned_by": "local-router"}
                    for key in PROFILES]
            self._send_json(200, {"object": "list", "data": data})
            return
        active = STATE.get("profile")
        if active and backend_ok(active):
            prof = PROFILES[active]
            conn = None
            try:
                conn = http.client.HTTPConnection(HOST, int(prof["port"]), timeout=300)
                headers = {k: v for k, v in self.headers.items()
                           if k.lower() not in ("host", "connection", "accept-encoding")}
                headers["Host"] = f"{HOST}:{prof['port']}"
                headers["Accept-Encoding"] = "identity"
                headers["Connection"] = "close"
                conn.request("GET", self.path, headers=headers)
                self._relay(conn.getresponse())
            except Exception as exc:
                log.error("GET proxy failed: %s", exc)
                self._send_json(502, {"error": {"message": f"proxy error: {exc}", "type": "proxy_error"}})
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
            return
        self._send_json(404, {"error": {"message": "no active local model; POST a chat completion with a known model first", "type": "not_found"}})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": {"message": "request body is not valid JSON", "type": "invalid_request_error"}})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": {"message": "request body must be a JSON object", "type": "invalid_request_error"}})
            return
        requested = payload.get("model")
        if not isinstance(requested, str) or requested not in PROFILES:
            self._send_json(400, {"error": {"message": f"unknown model '{requested}' for local-model-router; known: {sorted(PROFILES)}",
                                            "type": "invalid_request_error"}})
            return
        prof = PROFILES[requested]
        if not ensure_backend(requested):
            self._send_json(503, {"error": {"message": f"failed to start local backend for '{requested}' (see logs/local-model-router.log)",
                                            "type": "backend_error"}})
            return
        payload["model"] = prof["model"]
        out = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = {}
        for key, value in self.headers.items():
            kl = key.lower()
            if kl in ("host", "content-length", "transfer-encoding", "connection", "accept-encoding"):
                continue
            headers[key] = value
        headers["Content-Type"] = "application/json"
        headers["Content-Length"] = str(len(out))
        headers["Host"] = f"{HOST}:{prof['port']}"
        headers["Accept-Encoding"] = "identity"
        headers["Connection"] = "close"
        conn = None
        try:
            conn = http.client.HTTPConnection(HOST, int(prof["port"]), timeout=1800)
            conn.request("POST", self.path, body=out, headers=headers)
            self._relay(conn.getresponse())
        except Exception as exc:
            log.error("POST proxy failed for %s: %s", requested, exc)
            self._send_json(502, {"error": {"message": f"proxy error: {exc}", "type": "proxy_error"}})
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    if not BAT.exists():
        log.error("missing choose-model.bat at %s", BAT)
        return 2
    try:
        httpd = Server((HOST, PORT), Handler)
    except OSError as exc:
        log.error("cannot listen on %s:%s: %s", HOST, PORT, exc)
        return 1
    log.info("local model router listening on http://%s:%s/v1", HOST, PORT)
    switch_log.ensure_log()
    ensure_perf_logger()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
