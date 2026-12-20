#!/usr/bin/env python3
"""DEC ↔ HEX — локальный веб-конвертер целых чисел (только стандартная библиотека).

Сервер поднимается на localhost и отдаёт полноценный интерфейс в браузере:
  · одно число (живой перевод, копирование, сохранение в историю);
  · пакетный перевод (по числу в строке, комментарии после #);
  · история последних 200 операций.

Запуск:
    python dec_hex_converter.py                 # http://127.0.0.1:8000
    python dec_hex_converter.py --port 8080     # другой порт
    python dec_hex_converter.py --no-browser    # не открывать браузер
    python dec_hex_converter.py 255             # быстрый перевод в консоли
    python dec_hex_converter.py FF --to-dec     # HEX → DEC в консоли
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
HISTORY_LIMIT = 200


# --------------------------------------------------------------------------- #
#  Преобразование чисел
# --------------------------------------------------------------------------- #
def dec_to_hex(value: int, uppercase: bool = True, prefix: bool = False) -> str:
    sign = "-" if value < 0 else ""
    digits = format(abs(value), "X" if uppercase else "x")
    return f"{sign}{'0x' if prefix else ''}{digits}"


def hex_to_dec(text: str) -> int:
    cleaned = re.sub(r"[\s_]", "", text).replace("−", "-")
    match = re.fullmatch(r"([+-]?)(?:0[xX])?([0-9a-fA-F]+)", cleaned)
    if not match:
        raise ValueError("Введите корректное HEX-число, например: FF, 0xFF или -2A")
    sign, digits = match.groups()
    value = int(digits, 16)
    return -value if sign == "-" else value


def parse_dec(text: str) -> int:
    cleaned = re.sub(r"[\s_]", "", text).replace("−", "-")
    if not re.fullmatch(r"[+-]?\d+", cleaned):
        raise ValueError("Введите корректное DEC-число, например: 255 или -42")
    return int(cleaned, 10)


def convert_one(text: str, direction: str = "dec",
                uppercase: bool = True, prefix: bool = False) -> str:
    """direction: "dec" — DEC→HEX, "hex" — HEX→DEC."""
    if direction == "hex":
        return str(hex_to_dec(text))
    return dec_to_hex(parse_dec(text), uppercase=uppercase, prefix=prefix)


def convert_batch(text: str, direction: str = "dec",
                  uppercase: bool = True, prefix: bool = False) -> list[dict]:
    """Переводит по одному числу в строке, пропуская пустые строки и #-комментарии."""
    results: list[dict] = []
    for number, line in enumerate(text.splitlines(), 1):
        source = line.split("#", 1)[0].strip()
        if not source:
            continue
        try:
            results.append({
                "line": number,
                "source": source,
                "result": convert_one(source, direction, uppercase, prefix),
                "error": None,
            })
        except ValueError as exc:
            results.append({
                "line": number,
                "source": source,
                "result": None,
                "error": str(exc),
            })
    return results


# --------------------------------------------------------------------------- #
#  История (в памяти процесса, общая для всех вкладок браузера)
# --------------------------------------------------------------------------- #
class History:
    def __init__(self, limit: int = HISTORY_LIMIT) -> None:
        self._items: list[str] = []
        self._limit = limit
        self._lock = threading.Lock()

    def add(self, entry: str) -> None:
        stamped = f"{datetime.now():%H:%M:%S}   {entry}"
        with self._lock:
            self._items.insert(0, stamped)
            del self._items[self._limit:]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def snapshot(self) -> list[str]:
        with self._lock:
            return list(self._items)


HISTORY = History()


