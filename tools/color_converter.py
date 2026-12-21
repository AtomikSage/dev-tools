# -*- coding: utf-8 -*-
"""
Color Converter — HEX ↔ RGB ↔ HSL: живой предпросмотр, оттенки,
комплементарный цвет. Веб-интерфейс: http://localhost:5059
Закрыли вкладку — утилита выключается сама (heartbeat, ~15 сек).
"""
import argparse
import colorsys
import ctypes
import json
import os
import re
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = 5059
PORT = int(os.environ.get("EMBED_PORT", str(DEFAULT_PORT)))
HEARTBEAT_TIMEOUT_SEC = 15
last_heartbeat = time.time()


def hide_console():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def rgb_to_hex(r, g, b):
    return "#{:02X}{:02X}{:02X}".format(int(round(r)), int(round(g)), int(round(b)))


def rgb_to_hsl(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return round(h * 360), round(s * 100), round(l * 100)


def hsl_to_rgb(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, clamp(l, 0, 100) / 100.0,
                                  clamp(s, 0, 100) / 100.0)
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0),
    "orange": (255, 165, 0), "purple": (128, 0, 128), "pink": (255, 192, 203),
    "gray": (128, 128, 128), "grey": (128, 128, 128), "cyan": (0, 255, 255),
    "magenta": (255, 0, 255), "lime": (0, 255, 0), "teal": (0, 128, 128),
    "navy": (0, 0, 128), "brown": (165, 42, 42), "coral": (255, 127, 80),
}


def parse_color(text):
    """HEX (#RGB/#RRGGBB), rgb(r,g,b), hsl(h,s%,l%) или имя цвета -> (r,g,b)."""
    text = text.strip().lower()
    if text in NAMED:
        return NAMED[text], None
    m = re.fullmatch(r"#?([0-9a-f]{6})", text)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), None
    m = re.fullmatch(r"#?([0-9a-f]{3})", text)
    if m:
        h = m.group(1)
        return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16)), None
    m = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", text)
    if m:
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if max(r, g, b) > 255:
            return None, "Компоненты RGB должны быть 0..255"
        return (r, g, b), None
    m = re.fullmatch(r"hsl\(\s*(\d{1,3})\s*,\s*(\d{1,3})%?\s*,\s*(\d{1,3})%?\s*\)", text)
    if m:
        h, s, l = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if h > 360 or s > 100 or l > 100:
            return None, "HSL: оттенок 0..360, насыщенность и светлота 0..100"
        return hsl_to_rgb(h, s, l), None
    return None, "Форматы: #FF8800, rgb(255,136,0), hsl(32,100%,58%) или имя (red, teal…)"


