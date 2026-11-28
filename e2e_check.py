"""端到端自检：真开一个窗口，检查标题、首屏渲染、js_api 是否通，然后自己关掉。

    python e2e_check.py ["D:\\Pictures"]

不写任何用户文件，只读。
"""
from __future__ import annotations

import json
import os
import sys
import time

import webview

from main import _read_html
from picshelf.api import Api

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "e2e_result.json")


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.expanduser("~"), "Pictures")
    api = Api(root)
    win = webview.create_window("图片架", html=_read_html(), js_api=api,
                                width=1400, height=900, min_size=(900, 600))
    result = {"title": "", "stat": "", "crumb": "", "cells": 0, "thumbs_loaded": 0,
              "tree_items": 0, "months": 0, "errors": [], "boot_ms": 0}

    def on_loaded():
        t0 = time.time()
        errors = []
        try:
            time.sleep(3.5)                      # 等首屏拉完缩略图
            result["title"] = win.title
            result["stat"] = win.evaluate_js("document.querySelector('#stat').textContent")
            result["crumb"] = win.evaluate_js("document.querySelector('#crumb').textContent")
            result["cells"] = win.evaluate_js("document.querySelectorAll('.cell').length")
            result["thumbs_loaded"] = win.evaluate_js(
                "document.querySelectorAll('.cell .thumb img').length")
            result["tree_items"] = win.evaluate_js("document.querySelectorAll('.tree-item').length")
            result["months"] = win.evaluate_js("document.querySelectorAll('.month').length")
            result["js_api"] = win.evaluate_js(
                "typeof window.pywebview !== 'undefined' && !!window.pywebview.api")
            result["dir_cards"] = win.evaluate_js("document.querySelectorAll('.dircard').length")
            # 滚到底：验证超过 500 张时的续拉
            if result["cells"] >= 400:
                win.evaluate_js(
                    "const g=document.querySelector('#grid');"
                    "g.scrollTop = g.scrollHeight;")
                time.sleep(3.0)
                result["after_scroll_cells"] = win.evaluate_js(
                    "document.querySelectorAll('.cell').length")
                result["after_scroll_thumbs"] = win.evaluate_js(
                    "document.querySelectorAll('.cell .thumb img').length")
            # 点第一个目录卡片，确认能钻进子目录
            if result["dir_cards"]:
                win.evaluate_js("document.querySelector('.dircard').click()")
                time.sleep(2.0)
                result["after_click_crumb"] = win.evaluate_js(
                    "document.querySelector('#crumb').textContent")
                result["after_click_cells"] = win.evaluate_js(
                    "document.querySelectorAll('.cell').length")
        except Exception as exc:
            errors.append("%s: %s" % (type(exc).__name__, exc))
        result["errors"] = errors
        result["elapsed_ms"] = int((time.time() - t0) * 1000)
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        win.destroy()

    win.events.loaded += on_loaded
    webview.start()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