# --------------------------------------------------------------------------- #
#  HTML-интерфейс
# --------------------------------------------------------------------------- #
PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DEC ↔ HEX Converter</title>
<style>
  :root {
    --bg: #0d1117;
    --card: rgba(22, 27, 34, 0.92);
    --line: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #79c0ff;
    --accent-2: #388bfd;
    --ok: #3fb950;
    --warn: #d29922;
    --err: #f85149;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    padding: 32px 16px;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: var(--text);
    background: radial-gradient(1200px 600px at 20% 10%, #1b2a4a 0%, #0d1117 55%);
  }
  .mono { font-family: Consolas, "Cascadia Mono", "SF Mono", monospace; }
  .app {
    max-width: 880px;
    margin: 0 auto;
    padding: 28px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 20px;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.45);
  }
  .head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
  h1 {
    margin: 0;
    font-size: 24px;
    letter-spacing: 0.5px;
    color: var(--accent);
  }
  .head h1 span { opacity: 0.7; }
  .sub { margin: 6px 0 0; color: var(--muted); font-size: 13px; }
  .badge {
    display: inline-flex; align-items: center; gap: 8px;
    padding: 7px 12px; border-radius: 999px;
    border: 1px solid rgba(52, 211, 153, 0.35);
    background: rgba(52, 211, 153, 0.08);
    color: var(--ok); font-size: 12px; font-weight: 600; white-space: nowrap;
  }
  .badge i {
    width: 8px; height: 8px; border-radius: 50%;
    background: var(--ok); box-shadow: 0 0 0 4px rgba(52, 211, 153, 0.15);
  }
  .tabs { display: flex; gap: 8px; margin: 22px 0 18px; flex-wrap: wrap; }
  .tab {
    border: 1px solid var(--line);
    background: transparent;
    color: var(--muted);
    padding: 9px 16px;
    border-radius: 999px;
    font: inherit; font-size: 14px;
    cursor: pointer;
    transition: 0.15s ease;
  }
  .tab:hover { color: var(--text); border-color: #2f4066; }
  .tab.active {
    color: #fff;
    background: linear-gradient(135deg, #1f6feb, #388bfd);
    border-color: transparent; font-weight: 600;
  }
  .panel { display: none; animation: rise 0.18s ease; }
  .panel.active { display: block; }
  @keyframes rise { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
  .segmented {
    display: inline-flex; padding: 4px; gap: 4px;
    border: 1px solid var(--line); border-radius: 12px;
    background: #0d1117; margin-bottom: 18px;
  }
  .seg {
    border: 0; background: transparent; color: var(--muted);
    padding: 8px 16px; border-radius: 9px;
    font: inherit; font-size: 13px; cursor: pointer; transition: 0.15s ease;
  }
  .seg:hover { color: var(--text); }
  .seg.active {
    background: rgba(31, 111, 235, 0.15); color: var(--accent); font-weight: 600;
    box-shadow: inset 0 0 0 1px #388bfd;
  }
  .field-label, .pane-label {
    display: block; color: var(--muted); font-size: 12px;
    text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 8px;
  }
  .input, textarea {
    width: 100%;
    padding: 14px 16px;
    color: var(--text);
    background: #0d1117;
    border: 1px solid var(--line);
    border-radius: 12px;
    font-size: 15px;
    outline: none;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }
  .input:focus, textarea:focus {
    border-color: #388bfd;
    box-shadow: 0 0 0 3px rgba(56, 139, 253, 0.15);
  }
  .input.big { font-size: 22px; padding: 16px 18px; letter-spacing: 0.04em; }
  textarea { resize: vertical; min-height: 220px; line-height: 1.55; }
  .options { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; margin: 14px 0 18px; }
  .check {
    display: inline-flex; align-items: center; gap: 8px;
    color: var(--muted); font-size: 14px; cursor: pointer; user-select: none;
  }
  .check input { width: 16px; height: 16px; accent-color: var(--accent); }
  .hint { color: #6e7681; font-size: 12px; }
  .result-box {
    border: 1px solid var(--line); border-radius: 14px;
    padding: 16px 18px; background: #0d1117;
  }
  .result-label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; }
  .result {
    margin-top: 6px;
    font-size: clamp(26px, 6vw, 40px);
    font-weight: 700;
    color: var(--accent);
    word-break: break-all;
    min-height: 1.2em;
    transition: color 0.15s ease;
  }
  .result.empty { color: #484f58; }
  .status { min-height: 22px; margin: 10px 0 4px; font-size: 13px; }
  .status.ok { color: var(--ok); }
  .status.warn { color: var(--warn); }
  .status.error { color: var(--err); }
  .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
  .btn {
    border: 1px solid var(--line);
    background: #21262d;
    color: var(--text);
    padding: 11px 18px;
    border-radius: 11px;
    font: inherit; font-size: 14px;
    cursor: pointer;
    transition: 0.15s ease;
  }
  .btn:hover { border-color: #36486f; transform: translateY(-1px); }
  .btn:active { transform: none; }
  .btn.primary {
    background: linear-gradient(135deg, #1f6feb, #388bfd);
    color: #fff; border-color: transparent; font-weight: 700;
  }
  .btn.ghost { background: transparent; color: var(--muted); }
  .note { margin: 0 0 16px; color: var(--muted); font-size: 13px; }
  .note code {
    background: rgba(121, 192, 255, 0.12); color: var(--accent);
    padding: 2px 6px; border-radius: 6px; font-size: 12px;
  }
  .panes { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .pane { display: flex; flex-direction: column; }
  #history-empty { color: #6e7681; font-size: 14px; }
  .history {
    list-style: none; margin: 0 0 6px; padding: 0;
    max-height: 380px; overflow: auto;
    border: 1px solid var(--line); border-radius: 12px;
  }
  .history:empty { display: none; }
  .history li {
    padding: 10px 14px; font-size: 13px;
    border-bottom: 1px solid #21262d;
    color: #c9d1d9;
  }
  .history li:last-child { border-bottom: 0; }
  .history li:nth-child(odd) { background: rgba(13, 17, 23, 0.5); }
  .foot {
    margin-top: 22px; padding-top: 14px;
    border-top: 1px solid var(--line);
    color: #6e7681; font-size: 12px;
  }
  @media (max-width: 640px) {
    .app { padding: 20px; border-radius: 16px; }
    .panes { grid-template-columns: 1fr; }
    .head { flex-direction: column; }
    h1 { font-size: 24px; }
  }
</style>
</head>
<body>
<main class="app">
  <header class="head">
    <div>
      <h1>DEC <span>↔</span> HEX</h1>
      <p class="sub">Перевод целых чисел · <span id="server-addr" class="mono"></span></p>
    </div>
    <span class="badge"><i></i> localhost</span>
  </header>

  <nav class="tabs" role="tablist">
    <button class="tab active" data-tab="single" type="button">Одно число</button>
    <button class="tab" data-tab="batch" type="button">Пакетный перевод</button>
    <button class="tab" data-tab="history" type="button">История</button>
  </nav>

  <section class="panel active" id="single">
    <div class="segmented" id="single-direction">
      <button type="button" class="seg active" data-dir="dec">DEC → HEX</button>
      <button type="button" class="seg" data-dir="hex">HEX → DEC</button>
    </div>
    <label class="field-label" for="single-input">Введите число</label>
    <input id="single-input" class="mono input big" autocomplete="off" spellcheck="false"
           placeholder="Например: 255 или -42">
    <div class="options">
      <label class="check"><input type="checkbox" id="opt-upper" checked><span>A–F заглавные</span></label>
      <label class="check"><input type="checkbox" id="opt-prefix"><span>Префикс 0x</span></label>
      <span class="hint">Enter — сохранить в историю</span>
    </div>
    <div class="result-box">
      <span class="result-label">Результат</span>
      <div id="single-result" class="result mono empty">—</div>
    </div>
    <div id="single-status" class="status"></div>
    <div class="actions">
      <button type="button" class="btn primary" id="btn-copy">Копировать</button>
      <button type="button" class="btn" id="btn-save">В историю</button>
      <button type="button" class="btn ghost" id="btn-clear">Очистить</button>
    </div>
  </section>

  <section class="panel" id="batch">
    <p class="note">По одному числу в строке. Всё после <code>#</code> — комментарий.
      <span class="hint">Ctrl+Enter — преобразовать</span></p>
    <div class="segmented" id="batch-direction">
      <button type="button" class="seg active" data-dir="dec">DEC → HEX</button>
      <button type="button" class="seg" data-dir="hex">HEX → DEC</button>
    </div>
    <div class="panes">
      <div class="pane">
        <span class="pane-label">Вход</span>
        <textarea id="batch-input" class="mono" spellcheck="false"
                  placeholder="255&#10;-42&#10;0x1F  # комментарий&#10;FF"></textarea>
      </div>
      <div class="pane">
        <span class="pane-label">Результат</span>
        <textarea id="batch-output" class="mono" readonly
                  placeholder="Здесь появится результат"></textarea>
      </div>
    </div>
    <div id="batch-status" class="status"></div>
    <div class="actions">
      <button type="button" class="btn primary" id="btn-convert-batch">Преобразовать</button>
      <button type="button" class="btn" id="btn-download">Скачать .txt</button>
    </div>
  </section>

  <section class="panel" id="history">
    <p class="note">Хранится в памяти сервера: последние 200 записей, сбрасывается при остановке.</p>
    <p id="history-empty">Пока пусто — переведите число и нажмите «В историю».</p>
    <ul id="history-list" class="history mono"></ul>
    <div class="actions">
      <button type="button" class="btn ghost" id="btn-clear-history">Очистить историю</button>
    </div>
  </section>

  <footer class="foot">Только стандартная библиотека Python · сервер слушает 127.0.0.1</footer>
</main>

<script>
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);

  const singleDir = $('single-direction');
  const singleInput = $('single-input');
  const singleStatus = $('single-status');
  const batchDir = $('batch-direction');
  const batchInput = $('batch-input');
  const batchOutput = $('batch-output');
  const batchStatus = $('batch-status');

  const placeholders = {
    dec: 'Например: 255 или -42',
    hex: 'Например: FF, 0xFF или -2A'
  };

  let singleToken = 0;

  async function api(path, payload) {
    const options = payload === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    };
    const response = await fetch(path, options);
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  }

  function setStatus(element, text, kind) {
    element.textContent = text || '';
    element.className = 'status' + (text ? ' ' + (kind || 'error') : '');
  }

  function setResult(text) {
    const element = $('single-result');
    element.textContent = text;
    element.classList.toggle('empty', text === '—');
  }

  function direction(group) {
    const active = group.querySelector('.seg.active');
    return active ? active.dataset.dir : 'dec';
  }

  function wireSegmented(group, onChange) {
    group.addEventListener('click', (event) => {
      const button = event.target.closest('.seg');
      if (!button || button.classList.contains('active')) return;
      group.querySelectorAll('.seg').forEach((item) => {
        item.classList.toggle('active', item === button);
      });
      onChange(button.dataset.dir);
    });
  }

  async function convertSingle(save) {
    const value = singleInput.value.trim();
    const token = ++singleToken;
    if (!value) {
      setResult('—');
      setStatus(singleStatus, '');
      return;
    }
    try {
      const data = await api('/api/convert', {
        value,
        direction: direction(singleDir),
        uppercase: $('opt-upper').checked,
        prefix: $('opt-prefix').checked,
        save: Boolean(save)
      });
      if (token !== singleToken) return;
      if (!data.ok) {
        setResult('—');
        setStatus(singleStatus, data.error, 'error');
        return;
      }
      setResult(data.result);
      setStatus(singleStatus, save ? 'Сохранено в историю' : '', save ? 'ok' : '');
      if (save) refreshHistory();
    } catch (error) {
      if (token !== singleToken) return;
      setStatus(singleStatus, 'Нет связи с сервером. Он ещё запущен?', 'error');
    }
  }

  async function copyResult() {
    const text = $('single-result').textContent;
    if (!text || text === '—') return;
    try {
      await navigator.clipboard.writeText(text);
    } catch (error) {
      const area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      area.remove();
    }
    setStatus(singleStatus, 'Скопировано в буфер обмена', 'ok');
  }

  function clearSingle() {
    singleInput.value = '';
    setResult('—');
    setStatus(singleStatus, '');
    singleInput.focus();
  }

  async function convertBatch() {
    const text = batchInput.value;
    if (!text.trim()) {
      setStatus(batchStatus, 'Введите хотя бы одно число', 'error');
      return;
    }
    try {
      const data = await api('/api/batch', {
        text,
        direction: direction(batchDir),
        uppercase: $('opt-upper').checked,
        prefix: $('opt-prefix').checked
      });
      if (!data.ok) {
        setStatus(batchStatus, data.error, 'error');
        return;
      }
      batchOutput.value = data.text;
      if (!data.text) {
        setStatus(batchStatus, 'Нет чисел для перевода — только пустые строки и комментарии', 'warn');
        return;
      }
      const parts = ['переведено: ' + data.converted];
      if (data.errors) parts.push('ошибок: ' + data.errors);
      setStatus(batchStatus, parts.join(' · '), data.errors ? 'warn' : 'ok');
      refreshHistory();
    } catch (error) {
      setStatus(batchStatus, 'Нет связи с сервером. Он ещё запущен?', 'error');
    }
  }

  function downloadBatch() {
    if (!batchOutput.value.trim()) {
      setStatus(batchStatus, 'Сначала выполните пакетное преобразование', 'error');
      return;
    }
    const blob = new Blob([batchOutput.value + '\n'], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'dec_hex_result.txt';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function refreshHistory() {
    try {
      const data = await api('/api/history');
      const list = $('history-list');
      list.replaceChildren();
      $('history-empty').hidden = data.items.length > 0;
      data.items.forEach((item) => {
        const row = document.createElement('li');
        row.textContent = item;
        list.appendChild(row);
      });
    } catch (error) {
      /* сервер недоступен — просто не обновляем список */
    }
  }

  async function clearHistory() {
    try {
      await api('/api/history/clear', {});
      refreshHistory();
    } catch (error) {
      setStatus(batchStatus, 'Нет связи с сервером', 'error');
    }
  }

  function showTab(name) {
    document.querySelectorAll('.tab').forEach((tab) => {
      tab.classList.toggle('active', tab.dataset.tab === name);
    });
    document.querySelectorAll('.panel').forEach((panel) => {
      panel.classList.toggle('active', panel.id === name);
    });
    if (name === 'single') singleInput.focus();
    if (name === 'history') refreshHistory();
  }

  document.querySelectorAll('.tab').forEach((tab) => {
    tab.addEventListener('click', () => showTab(tab.dataset.tab));
  });

  wireSegmented(singleDir, (dir) => {
    singleInput.placeholder = placeholders[dir];
    convertSingle(false);
  });

  wireSegmented(batchDir, (dir) => {
    batchInput.placeholder = placeholders[dir];
  });

  singleInput.addEventListener('input', () => convertSingle(false));
  singleInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      convertSingle(true);
    }
  });
  $('opt-upper').addEventListener('change', () => convertSingle(false));
  $('opt-prefix').addEventListener('change', () => convertSingle(false));
  $('btn-copy').addEventListener('click', copyResult);
  $('btn-save').addEventListener('click', () => convertSingle(true));
  $('btn-clear').addEventListener('click', clearSingle);

  batchInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      convertBatch();
    }
  });
  $('btn-convert-batch').addEventListener('click', convertBatch);
  $('btn-download').addEventListener('click', downloadBatch);
  $('btn-clear-history').addEventListener('click', clearHistory);

  $('server-addr').textContent = location.host;
  setInterval(() => { try { fetch('/api/heartbeat'); } catch(e) {} }, 3000);
  refreshHistory();
})();
</script>
</body>
</html>
"""


# heartbeat: вкладка стучится каждые 3 сек; нет стука 15 сек — выключаемся
_LAST_BEAT = [time.monotonic()]


def _hide_console() -> None:
    """На Windows прячет консольное окно — утилита живёт в браузере."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


