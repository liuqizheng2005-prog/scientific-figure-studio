"""Lab Edition bootstrap. Only the project interpreter may install packages."""
import contextlib
import datetime as dt
import http.client
import json
import locale
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

APP = Path(__file__).resolve().parent
ROOT = APP.parent
ENV = ROOT / ".venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQ = APP / "requirements.txt"
STATE = ROOT / ".studio"
LOG = STATE / "startup.log"
PORT = STATE / "port"
HOST = "127.0.0.1"
FLAGS = ["-I", "-B", "-X", "utf8"]
REPAIR = 42


def message(zh, en):
    language = (locale.getlocale()[0] if os.name == "nt" else
                os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG"))
    return zh if (language or "").lower().startswith(("zh", "chinese")) else en


def say(line):
    print(line, flush=True)


def log(message):
    with LOG.open("a", encoding="utf-8") as out:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), message, file=out)


def run(cmd, **kwargs):
    with LOG.open("ab") as out:
        return subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, **kwargs).returncode


def ready(port):
    # Do not follow redirects or use system proxies for the local health check.
    conn = http.client.HTTPConnection(HOST, port, timeout=.6)
    try:
        conn.request("GET", "/settings")
        response = conn.getresponse()
        if response.status != 200 or response.getheader("X-Studio-Lab") != "0.1.4":
            return False
        settings = json.loads(response.read(65536))
        return settings.get("version") == "0.1.4" and "dark-premium" in settings["styles"]
    except (OSError, http.client.HTTPException, ValueError, AttributeError, KeyError, TypeError):
        return False
    finally:
        conn.close()


def open_page(port):
    url = f"http://{HOST}:{port}/"
    say(message("本机地址  ", "Local address  ") + url)
    try:
        if webbrowser.open(url, new=2):
            say(message("启动成功，已请求默认浏览器打开页面。", "Studio is ready. Opening your default browser."))
            return
    except Exception:
        log(traceback.format_exc())
    say(message("服务已就绪。请复制上面的网址到浏览器。", "Studio is ready. Paste the address above into your browser."))


def previous():
    try:
        port = int(PORT.read_text(encoding="ascii"))
        if 8765 <= port <= 65535 and ready(port):
            say(message("工作室已在运行，正在打开已有页面。", "Studio is already running. Opening the existing page."))
            open_page(port)
            return True
    except (OSError, ValueError):
        pass
    return False


def lock_startup(lock):
    # OS releases this advisory lock on exit, including after an interrupted setup.
    if os.name == "nt":
        import msvcrt
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def create():
    if ENV.exists():
        backup = ROOT / (".venv-backup-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        ENV.rename(backup)
        say(message("独立环境损坏或已移动。旧环境已保留，正在重新配置。", "The isolated environment is damaged or has moved. Backing it up and rebuilding it."))
        log("Preserved " + backup.name)
    say(message("正在创建独立运行环境……", "Creating an isolated Python environment…"))
    if run([sys.executable, *FLAGS, "-m", "venv", str(ENV)]):
        raise RuntimeError(message("无法创建环境。请检查文件夹写入权限、可用空间和 Python 安装。", "Could not create the environment. Check write access, free space and Python installation."))


def bootstrap():
    STATE.mkdir(exist_ok=True)
    with (STATE / "startup.lock").open("a+b") as lock:
        try:
            lock_startup(lock)
        except OSError:
            if not previous():
                say(message("另一个启动窗口正在配置环境。请保留第一个窗口，稍后再试。", "Another window is setting up Studio. Keep that window open and try again shortly."))
            return 0
        if previous():
            return 0
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.replace(STATE / "previous.log")
        log("Lab Edition 0.1.4 | launcher " + sys.version.split()[0])
        if not REQ.is_file() or not (APP / "studio.py").is_file():
            raise RuntimeError(message("程序文件不完整，请重新解压整个 ZIP。", "Program files are missing. Extract the complete ZIP again."))
        if ENV.is_symlink() or getattr(ENV, "is_junction", lambda: False)():
            raise RuntimeError(message("请重新解压至空文件夹，.venv 不能是快捷链接。", "Extract the ZIP into an empty folder. The .venv folder must not be a link."))
        if not PY.is_file() or not (ENV / "pyvenv.cfg").is_file():
            create()
        for attempt in range(2):
            # A copied or half-built interpreter can fail before it can run Python code.
            try:
                status = run([str(PY), *FLAGS, "-c",
                             "import sys,pip; assert (3,11)<=sys.version_info[:2]<=(3,14) "
                             "and sys.maxsize>2**32 and sys.prefix!=sys.base_prefix"])
            except OSError as exc:
                log(str(exc))
                status = 1
            if status == 0:
                code = subprocess.call([str(PY), *FLAGS, str(APP / "launch.py"), "--local"])
                if code != REPAIR:
                    return code
            if attempt:
                raise RuntimeError(message("独立环境无法加载，请检查 Python 安装和磁盘空间。", "Cannot load the isolated environment. Check Python and free disk space."))
            create()


def packages_ok():
    # Check the live manifest on every launch, without querying an index.
    from importlib.metadata import version, PackageNotFoundError
    try:
        from packaging.requirements import Requirement
        for line in REQ.read_text(encoding="utf-8-sig").splitlines():
            line = line.partition("#")[0].strip()
            if not line:
                continue
            req = Requirement(line)
            if req.marker and not req.marker.evaluate():
                continue
            if not req.specifier.contains(version(req.name)):
                return False
        return True
    except (ImportError, PackageNotFoundError, OSError):
        return False


def install():
    say(message("正在安装必要依赖，首次下载需要联网，可能需要几分钟。请保留本窗口……", "Installing required packages. The first download needs internet access and may take a few minutes. Keep this window open…"))
    log("Installing required wheels")
    pip = [str(PY), *FLAGS, "-m", "pip", "--isolated", "--require-virtualenv", "--disable-pip-version-check", "--no-input"]
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull)
    code = run(pip + ["install", "--only-binary=:all:", "--retries", "2", "--timeout", "30",
                      "--quiet", "-r", str(REQ)], env=env)
    if code:
        detail = LOG.read_bytes()[-6000:].lower()
        if any(k in detail for k in (b"connection", b"proxyerror", b"ssl", b"retries", b"timeout", b"network", b"retrying")):
            raise RuntimeError(message("下载失败。请检查网络、代理和证书，确认可以访问 PyPI 后再次双击。", "Download failed. Check your network, proxy and certificates. Confirm access to PyPI and try again."))
        raise RuntimeError(message("依赖安装失败。请检查磁盘空间、系统和 Python 版本，参见使用说明。", "Installation failed. Check disk space, OS and Python compatibility. See User_Guide.html."))
    if run(pip + ["check"], env=env) or not packages_ok():
        raise RuntimeError(message("依赖校验失败，请查看本地启动日志。", "Package verification failed. See the local startup log."))
    say(message("必要依赖已安装并通过检查。", "Required packages installed and verified."))


