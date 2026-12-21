"""pywebview 的 js_api 层：前端只调这几个方法。

所有方法都只读文件系统；唯一的写动作是 write_delete_list()，
它只在根目录写下「待删清单.txt」，不动任何图片。
"""
from __future__ import annotations

import datetime
import os
import threading
import traceback
from typing import Dict, List, Optional

from PIL import Image

Image.MAX_IMAGE_PIXELS = None     # 本地可信文件

from . import APP_TITLE, __version__
from . import backup as B
from . import groups as G
from . import scan as S
from . import thumbs as T

EXIF_DATETIME_ORIGINAL = 36867
EXIF_DATETIME_DIGITIZED = 36868
EXIF_DATETIME = 306
EXIF_MAKE = 271
EXIF_MODEL = 272
EXIF_EXPOSURE = 33434
EXIF_FNUMBER = 33437
EXIF_ISO = 34855
EXIF_FOCAL = 37386


class Api:
    def __init__(self, root: str):
        self.root = S.resolve_root(root)
        self._tree: Optional[S.DirNode] = None
        self._flat: Optional[List[S.ImageItem]] = None
        self._report: Optional[dict] = None
        self._report_state = {"running": False, "done": False, "error": ""}
        self._probe_state = {"running": False, "done": False, "error": "", "tail": []}
        self._backup = B.BackupRunner(self.root)
        self._lock = threading.Lock()

    # ---------- 基础信息 ----------
    def boot(self) -> dict:
        tree = self.tree()
        items = self.flat()
        months = S.month_histogram(items)
        exts: Dict[str, int] = {}
        for it in items:
            exts[it.ext] = exts.get(it.ext, 0) + 1
        return {
            "ok": True,
            "title": APP_TITLE,
            "version": __version__,
            "root": self.root,
            "totalImages": len(items),
            "totalSize": sum(i.size for i in items),
            "totalSizeText": S.human_size(sum(i.size for i in items)),
            "months": months[:36],
            "exts": sorted(({"ext": k, "count": v} for k, v in exts.items()),
                           key=lambda x: -x["count"]),
            "tree": tree.to_dict(),
            "cacheDir": T.cache_dir(),
        }

    def tree(self) -> S.DirNode:
        if self._tree is None:
            self._tree = S.scan_tree(self.root)
        return self._tree

    def flat(self) -> List[S.ImageItem]:
        if self._flat is None:
            self._flat = list(S.iter_images(self.tree()))
        return self._flat

    # ---------- 目录列表 ----------
    def list_dir(self, path: str = "", page: int = 0, page_size: int = 120,
                 sort: str = "name") -> dict:
        target = path or self.root
        if not os.path.isdir(target):
            return {"ok": False, "error": "目录不存在：%s" % target}
        items = []
        try:
            with os.scandir(target) as it:
                for e in it:
                    try:
                        if not e.is_file(follow_symlinks=False) or not S.is_image_name(e.name):
                            continue
                        st = e.stat()
                        items.append(S.ImageItem(
                            path=e.path, name=e.name, size=st.st_size,
                            mtime=st.st_mtime, ext=os.path.splitext(e.name)[1].lower()))
                    except OSError:
                        continue
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

        items = _sort_items(items, sort)
        total = len(items)
        page = max(0, int(page))
        page_size = max(1, min(500, int(page_size)))
        chunk = items[page * page_size:(page + 1) * page_size]
        subdirs = []
        try:
            with os.scandir(target) as it:
                for e in it:
                    if not e.is_dir(follow_symlinks=False):
                        continue
                    if e.name.lower() in S.SKIP_DIRS:
                        continue
                    n, sz = self._count_dir(e.path)
                    if n:
                        subdirs.append({"path": e.path, "name": e.name, "total": n,
                                        "totalSizeText": S.human_size(sz)})
        except OSError:
            pass
        subdirs.sort(key=lambda d: (-d["total"], d["name"].lower()))
        return {
            "ok": True, "path": target, "total": total, "page": page,
            "pageSize": page_size, "subdirs": subdirs,
            "items": [i.to_dict() for i in chunk],
        }

    def list_month(self, month: str, sort: str = "time") -> dict:
        """列出某个年月（'YYYY-MM'）的全部图片，跨目录。"""
        if not month or len(month) != 7:
            return {"ok": False, "error": "月份格式应为 YYYY-MM"}
        items = [i for i in self.flat()
                 if datetime.datetime.fromtimestamp(i.mtime).strftime("%Y-%m") == month]
        items = _sort_items(items, sort or "time")
        return {"ok": True, "path": "", "month": month, "total": len(items),
                "items": [i.to_dict() for i in items]}

    def _count_dir(self, path: str):
        """目录下图片数/体积（走缓存树；树外目录现算）。"""
        m = self._dir_index()
        key = os.path.normcase(os.path.abspath(path))
        if key in m:
            return m[key]
        n, sz = 0, 0
        for dp, dns, fns in os.walk(path):
            dns[:] = [d for d in dns if d.lower() not in S.SKIP_DIRS]
            for fn in fns:
                if S.is_image_name(fn):
                    try:
                        sz += os.stat(os.path.join(dp, fn)).st_size
                        n += 1
                    except OSError:
                        pass
        return n, sz

    def _dir_index(self) -> Dict[str, tuple]:
        if not hasattr(self, "_index"):
            idx = {}
            for node in _walk_nodes(self.tree()):
                idx[os.path.normcase(os.path.abspath(node.path))] = (node.total, node.total_size)
            self._index = idx
        return self._index

    # ---------- 缩略图 / 预览 ----------
    def thumb(self, path: str, size: int = 220) -> dict:
        try:
            return {"ok": True, "src": T.thumb_data_uri(path, size=int(size))}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def preview(self, path: str) -> dict:
        if not os.path.isfile(path):
            return {"ok": False, "error": "文件不存在"}
        info = {"ok": True, "path": path, "name": os.path.basename(path),
                "sizeText": "", "mtimeText": "", "dims": "", "exif": []}
        try:
            st = os.stat(path)
            info["sizeText"] = S.human_size(st.st_size)
            info["mtimeText"] = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        except OSError:
            pass
        try:
            with Image.open(path) as im:
                info["dims"] = "%d x %d · %s" % (im.width, im.height, im.format or "")
                info["exif"] = _read_exif(im)
        except Exception as exc:
            info["error"] = "读图失败：%s" % exc
        try:
            info["src"] = T.preview_data_uri(path)
        except Exception as exc:
            info["src"] = ""
            info["error"] = "预览生成失败：%s" % exc
        return info

    # ---------- 分组建议 ----------
    def report(self) -> dict:
        """同步跑分组（前端放后台调用，跑完再取）。"""
        if self._report is not None:
            return self._report
        try:
            rep = G.build_report(self.flat())
            rep["ok"] = True
            self._report = rep
            return rep
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def report_async(self) -> dict:
        """先返回，后台线程算，前端轮询 report_poll()。"""
        with self._lock:
            if self._report is not None:
                return {"ok": True, "state": "done"}
            if self._report_state["running"]:
                return {"ok": True, "state": "running"}
            self._report_state = {"running": True, "done": False, "error": ""}

        def work():
            try:
                rep = G.build_report(self.flat())
                rep["ok"] = True
                self._report = rep
                self._report_state = {"running": False, "done": True, "error": ""}
            except Exception as exc:
                self._report_state = {"running": False, "done": False,
                                      "error": traceback.format_exc(limit=2)}

        threading.Thread(target=work, daemon=True, name="picshelf-report").start()
        return {"ok": True, "state": "running"}

    def report_poll(self) -> dict:
        if self._report is not None:
            return {"ok": True, "state": "done", "report": self._report}
        if self._report_state["running"]:
            return {"ok": True, "state": "running"}
        if self._report_state["error"]:
            return {"ok": False, "state": "error", "error": self._report_state["error"]}
        return {"ok": True, "state": "idle"}

    # ---------- 待删清单（唯一的写动作）----------
    def write_delete_list(self, paths: List[str], note: str = "") -> dict:
        """把用户明确勾选的路径写成「待删清单.txt」。不删任何文件。

        空选择绝不落盘：没勾任何一条时返回 ok=False，不创建也不覆盖清单。
        """
        paths = [p for p in (paths or []) if isinstance(p, str) and p.strip()]
        if not paths:
            return {"ok": False, "error": "还没勾选任何一条待删项，未写入清单"}
        out = os.path.join(self.root, "待删清单.txt")
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "# 图片架 待删清单",
            "# 生成时间：%s" % now,
            "# 根目录：%s" % self.root,
            "# 条数：%d" % len(paths),
            "# 说明：本清单只是文本，图片架不会删除任何文件。",
            "#       确认无误后请手动删除，或交给你自己写的脚本处理。",
        ]
        if note.strip():
            lines.append("# 备注：%s" % note.strip().replace("\n", " "))
        lines.append("")
        lines.extend(paths)
        try:
            with open(out, "w", encoding="utf-8-sig") as f:
                f.write("\n".join(lines) + "\n")
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "path": out, "count": len(paths)}

    # ---------- 备份到 Telegram（源图只读；只写 out/backup） ----------
    def backup_info(self) -> dict:
        cfg = B.detect_config()
        cfg["outDir"] = str(B.out_root(self.root))
        cfg["root"] = self.root
        cfg["probe"] = dict(self._probe_state)
        cfg["running"] = self._backup.running()
        return cfg

    def backup_probe(self) -> dict:
        """后台跑一次 cold-vault 的探活（握手 + session 是否已登录）。"""
        with self._lock:
            if self._probe_state["running"]:
                return {"ok": True, "state": "running"}
            self._probe_state = {"running": True, "done": False, "error": "", "tail": []}

        def work():
            cv = B.cold_vault_dir()
            if not cv:
                self._probe_state = {"running": False, "done": False,
                                     "error": "找不到 cold-vault", "tail": []}
                return
            r = B.probe(cv)
            self._probe_state = {"running": False, "done": bool(r.get("ok")),
                                 "error": r.get("error", ""), "tail": r.get("tail", [])}

        threading.Thread(target=work, daemon=True, name="picshelf-probe").start()
        return {"ok": True, "state": "running"}

    def backup_probe_poll(self) -> dict:
        return {"ok": True, **self._probe_state}

    def backup_start(self, sources: Optional[List[str]] = None, name: str = "",
                     volume_mb: int = 0, upload: bool = True) -> dict:
        """打包（+ 自动上传）。sources 为空时取整个根目录。"""
        srcs = [p for p in (sources or []) if isinstance(p, str) and p.strip()]
        if not srcs:
            srcs = [self.root]
        vol = int(volume_mb or 0) or int(B.detect_config().get("volumeMB") or B.DEFAULT_VOLUME_MB)
        return self._backup.start(srcs, name=name, volume_mb=vol, upload=bool(upload))

    def backup_poll(self) -> dict:
        return self._backup.poll()

    def backup_cancel(self) -> dict:
        return self._backup.cancel()

    def backup_open(self, path: str = "") -> dict:
        target = path or str(B.out_root(self.root))
        if os.path.isdir(target):
            return self.open_folder(target)
        return {"ok": False, "error": "目录不存在：%s" % target}

    # ---------- 杂项 ----------
    def open_folder(self, path: str) -> dict:
        """在资源管理器里定位这个文件（只读操作）。"""
        target = path if os.path.isdir(path or "") else os.path.dirname(path or "")
        if not target or not os.path.isdir(target):
            return {"ok": False, "error": "目录不存在"}
        try:
            os.startfile(target)   # noqa: S606 —— 只打开文件夹
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def purge_thumbs(self) -> dict:
        return {"ok": True, "removed": T.purge_cache()}