# --------------------------------------------------------------------------- #
#  HTTP-сервер
# --------------------------------------------------------------------------- #
class AppHandler(BaseHTTPRequestHandler):
    server_version = "DecHexConvert/2.0"

    # --- GET ------------------------------------------------------------- #
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, PAGE, "text/html")
        elif path == "/api/history":
            self._json({"items": HISTORY.snapshot()})
        elif path == "/api/heartbeat":
            _LAST_BEAT[0] = time.monotonic()
            self._json({"ok": True})
        elif path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
        else:
            self._json({"ok": False, "error": "Не найдено"}, HTTPStatus.NOT_FOUND)

    # --- POST ------------------------------------------------------------ #
    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/convert":
            self._handle_convert()
        elif path == "/api/batch":
            self._handle_batch()
        elif path == "/api/history/clear":
            HISTORY.clear()
            self._json({"ok": True, "items": []})
        else:
            self._json({"ok": False, "error": "Не найдено"}, HTTPStatus.NOT_FOUND)

    def _handle_convert(self) -> None:
        payload = self._read_json()
        value = str(payload.get("value") or "").strip()
        if not value:
            self._json({"ok": False, "error": "Введите число"})
            return
        try:
            result = convert_one(
                value,
                str(payload.get("direction") or "dec"),
                uppercase=bool(payload.get("uppercase", True)),
                prefix=bool(payload.get("prefix", False)),
            )
        except ValueError as exc:
            self._json({"ok": False, "error": str(exc)})
            return
        if payload.get("save"):
            HISTORY.add(f"{value}  →  {result}")
        self._json({"ok": True, "result": result})

    def _handle_batch(self) -> None:
        payload = self._read_json()
        text = str(payload.get("text") or "")
        if not text.strip():
            self._json({"ok": False, "error": "Введите хотя бы одно число"})
            return
        lines: list[str] = []
        converted = 0
        errors = 0
        for entry in convert_batch(
            text,
            str(payload.get("direction") or "dec"),
            uppercase=bool(payload.get("uppercase", True)),
            prefix=bool(payload.get("prefix", False)),
        ):
            if entry["error"]:
                errors += 1
                lines.append(f"ОШИБКА [строка {entry['line']}]: {entry['error']}")
            else:
                converted += 1
                lines.append(entry["result"])
                HISTORY.add(f"{entry['source']}  →  {entry['result']}")
        self._json({
            "ok": True,
            "text": "\n".join(lines),
            "converted": converted,
            "errors": errors,
        })

    # --- вспомогательное -------------------------------------------------- #
    def _read_json(self) -> dict:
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

    def _json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False), "application/json")

    def _send(self, status: HTTPStatus, body: str, content_type: str) -> None:
        data = body.encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass  # браузер закрыл соединение — не страшно

    def log_message(self, format: str, *args) -> None:
        pass  # свой лог не нужен, чтобы не засорять консоль


