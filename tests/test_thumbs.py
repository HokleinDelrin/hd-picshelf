import os

import pytest
from PIL import Image

import picshelf.thumbs as T


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    d = tmp_path / "cache"
    monkeypatch.setenv("PIC_SHELF_CACHE", str(d))
    monkeypatch.setattr(T, "_cache_dir", None)
    yield str(d)
    monkeypatch.setattr(T, "_cache_dir", None)


def _src(tmp_path, name="p.jpg", size=(800, 600), color=(20, 120, 200)):
    p = tmp_path / name
    Image.new("RGB", size, color).save(p)
    return str(p)


def test_thumb_created_and_cached(tmp_path, isolated_cache):
    src = _src(tmp_path)

    p1 = T.make_thumb(src, 240)
    assert os.path.isfile(p1)
    assert p1.startswith(isolated_cache)          # 落在指定缓存目录
    assert os.path.getsize(p1) > 0

    # 缩略图确实被缩小了
    with Image.open(p1) as im:
        assert max(im.size) <= 240

    mtime1 = os.stat(p1).st_mtime_ns

    # 第二次调用必须命中缓存：返回同一路径、同一文件、不重写
    p2 = T.make_thumb(src, 240)
    assert p2 == p1
    assert os.stat(p2).st_mtime_ns == mtime1


def test_thumb_key_changes_when_source_changes(tmp_path):
    src = _src(tmp_path, "x.png", (300, 300), (10, 10, 10))
    k1 = T.thumb_key(src, 240)

    # 改文件内容与修改时间 → 缓存键必须变
    Image.new("RGB", (300, 300), (240, 240, 240)).save(src)
    os.utime(src, (1_600_000_000, 1_600_000_000))
    k2 = T.thumb_key(src, 240)

    assert k1 != k2
    p1, p2 = os.path.join(T.cache_dir(), k1 + ".jpg"), os.path.join(T.cache_dir(), k2 + ".jpg")
    assert T.make_thumb(src, 240) == p2


def test_thumb_data_uri_prefix(tmp_path):
    src = _src(tmp_path, "y.jpg", (120, 90))
    uri = T.thumb_data_uri(src, 120)
    assert uri.startswith("data:image/jpeg;base64,")
    assert len(uri) > 200
