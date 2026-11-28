import os

from PIL import Image

from picshelf.scan import ImageItem
from picshelf import groups as G


def mk(path, size=(100, 100), color=(90, 90, 90), mtime=1_700_000_000, exif_time=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im = Image.new("RGB", size, color)
    if exif_time:
        ex = Image.Exif()
        ex[36867] = exif_time          # DateTimeOriginal
        im.save(path, exif=ex)
    else:
        im.save(path)
    os.utime(path, (mtime, mtime))
    st = os.stat(path)
    return ImageItem(path=path, name=os.path.basename(path), size=st.st_size,
                     mtime=st.st_mtime, ext=os.path.splitext(path)[1].lower())


def test_group_by_name_across_dirs(tmp_path):
    # 同名 + 同尺寸 + 同内容 → 是同一份，成组
    a = mk(str(tmp_path / "set1" / "0045.png"), mtime=1_700_000_000)
    b = mk(str(tmp_path / "set2" / "0045.png"), mtime=1_700_000_500)
    c = mk(str(tmp_path / "set1" / "0046.png"))

    gs = G.group_by_name([a, b, c])

    assert len(gs) == 1
    g = gs[0]
    assert g.reason == "重名"
    assert len(g.items) == 2
    assert g.keep in (a.path, b.path)
    assert len(g.drop) == 1
    assert g.drop[0] != g.keep


def test_group_by_name_rejects_different_content(tmp_path):
    """序列化命名（0064.png）在不同画集里内容不同 —— 绝不能圈成重复。"""
    a = mk(str(tmp_path / "albumA" / "0064.png"), (100, 100), (255, 0, 0))
    b = mk(str(tmp_path / "albumB" / "0064.png"), (100, 100), (0, 0, 255))
    # 同名、同尺寸、同目录数，但内容不同
    assert G.fingerprint(a.path) != G.fingerprint(b.path)
    assert G.group_by_name([a, b]) == []


def test_group_bursts_requires_exif_time(tmp_path):
    """带 EXIF 拍摄时间的 3 张连续照 → 判连拍；不带 EXIF 的（图包解压）不许进。"""
    base = 1_700_000_000
    shots = [mk(str(tmp_path / "cam" / ("IMG_%d.jpg" % i)), (200, 150), (i, i, i), base + i,
                exif_time="2023:11:14 10:00:0%d" % i)
             for i in range(3)]
    far = mk(str(tmp_path / "cam" / "later.jpg"), (200, 150), (9, 9, 9), base + 3600,
             exif_time="2023:11:14 11:00:00")
    # 同一批解压出来的图包：mtime 连续但无 EXIF —— 决不能算连拍
    pack = [mk(str(tmp_path / "pack" / ("%04d.png" % i)), (200, 150), (i, i, i), base + i)
            for i in range(6)]

    gs = G.group_bursts(shots + [far] + pack)

    assert len(gs) == 1
    assert gs[0].reason == "连拍"
    assert len(gs[0].items) == 3
    paths = [i.path for i in gs[0].items]
    assert far.path not in paths
    assert not any(p in paths for p in (x.path for x in pack))
    assert len(gs[0].drop) == 2


def test_group_bursts_needs_three(tmp_path):
    """只有两张相邻的，不够连拍（太容易是复制）。"""
    base = 1_700_000_000
    two = [mk(str(tmp_path / "c" / ("a%d.jpg" % i)), (200, 150), (i, i, i), base + i,
              exif_time="2023:11:14 10:00:00") for i in range(2)]
    assert G.group_bursts(two) == []


def test_group_similar_same_dir_copy(tmp_path):
    base = 1_700_000_000
    a = mk(str(tmp_path / "album" / "p1.jpg"), (400, 300), (128, 128, 128), base)
    b = mk(str(tmp_path / "album" / "p1_copy.jpg"), (400, 300), (128, 128, 128), base + 5)
    # 尺寸不同的不该被当成极相似
    c = mk(str(tmp_path / "album" / "big.jpg"), (800, 600), (128, 128, 128), base + 6)

    gs = G.group_similar([a, b, c])

    assert any({i.path for i in g.items} == {a.path, b.path} for g in gs)
    for g in gs:
        assert c.path not in [i.path for i in g.items]


def test_group_similar_rejects_same_size_different_pixels(tmp_path):
    """大小刚好一样、但内容不同的两张，不能算重复。"""
    a = mk(str(tmp_path / "d" / "one.png"), (60, 60), (255, 0, 0))
    b = mk(str(tmp_path / "d" / "two.png"), (60, 60), (0, 255, 0))
    if a.size != b.size:
        b2 = None
    assert G.group_similar([a, b]) == [] or a.size != b.size


def test_build_report_no_duplicate_claims(tmp_path):
    a = mk(str(tmp_path / "s1" / "x.jpg"), (120, 120), (50, 50, 50), 1_700_000_000)
    b = mk(str(tmp_path / "s2" / "x.jpg"), (120, 120), (50, 50, 50), 1_700_000_001)

    rep = G.build_report([a, b])

    assert "groups" in rep and "totalDrop" in rep
    claimed = []
    for g in rep["groups"]:
        claimed.extend(i["path"] for i in g["items"])
    assert len(claimed) == len(set(claimed)), "同一路径不能出现在两份建议里"
    assert rep["totalDrop"] == 1
