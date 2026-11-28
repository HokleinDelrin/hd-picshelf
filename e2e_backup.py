"""备份面板自检：真开窗口 → 点「备份」→ 读配置/来源/分卷 → 关窗。

    python e2e_backup.py [图片目录]

只读；不发起上传，不写用户文件（除了命令行打印）。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time

import webview

from main import _read_html
from picshelf.api import Api


def _demo_lib() -> str:
    d = os.path.join(tempfile.mkdtemp(), "lib")
    os.makedirs(os.path.join(d, "album"), exist_ok=True)
    for i in range(3):
        with open(os.path.join(d, "album", "d%d.jpg" % i), "wb") as f:
            f.write(b"\xff\xd8\xff" + bytes([i]) * 4000)
    return d


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else _demo_lib()
    api = Api(root)
    win = webview.create_window("图片架", html=_read_html(), js_api=api,
                                width=1400, height=900, min_size=(900, 600))
    out = {"root": root, "errors": []}

    def on_loaded():
        t0 = time.time()
        try:
            time.sleep(3.0)
            win.evaluate_js("document.querySelector('#btnBackup').click()")
            time.sleep(1.6)
            out["panel_open"] = win.evaluate_js(
                "document.querySelector('#backup').classList.contains('open')")
            out["cfg"] = win.evaluate_js("document.querySelector('#bkCfg').textContent")
            out["cfg_auto"] = win.evaluate_js("!!(window.bkCfg && bkCfg.auto)")
            out["hint"] = win.evaluate_js("document.querySelector('#bkHint').textContent")
            out["vol"] = win.evaluate_js("document.querySelector('#bkVol').value")
            out["cur"] = win.evaluate_js("document.querySelector('#bkCur').checked")
            out["cur_name"] = win.evaluate_js("document.querySelector('#bkCurName').textContent")
            out["dir_boxes"] = win.evaluate_js("document.querySelectorAll('#bkDirs input').length")
            out["btn_label"] = win.evaluate_js("document.querySelector('#btnBackup').textContent")
            # 勾两张，看工具栏角标与来源收集
            win.evaluate_js(
                "const c=document.querySelectorAll('.cell .sel');"
                "if(c[0]){c[0].checked=true;c[0].dispatchEvent(new Event('change'))}"
                "if(c[1]){c[1].checked=true;c[1].dispatchEvent(new Event('change'))}")
            time.sleep(0.4)
            out["btn_label_after"] = win.evaluate_js(
                "document.querySelector('#btnBackup').textContent")
            out["picked"] = win.evaluate_js("state.picked.size")
            out["sources"] = win.evaluate_js("collectSources().length")
            win.evaluate_js("document.querySelector('#bkClose').click()")
        except Exception as exc:  # noqa: BLE001
            out["errors"].append("%s: %s" % (type(exc).__name__, exc))
        out["elapsed_ms"] = int((time.time() - t0) * 1000)
        win.destroy()

    win.events.loaded += on_loaded
    webview.start()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not out["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
