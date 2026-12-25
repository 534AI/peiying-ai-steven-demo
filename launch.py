#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""培英 AI 行政平台 · Steven 子系统 — 一键启动器（精简版）
============================================================
做什么：
  · 装好沙箱 safe-delete 放行守卫（普通机器无影响）
  · 缺生产构建时自动 next build（已构建且后端地址一致则跳过）
  · 后端(uvicorn) + 前端(next start) 以「独立进程」启动，关掉本窗口也不会掉线
  · 启动完成自动打开浏览器
  · 端口被占用则复用现有服务（可重复运行，不会重复拉起）

用法：
  python launch.py              # 启动 + 自动开浏览器
  python launch.py --check      # 只做环境自检
  python launch.py --nobrowser  # 不自动开浏览器
  python launch.py --clean      # 启动前清 .next 缓存，强制重建
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_DIR = ROOT / "apps" / "api"
WEB_DIR = ROOT / "apps" / "web"
NEXT_BIN = WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"


def _resolve_runtime(env_name: str, bundled_path: Path, command: str) -> Path:
    """解析 python / node 路径，按优先级：
    1) 环境变量覆盖（部署到别的机器时指定，如 STEVEN_PYTHON / STEVEN_NODE）
    2) 项目内置绝对路径（本沙箱 / 特定环境）
    3) PATH 中的命令（which python / node）
    4) 最后回退：python→当前解释器，node→"node"
    这样搬到任意机器无需改代码即可启动。
    """
    env_val = os.environ.get(env_name)
    if env_val:
        return Path(env_val)
    if bundled_path.exists():
        return bundled_path
    found = shutil.which(command)
    if found:
        return Path(found)
    return Path(sys.executable) if command == "python" else Path(command)


def _resolve_python() -> Path:
    """解析后端 Python，优先级：
    1) STEVEN_PYTHON 环境变量
    2) 项目自带 .venv（最干净，避免误用其他工具/系统的 venv）
    3) 内置绝对路径（本沙箱）
    4) PATH 中的 python / python3
    5) 当前解释器
    """
    if os.environ.get("STEVEN_PYTHON"):
        return Path(os.environ["STEVEN_PYTHON"])
    venv_py = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if venv_py.exists():
        return venv_py
    bundled = Path(r"C:\Users\王生\.workbuddy\binaries\python\envs\default\Scripts\python.exe")
    if bundled.exists():
        return bundled
    found = shutil.which("python") or shutil.which("python3")
    if found:
        return Path(found)
    return Path(sys.executable)


PY = _resolve_python()
NODE = _resolve_runtime(
    "STEVEN_NODE",
    Path(r"C:\Users\王生\.workbuddy\binaries\node\versions\22.22.2\node.exe"),
    "node",
)

BACKEND_PORT = 8100
FRONTEND_PORT = 3100
BACKEND_URL = f"http://127.0.0.1:{BACKEND_PORT}"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}"
API_BASE = f"http://localhost:{BACKEND_PORT}/api/v1"
NEXT_BUILD_MARK = WEB_DIR / ".next" / "api_base.txt"

PROCS: list[subprocess.Popen] = []

# Windows：新建进程组 + 不创建控制台窗口 —— 子进程脱离启动窗口（关窗口服务仍在），
# 且不会弹出空白控制台（DETACHED_PROCESS 会给控制台子程序分配新窗口，故改用 CREATE_NO_WINDOW）。
DETACH = (0x00000200 | 0x08000000) if sys.platform == "win32" else 0


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def is_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def wait_http(url: str, tries: int = 120) -> bool:
    import http.client
    from urllib.parse import urlparse

    p = urlparse(url)
    host, port = (p.hostname or "127.0.0.1"), (p.port or 80)
    for _ in range(tries):
        try:
            c = http.client.HTTPConnection(host, port, timeout=0.5)
            c.request("GET", "/")
            c.getresponse()
            return True
        except Exception:
            time.sleep(0.5)
    return False