# --------------------------------------------------------------------------- #
#  Запуск
# --------------------------------------------------------------------------- #
def serve(host: str, port: int, open_browser: bool) -> None:
    _hide_console()
    server = None
    reason = None
    for candidate in range(port, port + 25):
        try:
            server = ThreadingHTTPServer((host, candidate), AppHandler)
        except OSError as exc:
            reason = exc
            continue
        port = candidate
        break
    if server is None:
        raise SystemExit(f"Не удалось занять порт {port}: {reason}")

    display_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    url = f"http://{display_host}:{port}/"
    print("DEC ↔ HEX Converter — локальный сервер", flush=True)
    print(f"  адрес:     {url}", flush=True)
    print("  остановка: Ctrl+C", flush=True)

    try:
        if open_browser:
            threading.Timer(0.4, webbrowser.open, args=(url,)).start()

        def _watchdog() -> None:
            while True:
                time.sleep(3)
                if time.monotonic() - _LAST_BEAT[0] > 15:
                    os._exit(0)

        threading.Thread(target=_watchdog, daemon=True).start()
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nСервер остановлен.", flush=True)
    finally:
        server.server_close()


def _use_utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def main() -> None:
    _use_utf8_console()
    parser = argparse.ArgumentParser(
        description="Конвертер целых чисел DEC ↔ HEX с веб-интерфейсом на localhost",
    )
    parser.add_argument("value", nargs="?", help="число для быстрого перевода в консоли")
    parser.add_argument("--to-dec", action="store_true", help="интерпретировать значение как HEX")
    parser.add_argument("--prefix", action="store_true", help="добавлять 0x при переводе в HEX")
    parser.add_argument("--host", default=HOST,
                        help=f"адрес прослушивания (по умолчанию {HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"порт (по умолчанию {DEFAULT_PORT})")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер автоматически")
    args = parser.parse_args()

    if args.value is not None:
        try:
            print(convert_one(args.value, "hex" if args.to_dec else "dec",
                              prefix=args.prefix))
        except ValueError as exc:
            parser.error(str(exc))
        return

    serve(args.host, args.port, not args.no_browser)


if __name__ == "__main__":
    main()
