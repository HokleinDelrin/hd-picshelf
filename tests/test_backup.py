"""备份到 Telegram：清单 / sha256 / 分卷 / 半自动回退 / 上传失败不动本地 / 取消。

全程只造临时库，不碰真实图片；上传一律用假的 run_upload。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import pytest

from picshelf import backup as Bk


# --------------------------------------------------------------------------- 夹具

def _fake_images(root: Path, n: int = 3, size: int = 4096) -> list[Path]:
    d = root / "album"
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(n):
        p = d / ("img%02d.jpg" % i)
        p.write_bytes(bytes([i + 1]) * size)
        out.append(p)
    return out


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _snapshot(paths):
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns, _sha(p)) for p in paths}


def _wait(runner: Bk.BackupRunner, timeout: float = 20.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        st = runner.poll()
        if not st["running"]:
            return st
        time.sleep(0.02)
    raise AssertionError("备份任务没有在 %.0fs 内结束" % timeout)


@pytest.fixture()
def lib(tmp_path):
    root = tmp_path / "library"
    root.mkdir()
    return root


# --------------------------------------------------------------------------- 1. 清单

def test_manifest_has_counts_sizes_and_files(lib):
    imgs = _fake_images(lib, n=3, size=5000)
    res = Bk.pack([str(lib / "album")], lib, bundle_id="bk-001", volume_mb=1900)

    assert res["ok"] and res["count"] == 3
    man = json.loads(Path(res["manifestPath"]).read_text(encoding="utf-8"))
    assert man["bundle_id"] == "bk-001"
    assert man["kind"] == "picshelf-backup"
    assert man["count"] == 3
    assert man["bytes"] == sum(p.stat().st_size for p in imgs)
    assert len(man["files"]) == 3
    assert man["volumeTotal"] == 1
    assert [v["index"] for v in man["volumes"]] == [1]
    # 清单就落在 out/backup/<bundle>/ 里，且与包同级
    assert Path(res["manifestPath"]).parent.name == "bk-001"
    assert str(Path(res["bundle"])).startswith(str(lib / "out" / "backup"))


# --------------------------------------------------------------------------- 2. sha256

def test_sha256_matches_source_and_zip(lib):
    imgs = _fake_images(lib, n=2, size=7777)
    res = Bk.pack([str(lib / "album")], lib, bundle_id="bk-002", volume_mb=1900)
    man = json.loads(Path(res["manifestPath"]).read_text(encoding="utf-8"))

    by_name = {p.name: _sha(p) for p in imgs}
    assert [f["rel"] for f in man["files"]] == ["album/%s" % i.name for i in imgs]
    for f in man["files"]:
        assert f["sha256"] == by_name[f["name"]], f["rel"]
    assert man["filesDigest"] and len(man["filesDigest"]) == 64

    zip_path = Path(res["bundle"]) / "payload.zip"
    assert zip_path.is_file()
    assert man["zip"]["sha256"] == _sha(zip_path)
    assert man["zip"]["sha256"] == res["zipSha256"]


# --------------------------------------------------------------------------- 3. 分卷

def test_oversize_is_split_into_volumes(lib):
    _fake_images(lib, n=4, size=400_000)          # 约 1.6 MB → 1 MB 一卷
    res = Bk.pack([str(lib / "album")], lib, bundle_id="bk-003", volume_mb=1)
    man = json.loads(Path(res["manifestPath"]).read_text(encoding="utf-8"))

    vols = man["volumes"]
    assert len(vols) >= 2, vols
    assert man["volumeTotal"] == len(vols)
    assert [v["index"] for v in vols] == list(range(1, len(vols) + 1))
    assert all(v["total"] == len(vols) for v in vols)
    assert [v["name"] for v in vols] == ["payload.zip.%03d" % i for i in range(1, len(vols) + 1)]
    assert all(v["bytes"] <= 1024 * 1024 for v in vols)
    # 整包被切完就删掉，只剩卷
    assert not (Path(res["bundle"]) / "payload.zip").exists()

    joined = b"".join((Path(res["bundle"]) / v["name"]).read_bytes() for v in vols)
    assert hashlib.sha256(joined).hexdigest() == res["zipSha256"]


def test_split_file_under_limit_keeps_single_volume(tmp_path):
    p = tmp_path / "payload.zip"
    p.write_bytes(b"x" * 1000)
    vols = Bk.split_file(p, 1024 * 1024)
    assert len(vols) == 1 and vols[0]["name"] == "payload.zip"
    assert vols[0]["index"] == 1 and vols[0]["total"] == 1


# --------------------------------------------------------------------------- 4. 没凭据 → 半自动

def test_missing_token_falls_back_to_semi(lib, tmp_path, monkeypatch):
    imgs = _fake_images(lib, n=2)
    before = _snapshot(imgs)

    fake_cv = tmp_path / "cold-vault"
    (fake_cv / "scripts").mkdir(parents=True)
    (fake_cv / "scripts" / "tg_upload.py").write_text("# stub\n", encoding="utf-8")
    (fake_cv / "tg.cmd").write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(Bk, "cold_vault_dir", lambda: fake_cv)
    monkeypatch.delenv("TG_API_ID", raising=False)
    monkeypatch.delenv("TG_API_HASH", raising=False)

    cfg = Bk.detect_config()
    assert cfg["auto"] is False and cfg["mode"] == "semi"
    assert any("TG_API_ID" in r for r in cfg["reasons"])

    runner = Bk.BackupRunner(str(lib))
    started = runner.start([str(lib / "album")], name="bk-semi", volume_mb=1900, upload=True)
    assert started["mode"] == "semi"          # 用户勾了自动，但配置不齐 → 退回半自动

    st = _wait(runner)
    assert st["result"]["mode"] == "semi"
    assert st["result"]["uploaded"] is False
    cmd = Path(st["result"]["cmd"])
    assert cmd.is_file() and cmd.suffix == ".cmd"
    text = cmd.read_text(encoding="gbk", errors="replace")
    assert " tg_upload.py" in text or "tg.cmd" in text
    assert "--plain" in text and "--include" in text
    assert Path(st["result"]["bundle"]).is_dir()
    assert _snapshot(imgs) == before


def test_missing_cold_vault_is_local_only_without_cmd(lib, monkeypatch):
    """找不到 cold-vault：后端返回 local，只本地打包，不生成 .cmd，并给出原因。"""
    imgs = _fake_images(lib, n=2)
    before = _snapshot(imgs)
    monkeypatch.setattr(Bk, "cold_vault_dir", lambda: None)
    monkeypatch.delenv("PICSHELF_COLD_VAULT", raising=False)
    monkeypatch.delenv("TG_API_ID", raising=False)
    monkeypatch.delenv("TG_API_HASH", raising=False)

    cfg = Bk.detect_config()
    assert cfg["auto"] is False and cfg["mode"] == "local"
    assert cfg["coldVault"] == ""
    assert any("找不到 cold-vault 目录" in r for r in cfg["reasons"])

    runner = Bk.BackupRunner(str(lib))
    started = runner.start([str(lib / "album")], name="bk-local", volume_mb=1900, upload=True)
    assert started["mode"] == "local"

    st = _wait(runner)
    assert st["running"] is False
    assert st["stage"] == "完成（仅本地打包）"
    r = st["result"]
    assert r["mode"] == "local"
    assert r["uploaded"] is False
    assert r["cmd"] == ""
    assert "找不到 cold-vault 目录" in r["reason"]
    bundle = Path(r["bundle"])
    assert (bundle / "payload.zip").is_file()
    assert (bundle / "manifest.json").is_file()
    assert list(bundle.rglob("*.cmd")) == []
    assert not (bundle / "双击上传.cmd").exists()
    assert _snapshot(imgs) == before


# --------------------------------------------------------------------------- 5. 上传失败不动本地

def test_upload_failure_keeps_local_files(lib, tmp_path, monkeypatch):
    imgs = _fake_images(lib, n=3, size=2048)
    before = _snapshot(imgs)

    fake_cv = tmp_path / "cv"
    (fake_cv / "scripts").mkdir(parents=True)
    (fake_cv / "scripts" / "tg_upload.py").write_text("# stub\n", encoding="utf-8")
    monkeypatch.setattr(Bk, "cold_vault_dir", lambda: fake_cv)
    monkeypatch.setattr(Bk, "detect_config", lambda cv=None: {
        "ok": True, "coldVault": str(fake_cv), "hasCreds": True, "hasSession": True,
        "session": "", "chat": "me", "volumeMB": 1900, "auto": True, "mode": "auto",
        "reasons": [], "outDir": ""})
    monkeypatch.setattr(Bk, "run_upload", lambda argv, on_line, cancel=None, cwd=None: (
        on_line("[1/1] payload.zip 炸了") or 1))

    runner = Bk.BackupRunner(str(lib))
    assert runner.start([str(lib / "album")], name="bk-fail", volume_mb=1900,
                        upload=True)["mode"] == "auto"
    st = _wait(runner)

    assert st["stage"] == "失败" and "上传失败" in st["error"]
    assert st["result"] is None
    assert _snapshot(imgs) == before                      # 原图一个字节都没动
    assert (Path(st["bundle"]) / "payload.zip").is_file()  # 包还在，可手动重传
    assert Path(st["bundle"]) / "manifest.json"
    # 失败也不能在 out/backup 之外留东西
    stray = [p for p in lib.rglob("*") if p.is_file()
             and "out" not in p.relative_to(lib).parts]
    assert sorted(stray) == sorted(imgs)


# --------------------------------------------------------------------------- 6. 取消

def test_cancel_marks_cancelled_and_keeps_sources(lib, tmp_path, monkeypatch):
    imgs = _fake_images(lib, n=3, size=1024)
    before = _snapshot(imgs)

    fake_cv = tmp_path / "cv"
    (fake_cv / "scripts").mkdir(parents=True)
    (fake_cv / "scripts" / "tg_upload.py").write_text("# stub\n", encoding="utf-8")
    monkeypatch.setattr(Bk, "cold_vault_dir", lambda: fake_cv)
    monkeypatch.setattr(Bk, "detect_config", lambda cv=None: {
        "ok": True, "coldVault": str(fake_cv), "hasCreds": True, "hasSession": True,
        "session": "", "chat": "me", "volumeMB": 1900, "auto": True, "mode": "auto",
        "reasons": [], "outDir": ""})

    gate = {"entered": False}

    def slow_upload(argv, on_line, cancel=None, cwd=None):
        gate["entered"] = True
        deadline = time.time() + 10
        while time.time() < deadline:
            if cancel and cancel():
                return 130
            time.sleep(0.01)
        return 0

    monkeypatch.setattr(Bk, "run_upload", slow_upload)

    runner = Bk.BackupRunner(str(lib))
    runner.start([str(lib / "album")], name="bk-cancel", volume_mb=1900, upload=True)
    end = time.time() + 10
    while not gate["entered"] and time.time() < end:
        time.sleep(0.01)
    assert gate["entered"], "上传线程没起来"
    assert runner.cancel()["ok"] is True

    st = _wait(runner)
    assert st["cancelled"] is True and st["stage"] == "已取消"
    assert st["running"] is False
    assert _snapshot(imgs) == before
    assert runner.poll()["running"] is False
    assert runner.cancel()["ok"] is False      # 没有任务时不许假装取消成功


def test_pack_cancelled_early_raises(lib):
    _fake_images(lib, n=2)
    with pytest.raises(Bk.BackupError) as ei:
        Bk.pack([str(lib / "album")], lib, bundle_id="bk-c", cancel=lambda: True)
    assert "取消" in str(ei.value)
    assert not (lib / "out" / "backup" / "bk-c" / "manifest.json").exists()


# --------------------------------------------------------------------------- 7. 与「待删清单」互不触发

def test_delete_list_and_backup_do_not_touch_each_other(lib):
    from picshelf.api import Api

    imgs = _fake_images(lib, n=2)
    api = Api(str(lib))
    r = api.write_delete_list([str(imgs[0])], note="测试")
    assert r["ok"]
    lst = Path(r["path"])
    before = lst.read_text(encoding="utf-8-sig")

    res = Bk.pack([str(lib / "album")], lib, bundle_id="bk-007", volume_mb=1900)
    assert res["count"] >= 2
    assert lst.read_text(encoding="utf-8-sig") == before   # 备份不碰清单
    assert all(i["name"] != "待删清单.txt"
               for i in json.loads(Path(res["manifestPath"]).read_text(encoding="utf-8"))["files"])

    # 反过来：备份完再写清单，包和卷都还在
    pkg = sha = _sha(Path(res["bundle"]) / "payload.zip")
    api.write_delete_list([str(imgs[1])])
    assert _sha(Path(res["bundle"]) / "payload.zip") == pkg


# --------------------------------------------------------------------------- 8. 只许写 out/

def test_guard_rejects_writes_outside_out(lib):
    with pytest.raises(Bk.BackupError):
        Bk.guard_out(lib, lib / "album")
    ok = Bk.guard_out(lib, lib / "out" / "backup" / "x")
    assert str(ok).endswith(os.path.join("out", "backup", "x"))