def _walk_nodes(node: S.DirNode):
    yield node
    for c in node.children:
        yield from _walk_nodes(c)


def _sort_items(items: List[S.ImageItem], sort: str) -> List[S.ImageItem]:
    items = list(items)
    if sort == "time":
        items.sort(key=lambda i: -i.mtime)
    elif sort == "time_asc":
        items.sort(key=lambda i: i.mtime)
    elif sort == "size":
        items.sort(key=lambda i: -i.size)
    else:
        items.sort(key=lambda i: i.name.lower())
    return items


def _exif_value_text(v) -> str:
    """把 EXIF 值转成界面文字：bytes 解码，有理数/浮点转小数，其它保持原样。"""
    if isinstance(v, bytes):
        v = v.decode("utf-8", "ignore")
    if isinstance(v, tuple) and len(v) == 2:
        try:
            num, den = v
            if den:
                return "%g" % (float(num) / float(den))
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            pass
    if isinstance(v, float):
        return "%g" % v
    return str(v).strip("\x00 \t\r\n")


def _read_exif(im) -> List[dict]:
    """读看图详情的 EXIF：顶层 IFD0 + Exif 子 IFD(0x8769) 合并，子 IFD 优先。

    Pillow 的 ex.get(tag) 只查顶层；标准相机的 DateTimeOriginal、ISO、FNumber、
    ExposureTime、FocalLength 等在子 IFD，必须用 ex.get_ifd(0x8769) 才能读到。
    旧文件把标签写在顶层时仍会回退读到（保留兼容）。
    """
    out: List[dict] = []
    try:
        ex = im.getexif()
        if not ex:
            return out
        tags = G.merged_exif(ex)
        want = [
            (EXIF_DATETIME_ORIGINAL, "拍摄时间"),
            (EXIF_DATETIME_DIGITIZED, "数字化时间"),
            (EXIF_DATETIME, "文件内时间"),
            (EXIF_MAKE, "相机厂商"),
            (EXIF_MODEL, "机型"),
            (EXIF_ISO, "ISO"),
            (EXIF_FNUMBER, "光圈"),
            (EXIF_EXPOSURE, "曝光"),
            (EXIF_FOCAL, "焦距"),
        ]
        for tag, label in want:
            v = tags.get(tag)
            if v in (None, "", b""):
                continue
            text = _exif_value_text(v)
            if text:
                out.append({"label": label, "value": text})
    except Exception:
        pass
    return out
