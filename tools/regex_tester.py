# -*- coding: utf-8 -*-
"""
Regex Tester — подбор регулярных выражений с подсветкой совпадений и групп.
Веб-интерфейс: http://localhost:5050
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import ctypes
import json
import os
import re
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 5050
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Regex Tester</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { min-height:100vh; background: radial-gradient(1200px 600px at 20% 10%, #1b2a4a 0%, #0d1117 55%); color:#e6edf3; padding:24px; display:flex; justify-content:center; }
  .wrap { width:100%; max-width:900px; }
  .card { background:rgba(22,27,34,.92); border:1px solid #30363d; border-radius:16px; padding:28px; box-shadow:0 20px 60px rgba(0,0,0,.5); backdrop-filter:blur(8px); margin-bottom:16px; overflow:hidden; }
  h1 { font-size:22px; color:#79c0ff; margin-bottom:4px; }
  h2 { font-size:16px; color:#79c0ff; margin-bottom:12px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:20px; }
  label { font-size:12px; color:#8b949e; text-transform:uppercase; letter-spacing:.5px; display:block; margin-bottom:6px; }
  input[type=text], textarea { width:100%; padding:10px 12px; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; font-size:14px; font-family:Consolas,monospace; margin-bottom:12px; }
  input:focus, textarea:focus { outline:none; border-color:#388bfd; }
  textarea { min-height:140px; resize:vertical; }
  .flags { display:flex; gap:14px; margin-bottom:14px; flex-wrap:wrap; }
  .flags label { display:flex; align-items:center; gap:6px; text-transform:none; font-size:13.5px; color:#c9d1d9; margin:0; cursor:pointer; }
  .flags input { width:15px; height:15px; accent-color:#388bfd; }
  .err { color:#f85149; font-size:13.5px; margin-bottom:10px; min-height:18px; }
  .count { color:#3fb950; font-size:13.5px; margin-bottom:10px; }
  .result { background:#0d1117; border:1px solid #30363d; border-radius:8px; padding:14px; font-family:Consolas,monospace; font-size:13.5px; white-space:pre-wrap; word-break:break-all; max-height:300px; overflow:auto; }
  mark { background:rgba(210,153,34,.45); color:#fff; border-radius:3px; padding:0 1px; }
  table { width:100%; border-collapse:collapse; font-size:13px; margin-top:8px; }
  th { text-align:left; color:#8b949e; font-size:11.5px; text-transform:uppercase; padding:6px; border-bottom:1px solid #30363d; }
  td { padding:6px; border-bottom:1px solid #21262d; font-family:Consolas,monospace; font-size:12.5px; }
</style></head><body>
<div class="wrap">
<div class="card">
  <h1>Regex Tester</h1>
  <div class="sub">Подбор регулярных выражений с живой подсветкой · всё локально (127.0.0.1)</div>
  <label>Регулярное выражение</label>
  <input type="text" id="pattern" placeholder="\+7[\d\-\s()]{10,}" oninput="run()">
  <div class="flags">
    <label><input type="checkbox" id="f_i" checked onchange="run()"> регистр не важен (i)</label>
    <label><input type="checkbox" id="f_m" onchange="run()"> многострочный (m)</label>
    <label><input type="checkbox" id="f_s" onchange="run()"> точка = всё (s)</label>
  </div>
  <label>Текст для проверки</label>
  <textarea id="text" placeholder="Вставьте текст — совпадения подсветятся..." oninput="run()"></textarea>
  <div class="err" id="err"></div>
  <div class="count" id="count"></div>
</div>
<div class="card" id="card-res" style="display:none">
  <h2>Совпадения в тексте</h2>
  <div class="result" id="result"></div>
</div>
<div class="card" id="card-groups" style="display:none">
  <h2>Группы</h2>
  <div id="groups"></div>
</div>
</div>
<script>
let timer = null;
function run(){
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const pattern = document.getElementById('pattern').value;
    const text = document.getElementById('text').value;
    const err = document.getElementById('err');
    err.textContent = '';
    document.getElementById('count').textContent = '';
    document.getElementById('card-res').style.display = 'none';
    document.getElementById('card-groups').style.display = 'none';
    if(!pattern || !text) return;
    const flags = [];
    if(document.getElementById('f_i').checked) flags.push('i');
    if(document.getElementById('f_m').checked) flags.push('m');
    if(document.getElementById('f_s').checked) flags.push('s');
    const r = await (await fetch('/api/match', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({pattern, text, flags: flags.join('')})})).json();
    if(r.error){ err.textContent = 'Ошибка в шаблоне: ' + r.error; return; }
    document.getElementById('count').textContent = 'Совпадений: ' + r.matches.length;
    // подсветка
    let html = '', pos = 0;
    r.matches.forEach(m => {
      html += esc(text.slice(pos, m.start)) + '<mark>' + esc(m.text) + '</mark>';
      pos = m.end;
    });
    html += esc(text.slice(pos));
    document.getElementById('result').innerHTML = html;
    document.getElementById('card-res').style.display = 'block';
    // группы
    const withGroups = r.matches.filter(m => m.groups.length);
    if(withGroups.length){
      document.getElementById('groups').innerHTML = '<table><tr><th>#</th><th>Совпадение</th><th>Группы</th></tr>' +
        withGroups.map((m, i) => `<tr><td>${i+1}</td><td>${esc(m.text)}</td><td>${m.groups.map(g => esc(g)).join(' | ')}</td></tr>`).join('') + '</table>';
      document.getElementById('card-groups').style.display = 'block';
    }
  }, 250);
}
function esc(s){ return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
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
        if path != "/api/match":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length", 0) or 0)
        req = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        flag_map = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}
        flags = 0
        for f in req.get("flags", ""):
            flags |= flag_map.get(f, 0)
        try:
            rx = re.compile(req.get("pattern", ""), flags)
        except re.error as exc:
            self._json({"error": str(exc)})
            return
        text = req.get("text", "")[:200000]
        matches = []
        for m in rx.finditer(text):
            if len(matches) >= 1000:
                break
            matches.append({
                "start": m.start(), "end": m.end(), "text": m.group(0),
                "groups": [g if g is not None else "" for g in m.groups()],
            })
        self._json({"matches": matches})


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
