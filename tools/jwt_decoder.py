# -*- coding: utf-8 -*-
"""
JWT Decoder — разбор JSON Web Token: header, payload, сроки жизни.
Подпись НЕ проверяется (это декодер, не валидатор).
Веб-интерфейс: http://localhost:5058
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import argparse
import base64
import ctypes
import json
import os
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = 5058
PORT = int(os.environ.get("EMBED_PORT", str(DEFAULT_PORT)))
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def b64url_decode(part):
    pad = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad)


def human_delta(seconds):
    seconds = int(seconds)
    sign = "" if seconds >= 0 else "-"
    seconds = abs(seconds)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, sec = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days} дн.")
    if hours:
        parts.append(f"{hours} ч.")
    if minutes and not days:
        parts.append(f"{minutes} мин.")
    if not parts:
        parts.append(f"{sec} сек.")
    return sign + " ".join(parts)


def ts_info(value):
    """Числовое поле времени JWT -> человекочитаемое описание."""
    try:
        ts = float(value)
    except (TypeError, ValueError):
        return None
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return {"utc": dt.strftime("%Y-%m-%d %H:%M:%S") + " UTC",
            "local": dt.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
            "ago": human_delta(time.time() - ts)}


def decode_jwt(token):
    token = token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    parts = token.split(".")
    if len(parts) != 3:
        return None, "JWT состоит из трёх частей через точку: header.payload.signature"
    try:
        header = json.loads(b64url_decode(parts[0]).decode("utf-8"))
    except Exception:
        return None, "Не удалось декодировать header — это не base64url/JSON"
    try:
        payload_raw = b64url_decode(parts[1])
        payload = json.loads(payload_raw.decode("utf-8"))
    except Exception:
        return None, "Не удалось декодировать payload — это не base64url/JSON"

    times = {}
    for key in ("iat", "exp", "nbf"):
        if key in payload:
            info = ts_info(payload[key])
            if info:
                times[key] = info
    exp = payload.get("exp")
    status = None
    if isinstance(exp, (int, float)):
        left = exp - time.time()
        status = {"expired": left < 0, "left": human_delta(left)}
    return {
        "header": header,
        "payload": payload,
        "header_pretty": json.dumps(header, ensure_ascii=False, indent=2),
        "payload_pretty": json.dumps(payload, ensure_ascii=False, indent=2),
        "times": times,
        "status": status,
        "sig_len": len(parts[2]),
    }, None


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>JWT Decoder</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { background:#0d1117; color:#e6edf3; padding:24px; }
  .card { max-width:900px; margin:0 auto 16px; background:#161b22; border:1px solid #30363d; border-radius:12px; padding:20px 22px; }
  h1 { font-size:19px; color:#79c0ff; margin-bottom:4px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:14px; }
  textarea { width:100%; min-height:90px; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; padding:10px 12px; font-size:12.5px; font-family:Consolas,monospace; outline:none; resize:vertical; word-break:break-all; }
  textarea:focus { border-color:#388bfd; }
  table { width:100%; border-collapse:collapse; margin-top:12px; font-size:13.5px; }
  th,td { text-align:left; padding:7px 10px; border-bottom:1px solid #21262d; }
  th { color:#8b949e; font-weight:600; font-size:12px; }
  .err { color:#f85149; font-size:13px; margin-top:10px; }
  .warn { background:rgba(210,153,34,.12); border:1px solid #9e6a03; color:#d29922; border-radius:8px; padding:9px 12px; font-size:13px; margin-top:12px; }
  .ok { background:rgba(63,185,80,.12); border:1px solid #238636; color:#3fb950; border-radius:8px; padding:9px 12px; font-size:13px; margin-top:12px; }
  .badbox { background:rgba(248,81,73,.12); border:1px solid #da3633; color:#f85149; border-radius:8px; padding:9px 12px; font-size:13px; margin-top:12px; }
  pre { background:#0d1117; border:1px solid #30363d; border-radius:8px; padding:12px; font-size:12.5px; overflow:auto; max-height:340px; margin-top:10px; }
  .cols { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  @media (max-width:800px){ .cols { grid-template-columns:1fr; } }
  .cols h2 { font-size:14px; color:#8b949e; margin-bottom:2px; }
  .pill { display:inline-block; background:#21262d; border:1px solid #30363d; border-radius:12px; padding:2px 10px; font-size:12px; margin:2px 4px 2px 0; }
</style></head><body>

<div class="card">
  <h1>JWT Decoder</h1>
  <div class="sub">Вставьте токен — разбор мгновенный, локально, без отправки куда-либо.</div>
  <textarea id="jwt" placeholder="eyJhbGciOiJIUzI1NiIs..." oninput="decode()"></textarea>
  <div class="err" id="err"></div>
  <div id="status"></div>
  <div id="times"></div>
  <div class="cols">
    <div><h2>Header</h2><pre id="header"></pre></div>
    <div><h2>Payload</h2><pre id="payload"></pre></div>
  </div>
  <div class="warn">⚠ Подпись НЕ проверяется — декодер показывает содержимое, но не подтверждает подлинность токена.</div>
</div>

<script>
setInterval(()=>fetch('/api/heartbeat'), 3000);
let timer = null;
function decode(){
  clearTimeout(timer);
  timer = setTimeout(doDecode, 200);
}
async function doDecode(){
  const v = document.getElementById('jwt').value.trim();
  document.getElementById('err').textContent = '';
  document.getElementById('status').innerHTML = '';
  document.getElementById('times').innerHTML = '';
  document.getElementById('header').textContent = '';
  document.getElementById('payload').textContent = '';
  if(!v) return;
  const r = await (await fetch('/api/decode', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({token: v})})).json();
  if(r.error){ document.getElementById('err').textContent = r.error; return; }
  document.getElementById('header').textContent = r.header_pretty;
  document.getElementById('payload').textContent = r.payload_pretty;
  if(r.status){
    document.getElementById('status').innerHTML = r.status.expired
      ? `<div class="badbox">✖ Токен ИСТЁК ${r.status.left} назад</div>`
      : `<div class="ok">✔ Токен действует ещё ${r.status.left}</div>`;
  } else {
    document.getElementById('status').innerHTML =
      '<div class="warn">Поле exp отсутствует — срок жизни не ограничен</div>';
  }
  if(Object.keys(r.times).length){
    const names = {iat:'Выдан (iat)', exp:'Истекает (exp)', nbf:'Не раньше (nbf)'};
    let rows = '';
    for(const k of ['iat','exp','nbf']){
      if(!r.times[k]) continue;
      const t = r.times[k];
      rows += `<tr><td>${names[k]}</td><td>${t.local}</td><td>${t.utc}</td><td>${t.ago}</td></tr>`;
    }
    document.getElementById('times').innerHTML =
      '<table><tr><th>Поле</th><th>Локально</th><th>UTC</th><th>Относительно сейчас</th></tr>' + rows + '</table>';
  }
}
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global last_heartbeat
        last_heartbeat = time.time()
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._send(200, HTML, "text/html")
        elif path == "/api/heartbeat":
            self._json({"ok": True})
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        global last_heartbeat
        last_heartbeat = time.time()
        if self.path.split("?", 1)[0] == "/api/decode":
            req = self._read_json()
            data, err = decode_jwt(str(req.get("token", "")))
            self._json({"error": err} if err else data)
        else:
            self._send(404, "not found", "text/plain")

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 5_000_000:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _json(self, payload):
        self._send(200, json.dumps(payload, ensure_ascii=False), "application/json")

    def _send(self, status, body, content_type):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def log_message(self, fmt, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description="JWT Decoder — разбор JSON Web Token")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    port = args.port

    hide_console()
    if not os.environ.get("EMBEDDED") and not args.no_browser:
        threading.Timer(0.4, webbrowser.open, args=(f"http://localhost:{port}",)).start()

    def watchdog():
        while True:
            time.sleep(3)
            if time.time() - last_heartbeat > HEARTBEAT_TIMEOUT_SEC:
                os._exit(0)

    threading.Thread(target=watchdog, daemon=True).start()
    print(f"JWT Decoder — http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
