"""安全默认 + 前后端契约测试。

- 后端：待删清单空选择绝不落盘；只写调用方明确传入的路径，不会自动带入其它建议项。
- 前端：项目没有 JS 测试框架，这里对 picshelf/assets/index.html 做静态契约检查
  （默认不预勾、计数/文案/导出只看用户勾选项、网格勾选只喂备份、备份缺 cold-vault
  时显示「仅本地打包，未生成 .cmd，原因…」）。真实 DOM 渲染未在浏览器里自动化跑。
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image

from picshelf.api import Api

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "picshelf" / "assets" / "index.html").read_text(encoding="utf-8")


def _mk(path: Path, color) -> Path:
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    Image.new("RGB", (80, 80), color).save(str(path))
    return path


def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


# --------------------------------------------------------------------------- 后端：待删清单安全默认

def test_empty_selection_never_writes_delete_list(tmp_path):
    root = tmp_path / "pics"
    a = _mk(root / "s1" / "dup.jpg", (200, 10, 10))
    b = _mk(root / "s2" / "dup.jpg", (200, 10, 10))
    api = Api(str(root))
    rep = api.report()
    assert rep["totalDrop"] >= 1          # 有建议，但用户一条都没勾

    w = api.write_delete_list([])
    assert w["ok"] is False
    assert "未写入清单" in w["error"]
    assert not (root / "待删清单.txt").exists()
    assert a.is_file() and b.is_file()

    # 全是空白/非法项也等同空选择
    w2 = api.write_delete_list(["", "   ", None])
    assert w2["ok"] is False
    assert not (root / "待删清单.txt").exists()


def test_only_explicitly_passed_paths_are_written(tmp_path):
    root = tmp_path / "pics"
    a1 = _mk(root / "s1" / "dup.jpg", (200, 10, 10))
    a2 = _mk(root / "s2" / "dup.jpg", (200, 10, 10))
    b1 = _mk(root / "s1" / "other.jpg", (10, 10, 200))
    b2 = _mk(root / "s2" / "other.jpg", (10, 10, 200))

    api = Api(str(root))
    rep = api.report()
    drops = [g["drop"][0] for g in rep["groups"] if g["drop"]]
    assert rep["totalDrop"] == 2 and len(drops) == 2

    chosen = drops[0]
    w = api.write_delete_list([chosen])
    assert w["ok"] is True and w["count"] == 1
    text = Path(w["path"]).read_text(encoding="utf-8-sig")
    assert "# 条数：1" in text
    assert chosen in text
    assert drops[1] not in text             # 只勾一条，另一条建议绝不自动进清单
    # 图片原样都在
    assert all(p.is_file() for p in (a1, a2, b1, b2))


# --------------------------------------------------------------------------- 前端静态契约（无 JS 框架）

def test_report_ui_never_prechecks_suggestions():
    render = _between(HTML, "function renderReport(rep){", "function updateFoot(){")
    assert "picked = new Set();" in render
    assert "picked.add(d)" not in render                 # 不再把 g.drop 全部塞进 picked
    assert "g.drop.forEach" not in render
    assert "forEach(g => g.drop" not in render
    assert '${picked.has(it.path)?"checked":""}' in render   # 初始空集合 → 全部不勾
    assert "if(chk.checked) picked.add(it.path); else picked.delete(it.path);" in render
    assert "updateFoot();" in render

    foot = _between(HTML, "function updateFoot(){", "async function writeList(){")
    assert "已选 ${picked.size} 条待删候选" in foot
    assert "只把已勾选的项写入" in foot

    write = _between(HTML, "async function writeList(){", "/* ---------- 备份到 Telegram ---------- */")
    assert "const paths = [...picked];" in write
    assert "if(!paths.length){ toast(\"还没勾任何一条（默认全部不勾，请先勾选要删的候选）\"" in write
    assert "return; }" in write
    assert "api().write_delete_list(paths)" in write
    assert "state.picked" not in write                    # 待删导出绝不读网格勾选
    assert "默认不勾选任何项；只把你明确勾选的项写入「待删清单.txt」" in HTML


def test_grid_checkbox_only_feeds_backup():
    cell = _between(HTML, "function makeCell(it){", "function syncBackupBadge(){")
    assert 'chk.title = "勾选加入备份";' in cell
    assert "state.picked.add(it.path)" in cell
    assert "state.picked.delete(it.path)" in cell
    assert "syncBackupBadge();" in cell
    assert "write_delete_list" not in cell and "renderReport" not in cell

    sources = _between(HTML, "function collectSources(){", "async function startBackup(){")
    assert "state.picked.forEach" in sources
    assert "out.push(state.picked)" not in sources
    assert "api().backup_start" in HTML
    # 分组弹窗的待删选择是独立变量 picked（非 state.picked）
    assert "let picked = new Set();" in HTML


def test_backup_ui_distinguishes_local_only_from_semi_and_shows_reason():
    refresh = _between(HTML, "async function refreshCfg(){", "async function doProbe(){")
    assert "if(c.auto){" in refresh
    assert 'else if(c.mode === "semi" || c.coldVault){' in refresh
    assert "● 半自动" in refresh
    assert "● 仅本地打包" in refresh
    assert "找不到 cold-vault：仅本地打包，未生成 .cmd" in refresh

    start = _between(HTML, "async function startBackup(){", "function renderBkResult(st){")
    assert 'if(r.mode === "semi")' in start
    assert 'else if(r.mode === "local")' in start
    assert "仅本地打包，未生成 .cmd" in start

    result = _between(HTML, "function renderBkResult(st){", "async function pollBackup(once){")
    assert 'r.mode === "local"' in result
    assert "仅本地打包，未生成 .cmd" in result
    assert "，原因：" in result
    assert "r.cmd ?" in result                             # 只有真生成了 cmd 才显示路径行
