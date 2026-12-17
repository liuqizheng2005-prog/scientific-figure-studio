#!/bin/sh
# Finder starts a shell in the user's home directory.
cd -P "$(dirname "$0")" || exit 1
pause_error() {
  printf '\nPress Enter to close. / 按回车键关闭。'
  if [ -t 0 ]; then read -r answer; fi
  exit 1
}
if [ ! -f Program/launch.py ]; then
  echo "Extract the complete ZIP. Keep all files together. / 请先完整解压 ZIP，不要单独移动启动文件。"
  pause_error
fi
echo "Checking Python… / 正在检查 Python 环境……"
found=no
for py in /Library/Frameworks/Python.framework/Versions/3.14/bin/python3 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3 python python3.14 python3.13 python3.12 python3.11; do
  exe="$(command -v "$py" 2>/dev/null)" || continue
  [ -x "$exe" ] || continue
  if [ "$exe" = /usr/bin/python3 ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then continue; fi
  found=yes
  if "$exe" -I -B -X utf8 -c 'import sys,venv,ensurepip; sys.exit(not (sys.implementation.name=="cpython" and sys.maxsize>2**32 and (3,11)<=sys.version_info[:2]<=(3,14)))' >/dev/null 2>&1; then
    "$exe" -I -B -X utf8 Program/launch.py
    result=$?
    if [ "$result" -eq 0 ] || [ "$result" -eq 130 ]; then exit 0; fi
    pause_error
  fi
done
if [ "$found" = yes ]; then echo "Incompatible or incomplete Python installation. / 现有 Python 版本不兼容或安装不完整。"; else echo "Python was not found. / 未找到 Python。"; fi
echo "Install standard 64-bit Python 3.11–3.14, then double-click again. / 请安装 64 位 Python 3.11 至 3.14 的标准版，然后重新双击。"
echo "Download / 官方下载 https://www.python.org/downloads/macos/"
pause_error
