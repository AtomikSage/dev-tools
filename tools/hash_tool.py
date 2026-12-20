# -*- coding: utf-8 -*-
"""
Hash Tool — MD5/SHA1/SHA256/SHA512 текста и файлов, сверка с эталоном.
Веб-интерфейс: http://localhost:5054
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import ctypes
import hashlib
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 5054
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()

ALGOS = ["md5", "sha1", "sha256", "sha512"]


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def _force_dialog_topmost():
    """Windows не даёт фоновому процессу вывести окно наперёд —
    находим окно диалога и сами делаем его поверх всех."""
    titles = ("Открытие", "Open", "Выберите файл")
    u32 = ctypes.windll.user32
    for _ in range(600):
        for title in titles:
            hwnd = u32.FindWindowW(None, title)
            if hwnd:
                u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x3)  # HWND_TOPMOST
                u32.SetForegroundWindow(hwnd)
                return
        time.sleep(0.05)


def browse_file():
    """Нативный диалог выбора файла через tkinter — принудительно поверх окон."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        threading.Thread(target=_force_dialog_topmost, daemon=True).start()
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()
        path = filedialog.askopenfilename(parent=root, title="Выберите файл")
        root.destroy()
        return path.replace("/", "\\")
    except Exception:
        return ""


def hashes_of_file(path, chunk=1024 * 1024):
    hs = {a: hashlib.new(a) for a in ALGOS}
    with open(path, "rb") as fh:
        while True:
            data = fh.read(chunk)
            if not data:
                break
            for h in hs.values():
                h.update(data)
    return {a: h.hexdigest() for a, h in hs.items()}


def hashes_of_text(text):
    raw = text.encode("utf-8")
    return {a: hashlib.new(a, raw).hexdigest() for a in ALGOS}


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Hash Tool</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { min-height:100vh; background: radial-gradient(1200px 600px at 20% 10%, #1b2a4a 0%, #0d1117 55%); color:#e6edf3; padding:24px; display:flex; justify-content:center; }
  .wrap { width:100%; max-width:900px; }
  .card { background:rgba(22,27,34,.92); border:1px solid #30363d; border-radius:16px; padding:28px; box-shadow:0 20px 60px rgba(0,0,0,.5); backdrop-filter:blur(8px); margin-bottom:16px; overflow:hidden; }
  h1 { font-size:22px; color:#79c0ff; margin-bottom:4px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:20px; }
  label { font-size:12px; color:#8b949e; text-transform:uppercase; letter-spacing:.5px; display:block; margin-bottom:6px; }
  textarea, input[type=text] { width:100%; padding:10px 12px; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; font-size:13.5px; font-family:Consolas,monospace; margin-bottom:12px; }
  textarea { min-height:100px; resize:vertical; }
  textarea:focus, input:focus { outline:none; border-color:#388bfd; }
  button.go { padding:10px 20px; border:none; border-radius:10px; font-size:14px; font-weight:600; cursor:pointer; color:#fff; background:linear-gradient(135deg,#1f6feb,#388bfd); }
  button.go:hover { background:linear-gradient(135deg,#388bfd,#58a6ff); }
  table { width:100%; border-collapse:collapse; }
  td { padding:8px 6px; border-bottom:1px solid #21262d; }
  td.algo { color:#79c0ff; font-weight:600; width:90px; text-transform:uppercase; font-size:13px; }
  td.hash { font-family:Consolas,monospace; font-size:12.5px; word-break:break-all; color:#a5d6ff; }
  td.hash.match { color:#3fb950; }
  td.hash.nomatch { color:#f85149; }
  .verdict { font-size:14px; margin-top:12px; min-height:20px; }
  .ok { color:#3fb950; } .bad { color:#f85149; }
</style></head><body>
<div class="wrap">
<div class="card">
  <h1>Hash Tool</h1>
  <div class="sub">MD5 · SHA-1 · SHA-256 · SHA-512 текста и файлов · всё локально (127.0.0.1)</div>
  <label>Текст</label>
  <textarea id="text" placeholder="Введите текст — хеши посчитаются сами" oninput="fromText()"></textarea>
  <label>...или файл</label>
  <div style="display:flex;gap:8px;margin-bottom:12px">
    <input type="text" id="filepath" style="margin-bottom:0" placeholder="C:\Users\...\setup.exe" oninput="fromFile()">
    <button class="go" style="white-space:nowrap" onclick="browse()">Обзор</button>
  </div>
  <label>Сверить с эталоном (необязательно)</label>
  <input type="text" id="expect" placeholder="Вставьте ожидаемый хеш" oninput="check()">
  <div class="verdict" id="verdict"></div>
</div>
<div class="card" id="card-res" style="display:none">
  <table id="tbl"></table>
</div>
</div>
<script>
let HASHES = {};
function esc(s){ return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
function render(){
  const box = document.getElementById('card-res');
  if(!Object.keys(HASHES).length){ box.style.display = 'none'; return; }
  const exp = document.getElementById('expect').value.trim().toLowerCase();
  document.getElementById('tbl').innerHTML = Object.entries(HASHES).map(([algo, h]) => {
    let cls = '';
    if(exp) cls = h.toLowerCase() === exp ? 'match' : 'nomatch';
    return `<tr><td class="algo">${algo}</td><td class="hash ${cls}">${h}</td></tr>`;
  }).join('');
  box.style.display = 'block';
  const v = document.getElementById('verdict');
  if(exp){
    const hit = Object.values(HASHES).some(h => h.toLowerCase() === exp);
    v.textContent = hit ? '✔ Хеш совпал — файл целый' : '✖ Ни один хеш не совпал';
    v.className = 'verdict ' + (hit ? 'ok' : 'bad');
  } else { v.textContent = ''; }
}
let deb = null;
async function call(endpoint, payload){
  clearTimeout(deb);
  deb = setTimeout(async () => {
    const r = await (await fetch(endpoint, {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify(payload)})).json();
    if(r.error){ HASHES = {}; document.getElementById('verdict').textContent = '✖ ' + r.error; document.getElementById('verdict').className = 'verdict bad'; render(); return; }
    HASHES = r.hashes;
    render();
  }, 300);
}
function fromText(){ call('/api/text', {text: document.getElementById('text').value}); }
function fromFile(){ call('/api/file', {path: document.getElementById('filepath').value.trim()}); }
async function browse(){
  const r = await (await fetch('/api/browse', {method:'POST'})).json();
  if(r.path){ document.getElementById('filepath').value = r.path; fromFile(); }
}
function check(){ render(); }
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

        if path == "/api/text":
            text = req.get("text", "")
            if not text:
                self._json({"hashes": {}})
            else:
                self._json({"hashes": hashes_of_text(text)})

        elif path == "/api/browse":
            self._json({"path": browse_file()})

        elif path == "/api/file":
            fpath = req.get("path", "")
            if not fpath:
                self._json({"hashes": {}})
                return
            if not os.path.isfile(fpath):
                self._json({"error": "Файл не найден"})
                return
            try:
                self._json({"hashes": hashes_of_file(fpath)})
            except OSError as exc:
                self._json({"error": str(exc)[:200]})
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
