"""图片架 入口。

用法：
    python main.py --root "C:\\All\\Pictures"
    python main.py                 # 默认用系统「图片」文件夹

窗口标题固定为中文「图片架」。
"""
from __future__ import annotations

import argparse
import ctypes
import os
import sys

import webview

from picshelf import APP_TITLE, __version__
from picshelf.api import Api
from picshelf.scan import ScanError


def _asset_dir() -> str:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        for cand in (os.path.join(base, "picshelf", "assets"),
                     os.path.join(base, "assets")):
            if os.path.isdir(cand):
                return cand
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "picshelf", "assets")


def _read_html() -> str:
    p = os.path.join(_asset_dir(), "index.html")
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


def default_root() -> str:
    """系统「图片」文件夹（跟着 User Shell Folders 的重定向走）。"""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as k:
            v, _ = winreg.QueryValueEx(k, "My Pictures")
        v = os.path.expandvars(v)
        if os.path.isdir(v):
            return v
    except OSError:
        pass
    for cand in (os.path.join(os.path.expanduser("~"), "Pictures"),
                 os.path.expanduser("~")):
        if os.path.isdir(cand):
            return cand
    return os.getcwd()


def _error_box(msg: str, title: str = APP_TITLE) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, msg, "%s %s" % (title, __version__), 0x10)
    except Exception:
        print(msg, file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog=APP_TITLE, description="打开就能按文件夹/时间看图，圈出该删的")
    ap.add_argument("--root", default=None, help="图片根目录（默认：系统「图片」文件夹）")
    ap.add_argument("--debug", action="store_true", help="打开 WebView 调试")
    ap.add_argument("--version", action="version", version="%s %s" % (APP_TITLE, __version__))
    args = ap.parse_args(argv)

    root = args.root or os.environ.get("PIC_SHELF_ROOT") or default_root()
    try:
        api = Api(root)
    except ScanError as exc:
        _error_box(str(exc), APP_TITLE)
        return 2
    except Exception as exc:  # noqa: BLE001
        _error_box("启动失败：%s: %s" % (type(exc).__name__, exc), APP_TITLE)
        return 3

    webview.create_window(
        APP_TITLE,
        html=_read_html(),
        js_api=api,
        width=1400,
        height=900,
        min_size=(900, 600),
    )
    webview.start(debug=bool(args.debug))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
