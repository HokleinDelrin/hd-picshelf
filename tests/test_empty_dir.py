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

    # 空目录里也没东西可写清单 → 写 0 条也要能成功
    w = api.write_delete_list([])
    assert w["ok"] is True
    assert w["count"] == 0
    assert os.path.isfile(w["path"])