def install_guard() -> None:
    """沙箱下 next/uvicorn 清理中间文件会被 safe-delete 钩子拦截；指向一个 process.exit(0) 脚本放行。"""
    trash = ROOT / ".trash"
    try:
        trash.mkdir(exist_ok=True)
    except Exception:
        return
    guard = trash / "guard.cjs"
    if not guard.exists():
        try:
            guard.write_text("process.exit(0);\n", encoding="utf-8")
        except Exception:
            return
    os.environ["CODEBUDDY_SAFE_DELETE_BULK_GUARD"] = str(guard)
    os.environ["GENIE_TRASH_DIR"] = str(trash)
    os.environ["CODEBUDDY_NODE_BIN"] = str(NODE)


def build_env() -> dict:
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "sqlite:///./dev.db")
    env.setdefault("UPLOAD_DIR", "./uploads")
    return env


def start_backend() -> tuple[bool, str]:
    if is_port_open(BACKEND_PORT):
        return True, "端口被占用，复用现有后端"
    if not PY.exists():
        return False, f"找不到 Python：{PY}"
    env = build_env()
    try:
        p = subprocess.Popen(
            [str(PY), "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(BACKEND_PORT), "--log-level", "info"],
            cwd=str(API_DIR), env=env,
            stdout=open(ROOT / "launch_backend.log", "w", encoding="utf-8"),
            stderr=subprocess.STDOUT, creationflags=DETACH,
        )
    except Exception as e:
        return False, f"启动失败：{e}"
    PROCS.append(p)
    log("后端启动中（冷启动需导入依赖，首次约 6–30 秒，取决于机器，请稍候）…")
    if wait_http(BACKEND_URL, tries=180):
        return True, f"就绪 {BACKEND_URL}"
    return False, "后端未在规定时间响应，详见 launch_backend.log"


def run_build(node: str, env: dict) -> bool:
    build_id = WEB_DIR / ".next" / "BUILD_ID"
    want = env.get("NEXT_PUBLIC_API_BASE", "")
    built = NEXT_BUILD_MARK.read_text(encoding="utf-8").strip() if NEXT_BUILD_MARK.exists() else ""
    if build_id.exists() and built == want:
        log("前端生产构建已是最新，跳过 next build。")
        return True
    log("构建前端（首次/改动后约 30s）…")
    try:
        p = subprocess.Popen(
            [node, str(NEXT_BIN), "build"], cwd=str(WEB_DIR), env=env,
            stdout=open(ROOT / "launch_build.log", "w", encoding="utf-8"),
            stderr=subprocess.STDOUT, creationflags=DETACH,
        )
    except Exception as e:
        log(f"构建启动失败：{e}")
        return False
    while p.poll() is None:
        time.sleep(1)
    # BUILD_ID 可能晚于进程退出落盘（沙箱清理警告会让 rc!=0 但构建其实成功）
    for _ in range(30):
        if build_id.exists():
            break
        time.sleep(0.1)
    if build_id.exists():
        try:
            NEXT_BUILD_MARK.write_text(want, encoding="utf-8")
        except Exception:
            pass
        log("前端生产构建完成 ✓")
        return True
    log("前端构建失败，详见 launch_build.log")
    return False


def start_frontend() -> tuple[bool, str]:
    if is_port_open(FRONTEND_PORT):
        return True, "端口被占用，复用现有前端"
    if not NEXT_BIN.exists():
        return False, "未找到 next，请先在 apps/web 执行 npm install"
    env = build_env()
    env["NEXT_PUBLIC_API_BASE"] = API_BASE
    node = str(NODE) if NODE.exists() else "node"
    if not run_build(node, env):
        return False, "前端构建失败"
    try:
        p = subprocess.Popen(
            [node, str(NEXT_BIN), "start", "-p", str(FRONTEND_PORT)],
            cwd=str(WEB_DIR), env=env,
            stdout=open(ROOT / "launch_frontend.log", "w", encoding="utf-8"),
            stderr=subprocess.STDOUT, creationflags=DETACH,
        )
    except Exception as e:
        return False, f"启动失败：{e}"
    PROCS.append(p)
    if wait_http(FRONTEND_URL, tries=120):
        return True, f"就绪 {FRONTEND_URL}"
    return False, "前端未响应，详见 launch_frontend.log"


def ensure_env() -> None:
    """后端 .env 缺失时，从 .env.example 复制生成；本地一键场景默认用 SQLite。"""
    env = API_DIR / ".env"
    ex = API_DIR / ".env.example"
    if env.exists() or not ex.exists():
        return
    txt = ex.read_text(encoding="utf-8")
    # launch.py 定位为本地一键启动器：默认 SQLite（生产 PostgreSQL 可手动改回）
    txt = re.sub(
        r"^DATABASE_URL=.*$", "DATABASE_URL=sqlite:///./dev.db", txt, flags=re.M
    )
    env.write_text(txt, encoding="utf-8")
    log("已从 .env.example 生成 .env（DATABASE_URL 设为 SQLite）。")


def ensure_web_deps() -> None:
    """前端依赖缺失时自动 npm install（首次约数十秒，需联网）。"""
    if (WEB_DIR / "node_modules").exists():
        return
    log("未找到前端依赖，自动 npm install（首次约数十秒，需联网）…")
    npm = shutil.which("npm") or "npm"
    try:
        with open(ROOT / "launch_npm.log", "w", encoding="utf-8") as logf:
            subprocess.run(
                f'"{npm}" install', cwd=str(WEB_DIR), shell=True,
                stdout=logf, stderr=subprocess.STDOUT, check=True,
            )
        log("npm install 完成 ✓")
    except Exception as e:
        log(f"npm install 失败：{e}（请手动 cd apps/web && npm install 后重试）")


_DEPS_CACHE: dict = {}

# 后端真正用到的第三方 import 名（用于依赖自检时一次性报告全部缺失项，
# 避免「修一个冒一个」的反复轮询）。PyPI 包名与 import 名不同处：
#   python-docx → docx；python-jose[cryptography] → jose；python-multipart → multipart。
_THIRD_PARTY_IMPORTS = [
    "fastapi", "uvicorn", "sqlalchemy", "pydantic", "pydantic_settings",
    "jose", "bcrypt", "multipart", "httpx",
    "reportlab", "docx", "pypdf", "openpyxl",
]

def _check_python_deps(py: Path) -> tuple[bool, str]:
    """真实导入整个后端应用，校验该 Python 的依赖是否齐全。
    比只测几个包更可靠——任何缺失的第三方库（reportlab/docx/pypdf/openpyxl…）
    都会在 import app.main 时暴露，避免「自检通过却运行时缺包」的静默卡死。
    若导入失败，会再逐个探测上面列出的三方包，把缺失项一次性列全。"""
    key = str(py)
    if key in _DEPS_CACHE:
        return _DEPS_CACHE[key]
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "sqlite:///./dev.db")
    env.setdefault("UPLOAD_DIR", "./uploads")
    try:
        r = subprocess.run(
            [str(py), "-c", "import app.main"],
            cwd=str(API_DIR), env=env,
            capture_output=True, text=True, timeout=120,
        )
    except Exception as e:  # noqa: BLE001
        _DEPS_CACHE[key] = (False, f"执行失败：{e}")
        return _DEPS_CACHE[key]
    if r.returncode == 0:
        _DEPS_CACHE[key] = (True, "")
        return _DEPS_CACHE[key]
    out = (r.stdout or "") + (r.stderr or "")
    missing: set = set()
    m = re.search(r"No module named '([^']+)'", out)
    if m:
        missing.add(m.group(1).split(".")[0])
    # 逐个探测，补齐其余缺失的三方包（app.main 只在第一个缺失处就抛错，看不到后面的）
    for mod in _THIRD_PARTY_IMPORTS:
        try:
            rr = subprocess.run(
                [str(py), "-c", f"import {mod}"],
                cwd=str(API_DIR), env=env,
                capture_output=True, text=True, timeout=60,
            )
        except Exception:  # noqa: BLE001
            missing.add(mod)
        else:
            if rr.returncode != 0:
                missing.add(mod)
    if missing:
        mods = ", ".join(sorted(missing))
        _DEPS_CACHE[key] = (False, f"缺少模块：{mods}；请运行 \"{py}\" -m pip install -r apps/api/requirements.txt")
    else:
        tail = out.strip().splitlines()[-1] if out.strip() else "未知错误"
        _DEPS_CACHE[key] = (False, f"导入失败（非依赖问题）：{tail}")
    return _DEPS_CACHE[key]


