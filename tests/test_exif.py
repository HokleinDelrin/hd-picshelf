"""EXIF 回归：标准相机把拍摄参数放在 Exif 子 IFD(0x8769)，不是顶层 IFD0。

这些测试用 Pillow 写出真实嵌套布局（顶层只有 Make/Model/DateTime + 34665 指针，
DateTimeOriginal / ISO / FNumber / ExposureTime / FocalLength 在子 IFD），
证明 api._read_exif 与 groups.exif_time 确实读了子 IFD，而不是只碰顶层。
"""
from __future__ import annotations

import os

from PIL import Image

from picshelf import groups as G
from picshelf.api import _read_exif
from picshelf.scan import ImageItem

EXIF_IFD = 0x8769


def _save(path, *, top=None, sub=None, color=(90, 90, 90), size=(64, 48)):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    im = Image.new("RGB", size, color)
    ex = Image.Exif()
    for k, v in (top or {}).items():
        ex[k] = v
    if sub is not None:
        ex[EXIF_IFD] = dict(sub)
    im.save(str(path), "JPEG", exif=ex)
    return str(path)


def _item(path, mtime):
    st = os.stat(path)
    return ImageItem(path=path, name=os.path.basename(path), size=st.st_size,
                     mtime=st.st_mtime, ext=os.path.splitext(path)[1].lower())


def test_read_exif_reads_exif_sub_ifd_and_merges_top_level(tmp_path):
    p = _save(
        tmp_path / "real_layout.jpg",
        top={271: "Canon", 272: "Canon EOS 40D", 306: "2008:07:31 10:38:11"},
        sub={
            36867: "2008:05:30 15:56:01",       # DateTimeOriginal（子 IFD）
            36868: "2008:05:30 15:56:01",       # DateTimeDigitized（子 IFD）
            33437: (71, 10),                    # FNumber 7.1
            33434: (1, 160),                    # ExposureTime 0.00625 s
            34855: 100,                         # ISO
            37386: (135, 1),                    # FocalLength 135 mm
        },
    )
    with Image.open(p) as im:
        ex = im.getexif()
        # 先证明样本确实是「子 IFD 布局」：顶层直接 get 这些 tag 读不到。
        assert ex.get(36867) is None
        assert ex.get(33437) is None
        assert ex.get(34855) is None
        assert ex.get(33434) is None
        assert ex.get(37386) is None
        sub = ex.get_ifd(EXIF_IFD)
        assert sub[36867] == "2008:05:30 15:56:01"
        assert sub[34855] == 100

        fields = {d["label"]: d["value"] for d in _read_exif(im)}

    assert fields["拍摄时间"] == "2008:05:30 15:56:01"
    assert fields["数字化时间"] == "2008:05:30 15:56:01"
    assert fields["文件内时间"] == "2008:07:31 10:38:11"
    assert fields["相机厂商"] == "Canon"
    assert fields["机型"] == "Canon EOS 40D"
    assert fields["ISO"] == "100"
    assert float(fields["光圈"]) == 7.1
    assert float(fields["曝光"]) == 0.00625
    assert float(fields["焦距"]) == 135.0


def test_read_exif_keeps_legacy_top_level_compatibility(tmp_path):
    """旧文件/非标准软件把标签写在顶层 IFD0 时，仍按原样读到（向后兼容）。"""
    p = _save(
        tmp_path / "top_level_legacy.jpg",
        top={
            271: "LegacyMake", 272: "LegacyCam",
            36867: "2023:11:14 10:00:01",
            34855: 200, 33437: (28, 10), 33434: (1, 50), 37386: (50, 1),
        },
    )
    with Image.open(p) as im:
        ex = im.getexif()
        assert EXIF_IFD not in ex
        assert ex.get(36867) == "2023:11:14 10:00:01"
        fields = {d["label"]: d["value"] for d in _read_exif(im)}

    assert fields["拍摄时间"] == "2023:11:14 10:00:01"
    assert fields["相机厂商"] == "LegacyMake"
    assert fields["机型"] == "LegacyCam"
    assert fields["ISO"] == "200"
    assert float(fields["光圈"]) == 2.8
    assert float(fields["曝光"]) == 0.02
    assert float(fields["焦距"]) == 50.0


def test_exif_time_prefers_sub_ifd_datetimeoriginal_and_forms_burst(tmp_path):
    """只有子 IFD 有 DateTimeOriginal 的真实布局：读到原始拍摄时间并参与连拍准入。"""
    base = 1_700_000_000
    paths = []
    for i in range(3):
        top = {271: "TestMake", 272: "TestModel"}
        if i == 0:
            # 顶层「文件内时间」与真实拍摄时间不同：必须优先取子 IFD 的 DateTimeOriginal。
            top[306] = "2099:01:01 00:00:00"
        p = _save(
            tmp_path / "cam" / ("IMG_%d.jpg" % i),
            top=top, sub={36867: "2023:11:14 10:00:0%d" % i},
            color=(10 + i, 20, 30),
        )
        os.utime(p, (base + i, base + i))
        paths.append(p)

    for i, p in enumerate(paths):
        assert G.exif_time(p) == "2023:11:14 10:00:0%d" % i

    items = [_item(p, base + i) for i, p in enumerate(paths)]
    gs = G.group_bursts(items)
    assert len(gs) == 1
    assert gs[0].reason == "连拍"
    assert len(gs[0].items) == 3
    assert len(gs[0].drop) == 2
