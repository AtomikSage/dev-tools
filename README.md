# Dev Tools

A single-window launcher for the developer utility set: Regex Tester, HTTP Tester, JSON Toolkit, Diff Viewer, Hash Tool, DEC/HEX Converter, Timestamp Converter, JWT Decoder, Color Converter — all in one window.

## Run
`Запуск.bat` or double-click `dev_tools.py` — a web interface will open on http://localhost:5056.

## Features
- launches and manages all tools (Regex Tester, HTTP Tester, JSON Toolkit, Diff Viewer, Hash Tool, DEC/HEX, Timestamp, JWT Decoder, Color Converter) from one interface;
- **Timestamp Converter** — epoch ↔ date both ways, live clock, batch mode;
- **JWT Decoder** — header/payload breakdown, iat/exp/nbf as human dates, expiry status (signature not verified);
- **Color Converter** — HEX ↔ RGB ↔ HSL with live preview, shades and complementary color;
- dark-themed web interface, everything runs locally (127.0.0.1);
- no third-party dependencies — Python standard library only;
- **auto-shutdown**: close the tab — the launcher and tools exit after ~15 seconds (heartbeat).

---

# Dev Tools

Лаунчер набора утилит: Regex Tester, HTTP Tester, JSON Toolkit, Diff Viewer, Hash Tool, DEC/HEX, Timestamp, JWT Decoder, Color Converter — всё в одном окне.

## Запуск
`Запуск.bat` или двойной клик по `dev_tools.py` — откроется веб-интерфейс на http://localhost:5056.

## Особенности
- запускает и управляет всеми утилитами (Regex Tester, HTTP Tester, JSON Toolkit, Diff Viewer, Hash Tool, DEC/HEX, Timestamp, JWT Decoder, Color Converter) из одного интерфейса;
- **Timestamp** — epoch ↔ дата в обе стороны, живые часы, пакетный режим;
- **JWT Decoder** — разбор header/payload, iat/exp/nbf человеческими датами, статус срока (подпись не проверяется);
- **Color Converter** — HEX ↔ RGB ↔ HSL с живым предпросмотром, оттенки и комплементарный цвет;
- веб-интерфейс в тёмном стиле, всё локально (127.0.0.1);
- без сторонних зависимостей — только стандартная библиотека Python;
- **автовыключение**: закрыли вкладку — лаунчер и утилиты завершаются сами (heartbeat, ~15 сек).