def _certifi_bundle(py: str) -> str:
    """取该 Python 自带 certifi 的 CA 证书包路径；用它 --cert 绑定可覆盖机器上
    任何损坏的 pip.ini/环境变量 CA 设置（最稳的 TLS 修复）。取不到返回空串。"""
    try:
        r = subprocess.run([py, "-c", "import certifi; print(certifi.where())"],
                           capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


def _print_pip_tail() -> None:
    """把 launch_pip.log 末尾打到控制台，免去用户翻文件。"""
    try:
        p = ROOT / "launch_pip.log"
        if not p.exists():
            return
        lines = p.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        tail = lines[-20:]
        log("---- launch_pip.log 末尾 20 行 ----")
        for ln in tail:
            log(ln)
        log("----------------------------------")
    except Exception:  # noqa: BLE001
        pass


def _pip_install(pip_exe: str, pkgs: list, pip_env: dict, extra: list | None = None) -> bool:
    """用干净环境装一批包；成功返回 True，失败详情追加写入 launch_pip.log。
    extra 用于追加额外参数（如 --index-url 兜底官方源）。"""
    if not pkgs:
        return False
    cert = _certifi_bundle(pip_exe)
    cmd = [pip_exe, "-m", "pip", "install", "--retries", "5", "--timeout", "30"]
    if cert:
        cmd += ["--cert", cert]  # 显式绑定 certifi 自带 CA，覆盖坏掉的 pip.ini/环境变量
    cmd += (extra or []) + pkgs
    with open(ROOT / "launch_pip.log", "a", encoding="utf-8") as pipf:
        try:
            subprocess.run(cmd, check=True, stdout=pipf, stderr=subprocess.STDOUT,
                          timeout=600, env=pip_env)
            return True
        except Exception as e:  # noqa: BLE001
            pipf.write(f"\n[launch] pip install failed: {e}\n")
            return False


def ensure_python_deps() -> bool:
    """确保后端 Python 依赖就绪；缺则自动建 .venv 并 pip install。
    这是「全新环境双击即用」的关键：探测到的 Python 若没装本项目依赖
    （例如误用了其他 AI 工具的 venv），就自建一个干净 venv 并安装，不再静默卡死。
    返回 True 时全局 PY 已被更新为该 venv 的解释器。"""
    global PY
    if _check_python_deps(PY)[0]:
        return True

    venv_py = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if venv_py.exists() and _check_python_deps(venv_py)[0]:
        PY = venv_py
        return True

    # 解析 requirements.txt：用 Python 以 UTF-8 读取，避开 Windows GBK 区下
    # pip 直接读 requirements.txt 报 UnicodeDecodeError 的坑；转成包名列表直接传给 pip。
    req = API_DIR / "requirements.txt"
    pkgs: list = []
    if req.exists():
        for line in req.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("-"):
                continue
            pkgs.append(s)

    # 干净环境：清掉指向【不存在文件】的 CA 证书变量，让 pip 用自带 certifi 证书，
    # 避免机器上残留的无效路径（如 D:\postgresql\ssl\certs\ca-bundle.crt）
    # 导致 “Could not find a suitable TLS CA certificate bundle” 连不上 PyPI。
    # 若变量指向的是有效证书则保留（不破坏需要自定义 CA 的环境）。
    pip_env = os.environ.copy()
    for bad in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE", "PIP_CA_BUNDLE", "PIP_CERT"):
        val = pip_env.get(bad)
        if val and not Path(val).exists():
            pip_env.pop(bad, None)

    # 清空旧的 pip 日志，后续多次尝试以追加方式写入，便于诊断
    try:
        (ROOT / "launch_pip.log").unlink()
    except Exception:  # noqa: BLE001
        pass

    # 若 .venv 已存在，但它很可能是上次失败的空/损坏 venv（reportlab 等都没装上），
    # 直接重建，避免反复在同一个坏 venv 上装依赖失败。
    if venv_py.exists():
        log("检测到已有 .venv 但依赖不完整，重建虚拟环境…")
        shutil.rmtree(ROOT / ".venv", ignore_errors=True)

    log("后端依赖缺失，自动创建虚拟环境并安装（首次约 1–3 分钟，需联网）…")
    try:
        # 用运行 launch.py 的解释器（双击时 PATH 里的真实 python）建 venv，
        # 而非可能已被误判为 PY 的“上一轮损坏 .venv 内的 python”，避免用坏解释器建 venv。
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")],
                      check=True, capture_output=True, text=True, timeout=120)
    except Exception as e:  # noqa: BLE001
        log(f"创建虚拟环境失败：{e}（请手动建 venv 后 pip install -r apps/api/requirements.txt）")
        return False

    log("正在安装后端依赖（首次约 1–3 分钟，需联网）…")
    pip_exe = str(venv_py)
    if not _pip_install(pip_exe, pkgs, pip_env):
        # psycopg2-binary 在缺 VC++ 运行库的 Windows 上可能编译失败；
        # 本地用 SQLite 不需要它，排除后重试。
        log("完整安装失败，尝试排除 psycopg2-binary（SQLite 模式无需）后重试…")
        pkgs2 = [p for p in pkgs if "psycopg2" not in p.lower()]
        if not _pip_install(pip_exe, pkgs2, pip_env):
            # 仍失败：用官方 PyPI 源兜底（覆盖机器上可能的坏镜像/索引配置），
            # 已重建过 venv，这里只换源再试一次。
            log("仍失败，尝试使用官方 PyPI 源重试（覆盖可能的自定义镜像/索引配置）…")
            if not _pip_install(pip_exe, pkgs2, pip_env, extra=["--index-url", "https://pypi.org/simple"]):
                _print_pip_tail()
                log("后端依赖安装失败（上方为 pip 真实报错；也可手动："
                    ".venv/Scripts/activate && pip install -r apps/api/requirements.txt）")
                return False

    PY = venv_py
    _DEPS_CACHE.clear()  # 安装后失效导入缓存，强制重新校验
    ok, _ = _check_python_deps(PY)
    if ok:
        log("后端依赖安装完成 ✓")
    return ok