def describe(r, g, b):
    h, s, l = rgb_to_hsl(r, g, b)
    comp = hsl_to_rgb(h + 180, s, l)
    shades = []
    for factor in (0.25, 0.5, 0.75, 1.25, 1.5):
        nl = clamp(l * factor, 4, 96)
        shades.append({"rgb": hsl_to_rgb(h, s, nl),
                       "hex": rgb_to_hex(*hsl_to_rgb(h, s, nl))})
    return {
        "hex": rgb_to_hex(r, g, b),
        "rgb": f"rgb({r}, {g}, {b})",
        "rgb_tuple": [r, g, b],
        "hsl": f"hsl({h}, {s}%, {l}%)",
        "hsl_tuple": [h, s, l],
        "luminance": round((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255, 3),
        "complementary": rgb_to_hex(*comp),
        "shades": shades,
    }


HTML = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Color Converter</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',system-ui,sans-serif; }
  body { background:#0d1117; color:#e6edf3; padding:24px; }
  .card { max-width:860px; margin:0 auto 16px; background:#161b22; border:1px solid #30363d; border-radius:12px; padding:20px 22px; }
  h1 { font-size:19px; color:#79c0ff; margin-bottom:4px; }
  .sub { color:#8b949e; font-size:13px; margin-bottom:14px; }
  input[type=text] { width:100%; background:#0d1117; border:1px solid #30363d; border-radius:8px; color:#e6edf3; padding:10px 12px; font-size:15px; font-family:Consolas,monospace; outline:none; }
  input[type=text]:focus { border-color:#388bfd; }
  input[type=color] { width:64px; height:42px; border:1px solid #30363d; border-radius:8px; background:#0d1117; cursor:pointer; padding:2px; }
  .row { display:flex; gap:12px; align-items:center; }
  .row input[type=text] { flex:1; }
  .err { color:#f85149; font-size:13px; margin-top:10px; }
  table { width:100%; border-collapse:collapse; margin-top:14px; font-size:14px; }
  th,td { text-align:left; padding:8px 10px; border-bottom:1px solid #21262d; }
  th { color:#8b949e; font-weight:600; font-size:12px; }
  .mono { font-family:Consolas,monospace; }
  .copy { cursor:pointer; }
  .copy:hover { color:#79c0ff; }
  .preview { height:110px; border-radius:10px; margin-top:14px; border:1px solid #30363d; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:15px; }
  .swatches { display:flex; gap:8px; margin-top:12px; }
  .sw { flex:1; height:52px; border-radius:8px; border:1px solid #30363d; cursor:pointer; display:flex; align-items:flex-end; justify-content:center; font-size:10.5px; padding-bottom:4px; color:rgba(255,255,255,.85); font-family:Consolas,monospace; }
</style></head><body>

<div class="card">
  <h1>Color Converter</h1>
  <div class="sub">HEX, RGB, HSL или имя цвета (red, teal…) — перевод во всё сразу, живой предпросмотр.</div>
  <div class="row">
    <input type="text" id="color-in" placeholder="#1f6feb · rgb(31,111,235) · hsl(217,76%,52%)" oninput="convert()">
    <input type="color" id="picker" value="#1f6feb" oninput="picked()">
  </div>
  <div class="err" id="err"></div>
  <div class="preview" id="preview" style="background:#1f6feb">#1F6FEB</div>
  <div id="out"></div>
  <div class="sub" style="margin-top:16px">Оттенки и комплементарный — клик копирует HEX:</div>
  <div class="swatches" id="swatches"></div>
</div>

<script>
setInterval(()=>fetch('/api/heartbeat'), 3000);
let timer = null;
function convert(){ clearTimeout(timer); timer = setTimeout(doConvert, 150); }
function picked(){
  document.getElementById('color-in').value = document.getElementById('picker').value;
  convert();
}
function textColor(hex){
  const r = parseInt(hex.substr(1,2),16), g = parseInt(hex.substr(3,2),16), b = parseInt(hex.substr(5,2),16);
  return (0.2126*r + 0.7152*g + 0.0722*b) > 140 ? '#0d1117' : '#e6edf3';
}
function copyHex(hex){ navigator.clipboard.writeText(hex); }
async function doConvert(){
  const v = document.getElementById('color-in').value.trim();
  document.getElementById('err').textContent = '';
  if(!v) return;
  const r = await (await fetch('/api/convert?c=' + encodeURIComponent(v))).json();
  if(r.error){ document.getElementById('err').textContent = r.error; return; }
  const pv = document.getElementById('preview');
  pv.style.background = r.hex;
  pv.style.color = textColor(r.hex);
  pv.textContent = r.hex;
  document.getElementById('picker').value = r.hex;
  document.getElementById('out').innerHTML =
    '<table><tr><th>Формат</th><th>Значение</th></tr>' +
    `<tr><td>HEX</td><td class="mono copy" onclick="copyHex('${r.hex}')">${r.hex}</td></tr>` +
    `<tr><td>RGB</td><td class="mono copy" onclick="copyHex('${r.rgb}')">${r.rgb}</td></tr>` +
    `<tr><td>HSL</td><td class="mono copy" onclick="copyHex('${r.hsl}')">${r.hsl}</td></tr>` +
    `<tr><td>Яркость</td><td>${r.luminance} (0 — чёрный, 1 — белый)</td></tr></table>`;
  let sw = r.shades.map(s =>
    `<div class="sw" style="background:${s.hex}" onclick="copyHex('${s.hex}')" title="Копировать">${s.hex}</div>`).join('');
  sw += `<div class="sw" style="background:${r.complementary}" onclick="copyHex('${r.complementary}')" title="Комплементарный">${r.complementary}</div>`;
  document.getElementById('swatches').innerHTML = sw;
}
doConvert();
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
        elif path == "/api/convert":
            from urllib.parse import parse_qs
            qs = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            rgb, err = parse_color(qs.get("c", [""])[0])
            self._json({"error": err} if err else describe(*rgb))
        else:
            self._send(404, "not found", "text/plain")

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
    parser = argparse.ArgumentParser(description="Color Converter — HEX ↔ RGB ↔ HSL")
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
    print(f"Color Converter — http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
