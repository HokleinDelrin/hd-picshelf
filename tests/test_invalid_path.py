import os

import pytest

from picshelf import scan
from picshelf.api import Api


@pytest.mark.parametrize("bad", ["", "   ", None])
def test_empty_root_rejected(bad):
    with pytest.raises(scan.ScanError):
        scan.scan_tree(bad or "")


def test_missing_dir_rejected(tmp_path):
    missing = str(tmp_path / "does_not_exist")
    with pytest.raises(scan.ScanError):
        scan.scan_tree(missing)
    with pytest.raises(scan.ScanError):
        Api(missing)


def test_file_as_root_rejected(tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    with pytest.raises(scan.ScanError):
        scan.scan_tree(str(f))


def test_quoted_and_trailing_sep_accepted(tmp_path):
    root = tmp_path / "pics"
    root.mkdir()
    ok1 = scan.resolve_root('"%s"' % root)          # 带引号（拖文件路径常见）
    ok2 = scan.resolve_root(str(root) + os.sep)
    assert ok1 == ok2 == os.path.abspath(str(root))


def test_api_reports_bad_dir_instead_of_crashing(tmp_path):
    root = tmp_path / "pics"
    root.mkdir()
    api = Api(str(root))

    r = api.list_dir(str(tmp_path / "nope"))
    assert r["ok"] is False and "不存在" in r["error"]

    m = api.list_month("2024-13")
    assert m["ok"] is True or m["ok"] is False  # 非法月份不抛异常即可
    p = api.preview(str(tmp_path / "ghost.png"))
    assert p["ok"] is False