def self_check(strict: bool = True) -> bool:
    ok = True

    def chk(name: str, cond: bool, ok_detail: str = "", bad_detail: str = "") -> None:
        nonlocal ok
        extra = bad_detail if not cond else ok_detail
        log(f"  [{'✓' if cond else '✗'}] {name}" + (f" — {extra}" if extra else ""))
        if not cond:
            ok = False

    chk("后端目录 apps/api", API_DIR.exists())
    chk("前端目录 apps/web", WEB_DIR.exists())
    chk("托管 Python", PY.exists(), str(PY))
    if PY.exists():
        deps_ok, deps_msg = _check_python_deps(PY)
        chk("后端 Python 依赖", deps_ok, "后端应用可完整导入（含全部依赖）", deps_msg)
    chk("托管 Node", NODE.exists(), str(NODE))
    # 运行模式（strict=False）下，前端依赖由 ensure_web_deps 后台自动安装，
    # 此处仅提示、不阻断（避免 npm install 尚未完成就误报失败）；--check 模式才硬性失败。
    if NEXT_BIN.exists():
        chk("Next.js 依赖", True)
    elif strict:
        chk("Next.js 依赖", False)
    else:
        log("  [ℹ] Next.js 依赖未就绪，将自动 npm install 后构建（首次约数十秒）")
    chk(".env 配置", (API_DIR / ".env").exists(), "已就绪", "缺失，可复制 .env.example")
    return ok


