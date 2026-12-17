#!/bin/sh
cd "$(dirname "$0")" || exit 1
PY="${SCIENTIFIC_FIGURE_PYTHON:-.venv/bin/python}"
if [ ! -x "$PY" ]; then PY=python3; fi
"$PY" studio.py || { echo "Startup failed. Check Python and the port in README. Press Enter to close. / 启动失败，请检查 README 中的环境与端口说明。按回车退出"; read -r answer; }