def serve(studio):
    class Handler(studio.Local):
        def end_headers(self):
            self.send_header("X-Studio-Lab", studio.VERSION)
            super().end_headers()

    # Bind first, so another application cannot claim the checked port.
    for candidate in (8765, 8766, 8767, 0):
        try:
            server = studio.ThreadingHTTPServer((HOST, candidate), Handler)
            break
        except OSError:
            if not candidate:
                raise
            if ready(candidate):
                say(message("工作室已在运行。", "Studio is already running."))
                open_page(candidate)
                return 0
    with server:
        port = server.server_port
        if port != 8765:
            say(message(f"端口 8765 已占用，已改用本机端口 {port}。", f"Port 8765 is busy. Using local port {port}."))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            if not ready(port):
                raise RuntimeError(message("浏览器无法访问本机服务，请检查本机网络权限。", "The browser cannot reach Studio. Check local network permissions."))
            PORT.write_text(str(port), encoding="ascii")
            say(message("请保留本窗口。结束时先保存项目，再回到这里按 Ctrl+C。", "Keep this window open. Save your work before pressing Ctrl+C here to stop Studio."))
            open_page(port)
            while thread.is_alive():
                thread.join(.5)
        finally:
            server.shutdown()
            PORT.unlink(missing_ok=True)
    return 0


def local():
    try:
        cfg = (ENV / "pyvenv.cfg").read_text(encoding="utf-8").lower().replace(" ", "")
    except (OSError, UnicodeError):
        return REPAIR
    if (Path(sys.prefix) != ENV or sys.prefix == sys.base_prefix or ENV.is_symlink()
            or "include-system-site-packages=false" not in cfg):
        return REPAIR
    os.environ["MPLCONFIGDIR"] = str(STATE / "matplotlib")
    os.environ["MPLBACKEND"] = "Agg"
    say(message(f"正在检查独立环境 · Python {sys.version.split()[0]}……", f"Checking the isolated environment · Python {sys.version.split()[0]}…"))
    if not packages_ok():
        install()
    say(message("正在启动 Scientific Figure Studio……", "Starting Scientific Figure Studio…"))
    sys.path.insert(0, str(APP))
    try:
        with LOG.open("a", encoding="utf-8") as out, contextlib.redirect_stderr(out):
            import studio
            from scientific_figure import alignment, localize, marker
    except (ImportError, OSError, ValueError):
        log(traceback.format_exc())
        return REPAIR
    with LOG.open("a", encoding="utf-8") as out, contextlib.redirect_stderr(out):
        return serve(studio)


if __name__ == "__main__":
    try:
        sys.exit(local() if sys.argv[1:] == ["--local"] else bootstrap())
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as exc:
        if isinstance(exc, PermissionError):
            say(message("没有写入权限。请完整解压至自己的文稿或桌面文件夹。", "Access denied. Extract the complete ZIP to a writable folder under Documents or Desktop."))
        elif isinstance(exc, RuntimeError):
            say(str(exc))
        else:
            say(message("启动失败。请确认已经完整解压，并查看使用说明。", "Startup failed. Check that you extracted the complete ZIP and see User_Guide.html."))
        try:
            log(traceback.format_exc())
            say(message("详细日志  ", "Detailed log  ") + str(LOG))
        except OSError:
            pass
        sys.exit(1)
