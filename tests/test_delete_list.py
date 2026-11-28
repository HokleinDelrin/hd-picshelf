import os

from PIL import Image

from picshelf.api import Api


def _mk(path, size=(80, 80)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, (7, 7, 7)).save(path)
    return path


def test_write_list_never_deletes_images(tmp_path):
    root = tmp_path / "pics"
    a = _mk(str(root / "s1" / "dup.jpg"))
    b = _mk(str(root / "s2" / "dup.jpg"))

    api = Api(str(root))
    rep = api.report()
    assert rep["totalDrop"] >= 1

    drop = [i["path"] for g in rep["groups"] for i in g["items"] if i["path"] != g["keep"]]
    w = api.write_delete_list(drop)

    assert w["ok"] is True
    assert w["count"] == len(drop)

    # 图片一个都没少
    assert os.path.isfile(a) and os.path.isfile(b)

    with open(w["path"], "r", encoding="utf-8-sig") as f:
        text = f.read()
    assert "待删清单" in text
    assert "不会删除任何文件" in text
    for p in drop:
        assert p in text


def test_list_file_not_counted_as_image(tmp_path):
    root = tmp_path / "pics2"
    _mk(str(root / "x.jpg"))
    api = Api(str(root))
    w = api.write_delete_list([str(root / "x.jpg")])
    assert w["ok"] is True

    # 清单是 .txt，不该被当成图片重新扫进库
    from picshelf import scan
    items = scan.flatten(str(root))
    assert all(i.ext != ".txt" for i in items)
    assert len(items) == 1
