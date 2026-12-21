# -*- coding: utf-8 -*-
"""
Dev Tools — центр разработчика: Regex Tester, HTTP Tester, JSON Toolkit,
Diff Viewer, Hash Tool, DEC↔HEX, Timestamp, JWT Decoder, Color Converter — всё в одном окне.
Веб-интерфейс: http://localhost:5056
Закрыли вкладку — хаб и все утилиты выключаются сами (heartbeat, ~15 сек).
"""
import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 5056
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()

TOOLS = {
    "rx":    {"name": "Regex Tester",  "port": 5050, "script": "regex_tester.py"},
    "http":  {"name": "HTTP Tester",   "port": 5051, "script": "http_tester.py"},
    "json":  {"name": "JSON Toolkit",  "port": 5052, "script": "json_toolkit.py"},
    "diff":  {"name": "Diff Viewer",   "port": 5053, "script": "diff_viewer.py"},
    "hash":  {"name": "Hash Tool",     "port": 5054, "script": "hash_tool.py"},
    "dechex": {"name": "DEC ↔ HEX",    "port": 5055, "script": "dec_hex_converter.py",
               "args": ["--port", "5055", "--no-browser"]},
    "ts":     {"name": "Timestamp",     "port": 5057, "script": "timestamp_converter.py"},
    "jwt":    {"name": "JWT Decoder",   "port": 5058, "script": "jwt_decoder.py"},
    "color":  {"name": "Color Converter", "port": 5059, "script": "color_converter.py"},
}
procs = {}
procs_lock = threading.Lock()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def port_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ensure_running(key):
    """Запускает утилиту, если её порт ещё не отвечает."""
    tool = TOOLS[key]
    if port_open(tool["port"]):
        return True
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "tools", tool["script"])
    if not os.path.isfile(script):
        raise FileNotFoundError(
            "Папка tools не найдена рядом с лаунчером. Похоже, файл запущен "
            "прямо из архива - распакуйте ZIP целиком и запускайте из папки.")
    env = dict(os.environ, EMBEDDED="1", EMBED_PORT=str(tool["port"]))
    kwargs = {"env": env, "cwd": os.path.dirname(script),
              "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    proc = subprocess.Popen([sys.executable, script] + tool.get("args", []), **kwargs)
    with procs_lock:
        procs[key] = proc
    for _ in range(40):  # до 20 сек на старт
        time.sleep(0.5)
        if port_open(tool["port"]):
            return True
    return False


def kill_children():
    with procs_lock:
        for proc in procs.values():
            try:
                proc.kill()
            except Exception:
                pass


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Dev Tools</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { height:100vh; display:flex; background:#0d1117; color:#e6edf3; overflow:hidden; }
  .side { width:240px; flex-shrink:0; background:rgba(22,27,34,.95); border-right:1px solid #30363d; padding:18px 12px; display:flex; flex-direction:column; gap:6px; }
  .logo { font-size:17px; font-weight:700; color:#79c0ff; padding:6px 10px 16px; }
  .item { display:flex; align-items:center; gap:10px; padding:11px 12px; border-radius:10px; cursor:pointer; color:#c9d1d9; font-size:14px; border:1px solid transparent; }
  .item:hover { background:#21262d; }
  .item.active { background:rgba(31,111,235,.15); border-color:#388bfd; color:#79c0ff; }
  .dot { width:8px; height:8px; border-radius:50%; background:#484f58; flex-shrink:0; }
  .dot.on { background:#3fb950; box-shadow:0 0 6px #3fb950; }
  .hint { margin-top:auto; padding:10px; color:#8b949e; font-size:11.5px; line-height:1.5; }
  iframe { flex:1; border:none; background: radial-gradient(1200px 600px at 20% 10%, #1b2a4a 0%, #0d1117 55%); }
</style></head><body>
<div class="side">
  <div class="logo">Dev Tools</div>
  <div class="item" id="item-rx" onclick="pick('rx', 5050)"><span class="dot"></span>Regex Tester</div>
  <div class="item" id="item-http" onclick="pick('http', 5051)"><span class="dot"></span>HTTP Tester</div>
  <div class="item" id="item-json" onclick="pick('json', 5052)"><span class="dot"></span>JSON Toolkit</div>
  <div class="item" id="item-diff" onclick="pick('diff', 5053)"><span class="dot"></span>Diff Viewer</div>
  <div class="item" id="item-hash" onclick="pick('hash', 5054)"><span class="dot"></span>Hash Tool</div>
  <div class="item" id="item-dechex" onclick="pick('dechex', 5055)"><span class="dot"></span>DEC ↔ HEX</div>
  <div class="item" id="item-ts" onclick="pick('ts', 5057)"><span class="dot"></span>Timestamp</div>
  <div class="item" id="item-jwt" onclick="pick('jwt', 5058)"><span class="dot"></span>JWT Decoder</div>
  <div class="item" id="item-color" onclick="pick('color', 5059)"><span class="dot"></span>Color Converter</div>
  <div class="hint">Все утилиты — локально (127.0.0.1).<br>Закрыли вкладку — всё выключается само.</div>
</div>
<iframe id="frame"></iframe>
<script>
async function pick(key, port) {
  document.querySelectorAll('.item').forEach(el => el.classList.remove('active'));
  document.getElementById('item-' + key).classList.add('active');
  const r = await (await fetch('/api/start', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({key})})).json();
  if(r.ok) {
    document.getElementById('frame').src = 'http://127.0.0.1:' + port;
    document.querySelector('#item-' + key + ' .dot').className = 'dot on';
  } else {
    alert('Не удалось запустить: ' + (r.error || ''));
  }
}
setInterval(() => fetch('/api/heartbeat'), 3000);
pick('rx', 5050);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, data, ctype="application/json; charset=utf-8"):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj):
        self._send(json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        global last_heartbeat
        path = self.path.split("?")[0]
        if path == "/":
            last_heartbeat = time.time()
            self._send(HTML, "text/html; charset=utf-8")
        elif path == "/api/heartbeat":
            last_heartbeat = time.time()
            self._json({"ok": True})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/start":
            n = int(self.headers.get("Content-Length", 0) or 0)
            req = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
            key = req.get("key", "")
            if key not in TOOLS:
                self._json({"ok": False, "error": "unknown tool"})
                return
            try:
                ok = ensure_running(key)
                self._json({"ok": ok})
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)[:200]})
        else:
            self.send_response(404)
            self.end_headers()


def main():
    hide_console()
    server = None
    port = PORT
    for cand in range(PORT, PORT + 5):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", cand), Handler)
            port = cand
            break
        except OSError:
            continue
    if server is None:
        raise SystemExit(f"Порты {PORT}-{PORT + 4} заняты - закройте лишние копии")
    if not os.environ.get("EMBEDDED"):
        webbrowser.open(f"http://localhost:{port}")

    def watchdog():
        while True:
            time.sleep(3)
            if time.time() - last_heartbeat > HEARTBEAT_TIMEOUT_SEC:
                kill_children()
                os._exit(0)

    threading.Thread(target=watchdog, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
