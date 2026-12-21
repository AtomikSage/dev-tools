# -*- coding: utf-8 -*-
"""
Timestamp Converter — epoch ↔ дата: живые часы, перевод туда-обратно,
пакетный режим. Веб-интерфейс: http://localhost:5057
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import argparse
import ctypes
import json
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = 5057
PORT = int(os.environ.get("EMBED_PORT", str(DEFAULT_PORT)))
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def ts_to_dates(value):
    """Принимает секунды или миллисекунды (авто), возвращает локальную и UTC дату."""
    try:
        num = float(str(value).strip())
    except ValueError:
        return None, "Введите число — Unix timestamp (секунды или миллисекунды)"
    unit = "мс" if abs(num) >= 1e11 else "с"
    seconds = num / 1000.0 if unit == "мс" else num
    if abs(seconds) > 253402300799:  # за пределами datetime (9999 год)
        return None, "Слишком большое значение — не похоже на timestamp"
    try:
        dt_utc = datetime.fromtimestamp(seconds, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None, "Timestamp вне диапазона дат"
    dt_local = dt_utc.astimezone()
    return {
        "unit": unit,
        "utc": dt_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "local": dt_local.strftime("%Y-%m-%d %H:%M:%S"),
        "tz": dt_local.strftime("%Z%z"),
        "iso": dt_utc.isoformat(),
        "weekday": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][dt_local.weekday()],
    }, None


DATE_PATTERNS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$"), "ymd"),
    (re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})[ T](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$"), "dmy"),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), "ymd_date"),
    (re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$"), "dmy_date"),
]


def date_to_ts(text, use_utc):
    """Строка даты -> epoch. Форматы: YYYY-MM-DD[ HH:MM[:SS]] или DD.MM.YYYY."""
    text = text.strip()
    parsed = None
    for rx, kind in DATE_PATTERNS:
        m = rx.match(text)
        if not m:
            continue
        g = m.groups()
        if kind.startswith("ymd"):
            y, mo, d = int(g[0]), int(g[1]), int(g[2])
        else:
            d, mo, y = int(g[0]), int(g[1]), int(g[2])
        h = int(g[3]) if g[3] else 0
        mi = int(g[4]) if g[4] else 0
        s = int(g[5]) if g[5] else 0
        parsed = (y, mo, d, h, mi, s)
        break
    if not parsed:
        return None, "Формат: ГГГГ-ММ-ДД ЧЧ:ММ[:СС] или ДД.ММ.ГГГГ [ЧЧ:ММ]"
    try:
        if use_utc:
            dt = datetime(*parsed, tzinfo=timezone.utc)
        else:
            dt = datetime(*parsed).astimezone()
    except ValueError as exc:
        return None, f"Некорректная дата: {exc}"
    ts = dt.timestamp()
    return {"ts": int(ts), "ms": int(ts * 1000),
            "iso": dt.astimezone(timezone.utc).isoformat()}, None


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Timestamp Converter</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { background:#0d1117; color:#e6edf3; padding:24px; }
  .card { max-width:860px; margin:0 auto 16px; background:#161b22; border:1px solid #30363d; border-radius:12px; padding:20px 22px; }
  h1 { font-size:19px; color:#79c0ff; margin-bottom:4px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:14px; }
  label { display:block; font-size:12.5px; color:#8b949e; margin:12px 0 4px; }
  input[type=text] { width:100%; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; padding:9px 12px; font-size:14px; outline:none; }
  input[type=text]:focus { border-color:#388bfd; }
  button { background:#21262d; color:#c9d1d9; border:1px solid #30363d; border-radius:8px; padding:9px 16px; font-size:13.5px; cursor:pointer; margin-top:12px; }
  button.go { background:#1f6feb; border-color:#388bfd; color:#fff; font-weight:600; }
  button:hover { filter:brightness(1.15); }
  table { width:100%; border-collapse:collapse; margin-top:12px; font-size:13.5px; }
  th,td { text-align:left; padding:8px 10px; border-bottom:1px solid #21262d; }
  th { color:#8b949e; font-weight:600; font-size:12px; }
  .big { font-size:22px; font-weight:700; color:#3fb950; font-variant-numeric:tabular-nums; }
  .mono { font-family:Consolas,monospace; }
  .err { color:#f85149; font-size:13px; margin-top:10px; }
  .copy { cursor:pointer; color:#79c0ff; }
  .copy:hover { text-decoration:underline; }
  textarea { width:100%; min-height:110px; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; padding:9px 12px; font-size:13px; font-family:Consolas,monospace; outline:none; resize:vertical; }
</style></head><body>

<div class="card">
  <h1>Сейчас</h1>
  <div class="sub">Текущее время — обновляется каждую секунду. Клик по числу копирует его.</div>
  <div class="big mono copy" id="now-ts" title="Копировать"></div>
  <table><tr><th>Локально</th><th>UTC</th><th>Миллисекунды</th></tr>
    <tr><td class="mono" id="now-local"></td><td class="mono" id="now-utc"></td>
        <td class="mono copy" id="now-ms" title="Копировать"></td></tr></table>
</div>

<div class="card">
  <h1>Timestamp → дата</h1>
  <div class="sub">Секунды или миллисекунды — определит сам (живой перевод при вводе).</div>
  <input type="text" id="ts-in" placeholder="1735000000 или 1735000000000" oninput="tsConvert()">
  <div class="err" id="ts-err"></div>
  <div id="ts-out"></div>
</div>

<div class="card">
  <h1>Дата → timestamp</h1>
  <div class="sub">Форматы: ГГГГ-ММ-ДД ЧЧ:ММ[:СС] или ДД.ММ.ГГГГ [ЧЧ:ММ].</div>
  <input type="text" id="date-in" placeholder="2025-12-24 18:00:00">
  <label><input type="checkbox" id="date-utc"> трактовать как UTC (иначе локальное время)</label>
  <button class="go" onclick="dateConvert()">Перевести</button>
  <div class="err" id="date-err"></div>
  <div id="date-out"></div>
</div>

<div class="card">
  <h1>Пакетный перевод</h1>
  <div class="sub">По одному timestamp в строке (секунды или мс), комментарии после #.</div>
  <textarea id="batch-in" placeholder="1735000000&#10;1735000000000&#10;# комментарий"></textarea>
  <button class="go" onclick="batchConvert()">Перевести всё</button>
  <div id="batch-out"></div>
</div>

<script>
setInterval(()=>fetch('/api/heartbeat'), 3000);
function copyNum(id){
  const t = document.getElementById(id).textContent.replace(/\s/g,'');
  navigator.clipboard.writeText(t);
}
document.getElementById('now-ts').onclick = ()=>copyNum('now-ts');
document.getElementById('now-ms').onclick = ()=>copyNum('now-ms');

async function tick(){
  const r = await (await fetch('/api/now')).json();
  document.getElementById('now-ts').textContent = r.ts.toLocaleString('ru-RU');
  document.getElementById('now-ms').textContent = r.ms.toLocaleString('ru-RU');
  document.getElementById('now-local').textContent = r.local;
  document.getElementById('now-utc').textContent = r.utc;
}
setInterval(tick, 1000); tick();

async function tsConvert(){
  const v = document.getElementById('ts-in').value.trim();
  document.getElementById('ts-err').textContent = '';
  document.getElementById('ts-out').innerHTML = '';
  if(!v) return;
  const r = await (await fetch('/api/ts2date?v=' + encodeURIComponent(v))).json();
  if(r.error){ document.getElementById('ts-err').textContent = r.error; return; }
  document.getElementById('ts-out').innerHTML =
    '<table><tr><th></th><th>Значение</th></tr>' +
    `<tr><td>Единицы</td><td>${r.unit === 'мс' ? 'миллисекунды' : 'секунды'}</td></tr>` +
    `<tr><td>Локально</td><td class="mono">${r.local} (${r.tz}), ${r.weekday}</td></tr>` +
    `<tr><td>UTC</td><td class="mono">${r.utc}</td></tr>` +
    `<tr><td>ISO 8601</td><td class="mono">${r.iso}</td></tr></table>`;
}

async function dateConvert(){
  const v = document.getElementById('date-in').value.trim();
  const utc = document.getElementById('date-utc').checked;
  document.getElementById('date-err').textContent = '';
  document.getElementById('date-out').innerHTML = '';
  if(!v) return;
  const r = await (await fetch(`/api/date2ts?v=${encodeURIComponent(v)}&utc=${utc?1:0}`)).json();
  if(r.error){ document.getElementById('date-err').textContent = r.error; return; }
  document.getElementById('date-out').innerHTML =
    '<table><tr><th>Unix (сек)</th><th>Unix (мс)</th><th>ISO 8601 UTC</th></tr><tr>' +
    `<td class="mono">${r.ts}</td><td class="mono">${r.ms}</td><td class="mono">${r.iso}</td></tr></table>`;
}

async function batchConvert(){
  const v = document.getElementById('batch-in').value;
  const r = await (await fetch('/api/batch', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({text: v})})).json();
  let rows = '';
  for(const it of r.items){
    rows += it.error
      ? `<tr><td class="mono">${it.source}</td><td style="color:#f85149">${it.error}</td></tr>`
      : `<tr><td class="mono">${it.source}</td><td class="mono">${it.local} (${it.weekday}) · UTC ${it.utc}</td></tr>`;
  }
  document.getElementById('batch-out').innerHTML =
    rows ? '<table><tr><th>Timestamp</th><th>Дата</th></tr>' + rows + '</table>' : '';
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
        elif path == "/api/now":
            ts = time.time()
            dt_utc = datetime.fromtimestamp(ts, tz=timezone.utc)
            self._json({"ts": int(ts), "ms": int(ts * 1000),
                        "utc": dt_utc.strftime("%Y-%m-%d %H:%M:%S"),
                        "local": dt_utc.astimezone().strftime("%Y-%m-%d %H:%M:%S")})
        elif path == "/api/ts2date":
            qs = self._qs()
            data, err = ts_to_dates(qs.get("v", [""])[0])
            self._json({"error": err} if err else data)
        elif path == "/api/date2ts":
            qs = self._qs()
            data, err = date_to_ts(qs.get("v", [""])[0], qs.get("utc", ["0"])[0] == "1")
            self._json({"error": err} if err else data)
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        global last_heartbeat
        last_heartbeat = time.time()
        path = self.path.split("?", 1)[0]
        if path == "/api/batch":
            req = self._read_json()
            items = []
            for line in str(req.get("text", "")).splitlines():
                source = line.split("#", 1)[0].strip()
                if not source:
                    continue
                data, err = ts_to_dates(source)
                items.append({"source": source, "error": err} if err
                             else {"source": source, "error": None, **data})
            self._json({"items": items[:200]})
        else:
            self._send(404, "not found", "text/plain")

    def _qs(self):
        from urllib.parse import parse_qs
        return parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 1_000_000:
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
    parser = argparse.ArgumentParser(description="Timestamp Converter — epoch ↔ дата")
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
    print(f"Timestamp Converter — http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
