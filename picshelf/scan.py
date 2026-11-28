"""目录扫描：把一棵图片目录树读成内存结构。

只读文件名 / 大小 / 修改时间，**不打开图片内容**，不联网、不上传。
"""
from __future__ import annotations

import datetime
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

IMAGE_EXTS = frozenset({
    ".jpg", ".jpeg", ".jfif", ".png", ".gif", ".bmp", ".webp",
    ".tif", ".tiff", ".heic", ".heif", ".avif",
    ".raw", ".cr2", ".nef", ".arw", ".dng",
})

# 这些目录不进入（系统垃圾、版本库、依赖目录）
SKIP_DIRS = frozenset({
    "$recycle.bin", "system volume information", "node_modules", ".git",
    "__pycache__", ".venv", "venv", "thumbs",
})


class ScanError(ValueError):
    """路径不合法时抛出。"""


@dataclass
class ImageItem:
    path: str
    name: str
    size: int
    mtime: float
    ext: str

    @property
    def mtime_text(self) -> str:
        return datetime.datetime.fromtimestamp(self.mtime).strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "name": self.name,
            "size": self.size,
            "sizeText": human_size(self.size),
            "mtime": self.mtime,
            "mtimeText": self.mtime_text,
            "ext": self.ext,
        }


@dataclass
class DirNode:
    path: str
    name: str
    images: List[ImageItem] = field(default_factory=list)
    children: List["DirNode"] = field(default_factory=list)
    total: int = 0          # 含子孙目录的图片总数
    total_size: int = 0

    def to_dict(self, max_items: int = 0) -> dict:
        d = {
            "path": self.path,
            "name": self.name,
            "total": self.total,
            "totalSize": self.total_size,
            "totalSizeText": human_size(self.total_size),
            "own": len(self.images),
            "children": [c.to_dict(max_items) for c in self.children],
        }
        if max_items:
            d["images"] = [i.to_dict() for i in self.images[:max_items]]
        return d


def human_size(n: int) -> str:
    step = 1024.0
    v = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if v < step or unit == "TB":
            return ("%d %s" % (v, unit)) if unit == "B" else ("%.1f %s" % (v, unit))
        v /= step
    return "%.1f TB" % v


def is_image_name(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in IMAGE_EXTS


def resolve_root(root: str) -> str:
    """校验并规范化根目录，非法就抛 ScanError。"""
    if not root or not str(root).strip():
        raise ScanError("根目录为空")
    p = os.path.abspath(os.path.expanduser(str(root).strip().strip('"')))
    if not os.path.exists(p):
        raise ScanError("目录不存在：%s" % p)
    if not os.path.isdir(p):
        raise ScanError("不是目录：%s" % p)
    return p


def _norm_key(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def scan_tree(root: str, max_depth: Optional[int] = None) -> DirNode:
    """扫描 root，返回只含有图片的目录树（无图片的分支自动剪掉）。"""
    root = resolve_root(root)

    # 第一遍：一次性 os.walk，收集每个目录的直接图片 + 子目录名
    raw: Dict[str, dict] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        depth = os.path.relpath(dirpath, root).count(os.sep) + (0 if dirpath == root else 1)
        if max_depth is not None and depth >= max_depth:
            dirnames[:] = []
        kept = []
        for d in dirnames:
            if d.lower() in SKIP_DIRS:
                continue
            full = os.path.join(dirpath, d)
            if os.path.islink(full):
                continue
            kept.append(d)
        dirnames[:] = sorted(kept, key=str.lower)

        imgs: List[ImageItem] = []
        for fn in filenames:
            if not is_image_name(fn):
                continue
            full = os.path.join(dirpath, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            imgs.append(ImageItem(
                path=full,
                name=fn,
                size=st.st_size,
                mtime=st.st_mtime,
                ext=os.path.splitext(fn)[1].lower(),
            ))
        imgs.sort(key=lambda i: i.name.lower())
        raw[_norm_key(dirpath)] = {"path": dirpath, "names": list(dirnames), "images": imgs}

    if _norm_key(root) not in raw:
        raw[_norm_key(root)] = {"path": root, "names": [], "images": []}

    # 第二遍：自底向上建节点、剪枝
    built: Dict[str, DirNode] = {}

    def build(path: str) -> DirNode:
        key = _norm_key(path)
        if key in built:
            return built[key]
        info = raw.get(key, {"path": path, "names": [], "images": []})
        node = DirNode(path=info["path"], name=os.path.basename(info["path"]) or info["path"],
                       images=info["images"])
        for child_name in info["names"]:
            child_path = os.path.join(info["path"], child_name)
            child = build(child_path)
            if child.total > 0:
                node.children.append(child)
        node.children.sort(key=lambda c: (-c.total, c.name.lower()))
        node.total = len(node.images) + sum(c.total for c in node.children)
        node.total_size = sum(i.size for i in node.images) + sum(c.total_size for c in node.children)
        built[key] = node
        return node

    return build(root)


def iter_images(node: DirNode):
    """深度优先遍历树上所有图片。"""
    for img in node.images:
        yield img
    for child in node.children:
        for img in iter_images(child):
            yield img


def flatten(root: str) -> List[ImageItem]:
    """把整棵树的图片平铺成一个列表（分组、统计用）。"""
    return list(iter_images(scan_tree(root)))


def month_histogram(items: List[ImageItem]) -> List[dict]:
    """按年月分布统计。"""
    buckets: Dict[str, int] = {}
    for it in items:
        k = datetime.datetime.fromtimestamp(it.mtime).strftime("%Y-%m")
        buckets[k] = buckets.get(k, 0) + 1
    return [{"month": k, "count": buckets[k]} for k in sorted(buckets, reverse=True)]
