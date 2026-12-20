# -*- coding: utf-8 -*-
"""
JSON Toolkit — форматирование, валидация, минификация JSON, JSON→CSV, Base64.
Веб-интерфейс: http://localhost:5052
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import base64
import ctypes
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 5052
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def json_to_csv(data):
    """Массив плоских объектов → CSV."""
    if not isinstance(data, list) or not data or not all(isinstance(x, dict) for x in data):
        return None
    keys = []
    for obj in data:
        for k in obj:
            if k not in keys:
                keys.append(k)

    def cell(v):
        s = "" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v))
        if any(c in s for c in ';",\n'):
            s = '"' + s.replace('"', '""') + '"'
        return s

    lines = [";".join(keys)]
    for obj in data:
        lines.append(";".join(cell(obj.get(k)) for k in keys))
    return "\n".join(lines)


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>JSON Toolkit</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { min-height:100vh; background: radial-gradient(1200px 600px at 20% 10%, #1b2a4a 0%, #0d1117 55%); color:#e6edf3; padding:24px; display:flex; justify-content:center; }
  .wrap { width:100%; max-width:900px; }
  .card { background:rgba(22,27,34,.92); border:1px solid #30363d; border-radius:16px; padding:28px; box-shadow:0 20px 60px rgba(0,0,0,.5); backdrop-filter:blur(8px); margin-bottom:16px; overflow:hidden; }
  h1 { font-size:22px; color:#79c0ff; margin-bottom:4px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:20px; }
  textarea { width:100%; min-height:220px; padding:12px; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; font-size:13.5px; font-family:Consolas,monospace; resize:vertical; margin-bottom:12px; }
  textarea:focus { outline:none; border-color:#388bfd; }
  .btns { display:flex; gap:8px; flex-wrap:wrap; }
  button.go { padding:10px 18px; border:none; border-radius:10px; font-size:13.5px; font-weight:600; cursor:pointer; color:#fff; background:linear-gradient(135deg,#1f6feb,#388bfd); }
  button.go:hover { background:linear-gradient(135deg,#388bfd,#58a6ff); }
  button.ghost { padding:10px 16px; background:#21262d; border:1px solid #30363d; border-radius:10px; color:#c9d1d9; font-size:13.5px; cursor:pointer; }
  button.ghost:hover { background:#30363d; }
  .status { font-size:13.5px; margin-top:12px; min-height:20px; }
  .ok { color:#3fb950; } .bad { color:#f85149; }
</style></head><body>
<div class="wrap">
<div class="card">
  <h1>JSON Toolkit</h1>
  <div class="sub">Форматирование, валидация, минификация, JSON → CSV, Base64 · всё локально (127.0.0.1)</div>
  <textarea id="io" placeholder='{"вставьте": "JSON сюда"}' oninput="validate()"></textarea>
  <div class="btns">
    <button class="go" onclick="fmt(2)">Форматировать</button>
    <button class="ghost" onclick="minify()">Минифицировать</button>
    <button class="ghost" onclick="toCsv()">JSON → CSV</button>
    <button class="ghost" onclick="b64('enc')">Base64 →</button>
    <button class="ghost" onclick="b64('dec')">→ Base64 раскодировать</button>
    <button class="ghost" onclick="copyOut()">Копировать</button>
  </div>
  <div class="status" id="status"></div>
</div>
</div>
<script>
function say(ok, text){ const s = document.getElementById('status'); s.textContent = text; s.className = 'status ' + (ok ? 'ok' : 'bad'); }
function validate(){
  const v = document.getElementById('io').value.trim();
  if(!v){ say(true, ''); return; }
  try { JSON.parse(v); say(true, '✔ валидный JSON'); }
  catch(e){ say(false, '✖ ' + e.message); }
}
async function api(action, extra){
  const r = await (await fetch('/api/' + action, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(Object.assign({text: document.getElementById('io').value}, extra || {}))})).json();
  if(r.error){ say(false, '✖ ' + r.error); return null; }
  return r;
}
async function fmt(indent){
  const r = await api('format', {indent});
  if(r){ document.getElementById('io').value = r.text; say(true, '✔ отформатировано'); }
}
async function minify(){
  const r = await api('minify');
  if(r){ document.getElementById('io').value = r.text; say(true, '✔ минифицировано'); }
}
async function toCsv(){
  const r = await api('csv');
  if(r){ document.getElementById('io').value = r.text; say(true, '✔ CSV (разделитель — точка с запятой)'); }
}
async function b64(dir){
  const r = await api('base64', {dir});
  if(r){ document.getElementById('io').value = r.text; say(true, '✔ готово'); }
}
function copyOut(){
  navigator.clipboard.writeText(document.getElementById('io').value);
  say(true, '✔ скопировано в буфер');
}
setInterval(()=>fetch('/api/heartbeat'), 3000);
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
        n = int(self.headers.get("Content-Length", 0) or 0)
        req = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        text = req.get("text", "")

        if path in ("/api/format", "/api/minify", "/api/csv"):
            try:
                data = json.loads(text)
            except ValueError as exc:
                self._json({"error": f"Невалидный JSON: {exc}"})
                return
            if path == "/api/format":
                self._json({"text": json.dumps(data, ensure_ascii=False,
                                               indent=int(req.get("indent", 2)))})
            elif path == "/api/minify":
                self._json({"text": json.dumps(data, ensure_ascii=False, separators=(",", ":"))})
            else:
                csv = json_to_csv(data)
                if csv is None:
                    self._json({"error": "Нужен массив объектов: [{...}, {...}]"})
                else:
                    self._json({"text": csv})

        elif path == "/api/base64":
            if req.get("dir") == "enc":
                self._json({"text": base64.b64encode(text.encode("utf-8")).decode("ascii")})
            else:
                try:
                    self._json({"text": base64.b64decode(text.strip()).decode("utf-8")})
                except Exception:
                    self._json({"error": "Это не base64 или не UTF-8"})
        else:
            self.send_response(404)
            self.end_headers()


def main():
    hide_console()
    if not os.environ.get("EMBEDDED"):
        webbrowser.open(f"http://localhost:{PORT}")

    def watchdog():
        while True:
            time.sleep(3)
            if time.time() - last_heartbeat > HEARTBEAT_TIMEOUT_SEC:
                os._exit(0)

    threading.Thread(target=watchdog, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
