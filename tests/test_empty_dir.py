import os

from picshelf import scan
from picshelf.api import Api


def test_scan_empty_dir(tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    (root / "sub").mkdir()          # 空的子目录也要能吃下

    tree = scan.scan_tree(str(root))

    assert tree.total == 0
    assert tree.total_size == 0
    assert tree.images == []
    assert tree.children == []      # 无图片分支被剪掉
    assert scan.flatten(str(root)) == []
    assert scan.month_histogram([]) == []


def test_api_boot_on_empty_dir(tmp_path):
    root = tmp_path / "empty2"
    root.mkdir()

    api = Api(str(root))
    info = api.boot()

    assert info["ok"] is True
    assert info["totalImages"] == 0
    assert info["months"] == []
    assert info["exts"] == []
    assert info["tree"]["total"] == 0

    listing = api.list_dir(str(root))
    assert listing["ok"] is True
    assert listing["items"] == []
    assert listing["subdirs"] == []

    # 空库跑分组不能炸
    rep = api.report()
    assert rep["ok"] is True
    assert rep["groups"] == []
    assert rep["totalDrop"] == 0

    # 安全默认：没勾任何一条就不写清单（空库、空选择都不落盘）
    w = api.write_delete_list([])
    assert w["ok"] is False
    assert "未写入清单" in w["error"]
    assert not os.path.exists(os.path.join(str(root), "待删清单.txt"))
