"""缩略图：Pillow 生成 + 磁盘缓存。

缓存键 = 绝对路径 + 修改时间 + 大小 + 目标边长，任何一项变了就重算。
缓存目录优先 %LOCALAPPDATA%\\PicShelf\\thumbs，不可写时退回程序目录旁的 thumbs。
"""
from __future__ import annotations

import base64
import hashlib
import os
import sys
import tempfile

from PIL import Image

Image.MAX_IMAGE_PIXELS = None     # 本地可信文件，AI 出图常有 1 亿+ 像素

CACHE_VERSION = "v1"


def _candidate_cache_dirs() -> list:
    dirs = []
    env = os.environ.get("PIC_SHELF_CACHE")
    if env:
        dirs.append(env)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(os.path.join(local, "PicShelf", "thumbs"))
    base = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    dirs.append(os.path.join(base, "thumbs"))
    dirs.append(os.path.join(tempfile.gettempdir(), "PicShelf-thumbs"))
    return dirs


_cache_dir = None


def cache_dir() -> str:
    """取第一个可写的缓存目录（结果缓存起来）。"""
    global _cache_dir
    if _cache_dir and os.path.isdir(_cache_dir):
        return _cache_dir
    for d in _candidate_cache_dirs():
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".probe")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            _cache_dir = d
            return d
        except OSError:
            continue
    raise OSError("没有可写的缩略图缓存目录")


def thumb_key(path: str, size: int = 240) -> str:
    st = os.stat(path)
    raw = "%s|%d|%d|%d|%s" % (os.path.abspath(path), int(st.st_mtime), st.st_size, size, CACHE_VERSION)
    return hashlib.sha1(raw.encode("utf-8", "ignore")).hexdigest()


def thumb_path(path: str, size: int = 240) -> str:
    return os.path.join(cache_dir(), thumb_key(path, size) + ".jpg")


def make_thumb(src: str, size: int = 240, quality: int = 78) -> str:
    """生成（或复用）缩略图，返回 jpg 文件路径。失败抛异常。"""
    dst = thumb_path(src, size)
    if os.path.isfile(dst) and os.path.getsize(dst) > 0:
        return dst

    with Image.open(src) as im:
        im.draft("RGB", (size * 2, size * 2))   # JPEG 快速降采样
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        im.thumbnail((size, size), Image.LANCZOS)
        if im.mode != "RGB":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
            im = bg
        tmp = dst + ".tmp"
        im.save(tmp, "JPEG", quality=quality, optimize=True)
    os.replace(tmp, dst)
    return dst


def thumb_data_uri(src: str, size: int = 240) -> str:
    """返回 data:image/jpeg;base64,... ，前端直接塞进 <img src>。"""
    dst = make_thumb(src, size)
    with open(dst, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return "data:image/jpeg;base64," + b64


def preview_data_uri(src: str, max_side: int = 1600, quality: int = 82) -> str:
    """大图预览：同样走 Pillow 缩到 max_side，避免 100MB 级 PNG 直接怼给 WebView。"""
    with Image.open(src) as im:
        im.draft("RGB", (max_side, max_side))
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        im.thumbnail((max_side, max_side), Image.LANCZOS)
        if im.mode != "RGB":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
            im = bg
        import io
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def purge_cache() -> int:
    """清空缓存目录，返回删除的文件数。"""
    d = cache_dir()
    n = 0
    for fn in os.listdir(d):
        p = os.path.join(d, fn)
        if os.path.isfile(p):
            try:
                os.remove(p)
                n += 1
            except OSError:
                pass
    return n