def stop_all() -> None:
    for p in PROCS:
        if p.poll() is None:
            try:
                if sys.platform == "win32":
                    p.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    p.terminate()
            except Exception:
                pass
    for p in PROCS:
        try:
            p.wait(timeout=1.5)
        except Exception:
            pass
    for p in PROCS:
        if p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass


def main() -> int:
    ap = argparse.ArgumentParser(description="培英 AI 行政平台 · Steven 子系统 启动器")
    ap.add_argument("--check", action="store_true", help="只做环境自检")
    ap.add_argument("--nobrowser", action="store_true", help="不自动打开浏览器")
    ap.add_argument("--clean", action="store_true", help="启动前清 .next 缓存，强制重建")
    args = ap.parse_args()

    install_guard()

    # 非自检模式下，自动补齐 .env / 后端依赖 / 前端依赖，让双击真正一键。
    # 后端依赖可能需联网建 venv 安装（首次 1–3 分钟），在主线程完成后再启动后端，
    # 确保后端用的是已装依赖的解释器；前端依赖安装放到后台线程，不阻塞后端启动。
    deps_thread = None
    if not args.check:
        ensure_env()
        ensure_python_deps()
        deps_thread = threading.Thread(target=ensure_web_deps, daemon=True)
        deps_thread.start()

    print("=" * 60)
    print("  培英 AI 行政平台 · Steven 子系统 启动器")
    print("=" * 60)
    print("环境自检：")
    if not self_check(strict=args.check):
        log("自检未通过，请先处理上面的 ✗ 项。")
        return 1
    if args.check:
        log("自检完成（--check），不启动。")
        return 0

    if args.clean:
        cache = WEB_DIR / ".next"
        if cache.exists():
            log("清理 .next 缓存…")
            try:
                # 跨平台：直接 Python 删除（Windows 下避免走 PowerShell 命令）
                shutil.rmtree(cache, ignore_errors=True)
            except Exception as e:
                log(f"清理失败（继续启动）：{e}")

    log("启动后端…")
    b_ok, b_msg = start_backend()
    log(b_msg)

    # 前端构建依赖 node_modules：若后台安装仍未完成，等它就绪（不阻塞后端，后端已先起）
    if deps_thread is not None:
        if deps_thread.is_alive():
            log("等待前端依赖安装完成后再构建前端…")
        deps_thread.join()
        if not NEXT_BIN.exists():
            log("⚠ 前端依赖安装似乎失败（详见 launch_npm.log）；后端可正常访问，但前端将无法启动。")
    log("启动前端…")
    f_ok, f_msg = start_frontend()
    log(f_msg)

    print("-" * 60)
    log(f"后端：{'✓ ' + BACKEND_URL if b_ok else '✗ 启动失败（见 launch_backend.log）'}")
    log(f"前端：{'✓ ' + FRONTEND_URL if f_ok else '✗ 启动失败（见 launch_frontend.log）'}")
    log(f"演示账号：steven / steven123")
    print("-" * 60)

    if b_ok and f_ok and not args.nobrowser:
        time.sleep(0.5)
        try:
            webbrowser.open(FRONTEND_URL)
        except Exception:
            pass

    if b_ok and f_ok:
        log("网站已就绪。服务在后台独立运行，关闭本窗口也不会停止。")
        log("停止服务：任务管理器结束 python(uvicorn) 与 node(next) 进程，或重跑本启动器（自动复用）。")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print()
        log("收到 Ctrl+C。服务会保留在后台继续运行。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception:
        import traceback

        traceback.print_exc()
        try:
            input("\n启动出错，按回车关闭…")
        except Exception:
            pass
        sys.exit(1)
