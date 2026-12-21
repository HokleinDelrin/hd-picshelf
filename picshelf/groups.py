"""粗分组：只读建议，供人工确认。

判据刻意做「严」——宁可少给建议，也不能把不同内容的两张图圈成重复让人误删。
全部基于 文件大小 + 像素尺寸 + 修改时间 + 文件头指纹（标准库 hashlib，
不是感知哈希、不解码像素、不联网）。

- 重名   ：不同目录 + 同名 + 字节大小相同 + 文件头指纹相同
           （画集里 0064.png 这种序号名，跨图包必然重名但内容无关，
             所以必须靠大小+指纹兜住。）
- 极相似 ：同目录 + 不同文件名 + 字节大小相同 + 文件头指纹相同
           （同一张图被改名复制进同一个目录）
- 连拍   ：同目录 + mtime 相邻 + 像素尺寸相同 + 每张都带 EXIF 日期
           （读取顶层 IFD0 并合并 Exif 子 IFD 0x8769，优先 DateTimeOriginal；
             日期只作准入门槛，成簇间隔仍只用 mtime。专门排除「一次解压出来的图包」。）
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image

from .scan import ImageItem

Image.MAX_IMAGE_PIXELS = None     # 本地可信文件，关掉解压炸弹上限

BURST_GAP_SEC = 1.0
BURST_MIN_COUNT = 3               # 两张相邻太容易是复制/解压，至少要 3 张
SIMILAR_GAP_SEC = 60.0
FINGERPRINT_BYTES = 1 << 20       # 取文件前 1MB 算指纹

# 只对这些格式找 EXIF 拍摄时间：相机/手机原生格式。
# PNG/WebP/GIF 直接跳过 —— 27GB 的 PNG 逐个 getexif 太慢，而且没有拍摄时间。
EXIF_FORMATS = frozenset({".jpg", ".jpeg", ".jfif", ".tif", ".tiff", ".heic", ".heif", ".dng"})

EXIF_IFD = 0x8769                 # ExifIFDPointer：标准相机的拍摄参数在这个子 IFD 里
EXIF_DATETIME_ORIGINAL = 36867
EXIF_DATETIME_DIGITIZED = 36868
EXIF_DATETIME = 306

_size_cache: Dict[str, Optional[Tuple[int, int]]] = {}
_exif_cache: Dict[str, str] = {}
_fp_cache: Dict[str, str] = {}


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def pixel_size(path: str) -> Optional[Tuple[int, int]]:
    """只读图片头拿宽高，不解码像素。失败返回 None。"""
    k = _key(path)
    if k in _size_cache:
        return _size_cache[k]
    try:
        with Image.open(path) as im:
            val: Optional[Tuple[int, int]] = (im.width, im.height)
    except Exception:
        val = None
    _size_cache[k] = val
    return val


def merged_exif(ex) -> Dict[int, object]:
    """合并顶层 IFD0 与 Exif 子 IFD（0x8769）的标签；同名标签以子 IFD 为准。

    兼容旧文件/测试把标签直接写在顶层的非标准布局；标准相机写在子 IFD 的
    DateTimeOriginal、ISO、FNumber、ExposureTime、FocalLength 也能读到。
    """
    merged: Dict[int, object] = {}
    try:
        merged.update(dict(ex))
    except Exception:
        pass
    try:
        sub = ex.get_ifd(EXIF_IFD)
    except Exception:
        sub = {}
    if sub:
        merged.update(sub)
    return merged


def exif_time(path: str) -> str:
    """EXIF 拍摄时间（'YYYY:MM:DD HH:MM:SS'），没有就返回空串。

    先读合并后的 DateTimeOriginal(36867)，其次 DateTimeDigitized(36868)，
    最后回退顶层 DateTime(306)；只用于连拍准入门槛，不参与计时。
    """
    k = _key(path)
    if k in _exif_cache:
        return _exif_cache[k]
    val = ""
    if os.path.splitext(path)[1].lower() in EXIF_FORMATS:
        try:
            with Image.open(path) as im:
                ex = im.getexif()
                if ex:
                    tags = merged_exif(ex)
                    for tag in (EXIF_DATETIME_ORIGINAL, EXIF_DATETIME_DIGITIZED, EXIF_DATETIME):
                        v = tags.get(tag)
                        if v:
                            text = str(v).strip("\x00 ").strip()
                            if text:
                                val = text
                                break
        except Exception:
            val = ""
    _exif_cache[k] = val
    return val


def fingerprint(path: str, limit: int = FINGERPRINT_BYTES) -> str:
    """文件前 limit 字节的 sha1。用来确认「大小相同」的两份是不是同一份内容。"""
    k = _key(path)
    if k in _fp_cache:
        return _fp_cache[k]
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            h.update(f.read(limit))
        val = h.hexdigest()
    except OSError:
        val = ""
    _fp_cache[k] = val
    return val


@dataclass
class Group:
    reason: str          # 重名 / 连拍 / 极相似
    detail: str
    items: List[ImageItem] = field(default_factory=list)
    keep: Optional[str] = None      # 建议保留的路径
    drop: List[str] = field(default_factory=list)   # 建议删除的路径（只写清单）

    @property
    def saving(self) -> int:
        dropset = set(self.drop)
        return sum(i.size for i in self.items if i.path in dropset)

    def to_dict(self) -> dict:
        return {
            "reason": self.reason,
            "detail": self.detail,
            "count": len(self.items),
            "saving": self.saving,
            "savingText": _human(self.saving),
            "keep": self.keep,
            "drop": list(self.drop),
            "items": [i.to_dict() for i in self.items],
        }


def _human(n: int) -> str:
    v = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024 or unit == "GB":
            return ("%d B" % v) if unit == "B" else ("%.1f %s" % (v, unit))
        v /= 1024
    return "%.1f GB" % v


def _pick_keep(items: Sequence[ImageItem]) -> str:
    """保留策略：像素面积最大的 → 文件最大的 → 最早的 → 路径字典序。"""
    def rank(it: ImageItem):
        wh = pixel_size(it.path) or (0, 0)
        return (-(wh[0] * wh[1]), -it.size, it.mtime, it.path)
    return sorted(items, key=rank)[0].path


def _same_bytes_and_content(group: Sequence[ImageItem]) -> List[List[ImageItem]]:
    """把一组候选再按「字节大小 + 文件头指纹」切分，只留真同一份内容的。"""
    by_size: Dict[int, List[ImageItem]] = {}
    for it in group:
        by_size.setdefault(it.size, []).append(it)
    out: List[List[ImageItem]] = []
    for _, subs in by_size.items():
        if len(subs) < 2:
            continue
        by_fp: Dict[str, List[ImageItem]] = {}
        for it in subs:
            fp = fingerprint(it.path)
            if not fp:
                continue
            by_fp.setdefault(fp, []).append(it)
        out.extend(g for g in by_fp.values() if len(g) >= 2)
    return out


def group_by_name(items: Sequence[ImageItem]) -> List[Group]:
    """不同目录下的同名 + 同大小 + 同指纹文件。"""
    buckets: Dict[str, List[ImageItem]] = {}
    for it in items:
        buckets.setdefault(it.name.lower(), []).append(it)
    out: List[Group] = []
    for _, group in buckets.items():
        if len(group) < 2:
            continue
        if len({os.path.dirname(i.path) for i in group}) < 2:
            continue        # 同目录同名在 Windows 上不可能
        for same in _same_bytes_and_content(group):
            if len({os.path.dirname(i.path) for i in same}) < 2:
                continue
            keep = _pick_keep(same)
            out.append(Group(
                reason="重名",
                detail="%s 在 %d 个目录里是同一份（%s）" % (
                    same[0].name, len({os.path.dirname(i.path) for i in same}),
                    _human(same[0].size)),
                items=list(same),
                keep=keep,
                drop=[i.path for i in same if i.path != keep],
            ))
    out.sort(key=lambda g: -g.saving)
    return out


def _cluster_by_time(items: Sequence[ImageItem], gap: float) -> List[List[ImageItem]]:
    """同目录内按时间排序后，相邻差 <= gap 的串成一串。"""
    by_dir: Dict[str, List[ImageItem]] = {}
    for it in items:
        by_dir.setdefault(os.path.dirname(_key(it.path)), []).append(it)
    clusters: List[List[ImageItem]] = []
    for _, group in by_dir.items():
        seq = sorted(group, key=lambda i: i.mtime)
        cur: List[ImageItem] = []
        for it in seq:
            if cur and (it.mtime - cur[-1].mtime) <= gap:
                cur.append(it)
            else:
                if len(cur) >= 2:
                    clusters.append(cur)
                cur = [it]
        if len(cur) >= 2:
            clusters.append(cur)
    return clusters


def group_bursts(items: Sequence[ImageItem],
                 gap: float = BURST_GAP_SEC,
                 min_count: int = BURST_MIN_COUNT) -> List[Group]:
    """连拍：时间紧邻 + 像素尺寸相同 + 带 EXIF 拍摄时间。"""
    candidates = [it for it in items if exif_time(it.path)]
    if len(candidates) < min_count:
        return []

    out: List[Group] = []
    for cluster in _cluster_by_time(candidates, gap):
        by_size: Dict[Tuple[int, int], List[ImageItem]] = {}
        for it in cluster:
            wh = pixel_size(it.path)
            if not wh:
                continue
            by_size.setdefault(wh, []).append(it)
        for wh, sub in by_size.items():
            if len(sub) < min_count:
                continue
            keep = _pick_keep(sub)
            span = sub[-1].mtime - sub[0].mtime
            out.append(Group(
                reason="连拍",
                detail="%d 张 / %dx%d / 跨度 %.1fs" % (len(sub), wh[0], wh[1], span),
                items=list(sub),
                keep=keep,
                drop=[i.path for i in sub if i.path != keep],
            ))
    out.sort(key=lambda g: -g.saving)
    return out


def group_similar(items: Sequence[ImageItem],
                  gap: float = SIMILAR_GAP_SEC) -> List[Group]:
    """同目录下同一张图的不同文件名（大小相同 + 尺寸相同 + 指纹相同）。"""
    out: List[Group] = []
    by_dir: Dict[str, List[ImageItem]] = {}
    for it in items:
        by_dir.setdefault(os.path.dirname(_key(it.path)), []).append(it)

    for _, group in by_dir.items():
        if len(group) < 2:
            continue
        for same in _same_bytes_and_content(group):
            if len({i.name.lower() for i in same}) < len(same):
                continue        # 同名同目录不可能出现，防御性跳过
            # 时间差太远的，可能是「今年又存了一份」，仍然算重复，但标注出来
            span = max(i.mtime for i in same) - min(i.mtime for i in same)
            keep = _pick_keep(same)
            out.append(Group(
                reason="极相似",
                detail="同目录 %d 个文件内容相同（%s）%s" % (
                    len(same), _human(same[0].size),
                    "" if span <= gap else "，时间相差 %.0f 天" % (span / 86400)),
                items=list(same),
                keep=keep,
                drop=[i.path for i in same if i.path != keep],
            ))
    out.sort(key=lambda g: -g.saving)
    return out


def build_report(items: Sequence[ImageItem], limit: int = 500) -> dict:
    """三种分组一起跑，返回给前端的报告。

    同一条路径只进一份建议，优先级：重名（最确定）→ 极相似 → 连拍。
    """
    claimed: set = set()
    result = {"groups": [], "dupes": 0, "bursts": 0, "similars": 0,
              "totalDrop": 0, "totalSaving": 0, "truncated": False}

    def take(groups: List[Group]) -> List[Group]:
        kept: List[Group] = []
        for g in groups:
            fresh = [i for i in g.items if i.path not in claimed]
            if len(fresh) < 2:
                continue
            keep = g.keep if g.keep in {i.path for i in fresh} else _pick_keep(fresh)
            g.items = fresh
            g.keep = keep
            g.drop = [i.path for i in fresh if i.path != keep]
            claimed.update(i.path for i in fresh)
            kept.append(g)
            if len(kept) >= limit:
                result["truncated"] = True
                break
        return kept

    dupes = take(group_by_name(items))
    similars = take(group_similar(items))
    bursts = take(group_bursts(items))

    all_groups = dupes + similars + bursts
    result["groups"] = [g.to_dict() for g in all_groups]
    result["dupes"] = len(dupes)
    result["bursts"] = len(bursts)
    result["similars"] = len(similars)
    result["totalDrop"] = sum(len(g.drop) for g in all_groups)
    result["totalSaving"] = sum(g.saving for g in all_groups)
    result["totalSavingText"] = _human(result["totalSaving"])
    return result
