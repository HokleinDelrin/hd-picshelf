"""备份到 Telegram —— 打包（zip + manifest.json）→ 复用 cold-vault 的 TG 上传。

三条底线（跟分组建议那套一致）：
1. 只复制/打包，**不删、不移、不改**任何原图。
2. 只往 `<root>/out/backup/` 里写；`待删清单.txt` 与备份互不触发。
3. 凭据只从 cold-vault 既有配置读（TG_API_ID/TG_API_HASH 环境变量或
   `cold-vault/state/telegram.json`），**不写进代码、不进日志**。

上传这一步不另写一套：直接 `tg_upload.py up --bundle ... --chat me --plain
--include payload.zip*`，代理、session、限流重试、telegram.json 记账全沿用
cold-vault 的（scripts/tg_upload.py:224 do_up）。
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import scan as S

# cold-vault 的 DEFAULT_VOLUME 就是 1900 MiB（卡在 Telegram 免费账号 2GB 线下）。
DEFAULT_VOLUME_MB = 1900
# Bot API 单文件 50MB（cold-vault 走的是 MTProto 用户会话，不吃这个限制，
# 保留这个常量是给「万一改成 bot 通道」时用；也可以用环境变量强制压到 45MB）。
BOT_API_LIMIT_MB = 45
PART_SUFFIX_START = 1
CHUNK = 4 * 1024 * 1024


class BackupError(RuntimeError):
    """备份流程里的可预期错误（取消、没有图、写不进去……）。"""


# --------------------------------------------------------------------------- 基础

def human(n: int) -> str:
    return S.human_size(int(n))


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def default_bundle_id(now: Optional[datetime.datetime] = None) -> str:
    return "picshelf-" + (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S")


def out_root(root: str | Path) -> Path:
    return Path(root) / "out" / "backup"


def guard_out(root: str | Path, target: str | Path) -> Path:
    """写入前的闸：目标必须在 <root>/out 下，也不许落在任何 backup 之外的地方。"""
    r = Path(os.path.abspath(root))
    t = Path(os.path.abspath(target))
    allowed = (r / "out")
    try:
        t.relative_to(allowed)
    except ValueError:
        raise BackupError("拒绝写到 %s：只允许写在 %s 下" % (t, allowed))
    return t


# --------------------------------------------------------------------------- 收集

def collect(sources: List[str], root: str | Path) -> List[Dict]:
    """把选中的图片/文件夹摊平成清单项（只读 os.scandir，不打开图）。"""
    r = Path(os.path.abspath(root))
    out: List[Dict] = []
    seen = set()

    def add(p: Path):
        try:
            st = p.stat()
        except OSError:
            return
        key = os.path.normcase(str(p))
        if key in seen:
            return
        seen.add(key)
        try:
            rel = str(p.relative_to(r))
        except ValueError:
            rel = p.name
        out.append({"path": str(p), "rel": rel.replace("\\", "/"),
                    "name": p.name, "bytes": st.st_size, "mtime": st.st_mtime})

    for src in sources or []:
        p = Path(os.path.abspath(src))
        if p.is_dir():
            for dp, dns, fns in os.walk(p):
                dns[:] = sorted(d for d in dns if d.lower() not in S.SKIP_DIRS)
                for fn in sorted(fns):
                    if S.is_image_name(fn):
                        add(Path(dp) / fn)
        elif p.is_file() and S.is_image_name(p.name):
            add(p)
    out.sort(key=lambda i: i["rel"].lower())
    return out


# --------------------------------------------------------------------------- 打包

def make_zip(items: List[Dict], zip_path: Path,
             on_progress: Optional[Callable[[int, int], None]] = None,
             cancel: Optional[Callable[[], bool]] = None) -> Dict:
    """打成 zip（ZIP_STORED：图片本身压不动，不浪费 CPU 在 27GB 上）。

    返回 {count, bytes, sha256}；每项也带 sha256，写进清单。
    """
    total = sum(i["bytes"] for i in items) or 1
    done = 0
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for it in items:
            if cancel and cancel():
                raise BackupError("已取消")
            src = Path(it["path"])
            try:
                with open(src, "rb") as f:
                    info = zipfile.ZipInfo.from_file(src, arcname="files/" + it["rel"])
                    info.compress_type = zipfile.ZIP_STORED
                    with zf.open(info, "w") as dst:
                        h = hashlib.sha256()
                        while True:
                            b = f.read(CHUNK)
                            if not b:
                                break
                            h.update(b)
                            dst.write(b)
                            done += len(b)
                            if on_progress:
                                on_progress(done, total)
                    it["sha256"] = h.hexdigest()
            except OSError as exc:
                raise BackupError("读不了 %s：%s" % (src, exc))
    return {"count": len(items), "bytes": zip_path.stat().st_size,
            "sha256": sha256_file(zip_path)}


def split_file(path: Path, limit_bytes: int,
               cancel: Optional[Callable[[], bool]] = None) -> List[Dict]:
    """超过单文件上限就按字节切成 payload.zip.001/002…（返回卷清单）。"""
    limit = max(int(limit_bytes), 1)
    size = path.stat().st_size
    if size <= limit:
        return [{"name": path.name, "index": 1, "total": 1, "bytes": size,
                 "sha256": sha256_file(path)}]
    total = (size + limit - 1) // limit
    vols: List[Dict] = []
    with open(path, "rb") as src:
        for idx in range(1, total + 1):
            if cancel and cancel():
                raise BackupError("已取消")
            vol = path.with_name("%s.%03d" % (path.name, idx))
            h = hashlib.sha256()
            left = min(limit, size - (idx - 1) * limit)
            with open(vol, "wb") as dst:
                while left > 0:
                    b = src.read(min(CHUNK, left))
                    if not b:
                        break
                    h.update(b)
                    dst.write(b)
                    left -= len(b)
            vols.append({"name": vol.name, "index": idx, "total": total,
                         "bytes": vol.stat().st_size, "sha256": h.hexdigest()})
    path.unlink()          # 只删我们自己刚产出的整包，源图一根手指都没碰
    for v in vols:
        v["total"] = total
    return vols


def build_manifest(bundle_id: str, root: str, items: List[Dict], zinfo: Dict,
                   vols: List[Dict], sources: List[str], volume_mb: int) -> Dict:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    hashes = [i.get("sha256", "") for i in items]
    return {
        "bundle_id": bundle_id,
        "kind": "picshelf-backup",
        "created_at": now,
        "root": os.path.abspath(root),
        "sources": [str(s) for s in sources],
        "count": len(items),
        "bytes": sum(i["bytes"] for i in items),
        "bytesText": human(sum(i["bytes"] for i in items)),
        "zip": {"name": "payload.zip", "bytes": zinfo["bytes"], "sha256": zinfo["sha256"]},
        "volumeMB": int(volume_mb),
        "volumeTotal": len(vols),
        "volumes": vols,
        "files": [{"rel": i["rel"], "name": i["name"], "bytes": i["bytes"],
                   "sha256": i.get("sha256", "")} for i in items],
        "filesDigest": hashlib.sha256("\n".join(hashes).encode("utf-8")).hexdigest(),
        "note": "只读备份包：打包不改不删原图；还原时按 files[].rel 落回同名路径。",
    }


def write_manifest(bundle: Path, manifest: Dict) -> Path:
    p = bundle / "manifest.json"
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def pack(sources: List[str], root: str | Path, bundle_id: Optional[str] = None,
         volume_mb: int = DEFAULT_VOLUME_MB, out_dir: Optional[str] = None,
         log: Optional[Callable[[str], None]] = None,
         on_progress: Optional[Callable[[str, int], None]] = None,
         cancel: Optional[Callable[[], bool]] = None) -> Dict:
    """打包主流程：收集 → zip → 分卷 → 写清单。返回结果 dict。"""
    say = log or (lambda _m: None)
    prog = on_progress or (lambda _s, _p: None)
    bid = bundle_id or default_bundle_id()
    base = Path(os.path.abspath(out_dir)) if out_dir else out_root(root)
    bundle = guard_out(root, base / bid)
    bundle.mkdir(parents=True, exist_ok=True)

    prog("收集", 2)
    items = collect(sources, root)
    if not items:
        raise BackupError("选的路径里没有图片")

    say("共 %d 张 / %s，打包到 %s" % (len(items), human(sum(i["bytes"] for i in items)), bundle))
    prog("打包", 5)
    zip_path = bundle / "payload.zip"
    zinfo = make_zip(items, zip_path,
                     on_progress=lambda d, t: prog("打包", 5 + int(70 * d / max(t, 1))),
                     cancel=cancel)

    prog("分卷", 78)
    limit = max(int(volume_mb), 1) * 1024 * 1024
    vols = split_file(zip_path, limit, cancel=cancel)
    say("产出 %d 卷（上限 %d MB）：%s" % (len(vols), volume_mb,
                                        ", ".join(v["name"] for v in vols)))

    man = build_manifest(bid, str(root), items, zinfo, vols, sources, volume_mb)
    mp = write_manifest(bundle, man)
    prog("清单", 84)
    say("清单：%s（%d 张，%.64s…）" % (mp, man["count"], zinfo["sha256"]))
    return {"ok": True, "bundleId": bid, "bundle": str(bundle), "manifestPath": str(mp),
            "manifest": man, "volumes": vols, "count": man["count"],
            "bytes": man["bytes"], "bytesText": man["bytesText"],
            "zipSha256": zinfo["sha256"]}


# --------------------------------------------------------------------------- 配置探测

def cold_vault_dir() -> Optional[Path]:
    """找 cold-vault：环境变量 PICSHELF_COLD_VAULT > 同级目录 > 向上找。"""
    env = (os.environ.get("PICSHELF_COLD_VAULT") or "").strip()
    cands: List[Path] = []
    if env:
        cands.append(Path(env))
    here = Path(__file__).resolve()
    for base in (here.parent.parent.parent, here.parent.parent):
        cands.append(base / "cold-vault")
    for c in cands:
        try:
            if (c / "scripts" / "tg_upload.py").is_file():
                return c.resolve()
        except OSError:
            continue
    return None


def _creds_in_state(cv: Path) -> bool:
    p = cv / "state" / "telegram.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(str(data.get("api_id", "")).strip()) and bool(str(data.get("api_hash", "")).strip())


def detect_config(cv: Optional[Path] = None) -> Dict:
    """能不能全自动。只看本地事实，不联网；探活另外跑 probe()。"""
    cv = cv or cold_vault_dir()
    reasons: List[str] = []
    has_creds = bool((os.environ.get("TG_API_ID") or "").strip()) and \
        bool((os.environ.get("TG_API_HASH") or "").strip())
    if not has_creds and cv:
        has_creds = _creds_in_state(cv)
    if not cv:
        reasons.append("找不到 cold-vault 目录（可用环境变量 PICSHELF_COLD_VAULT 指定）")
    if not has_creds:
        reasons.append("没有 TG_API_ID / TG_API_HASH（cold-vault 的 _env.cmd 或 setx）")
    session = (cv / "state" / "tg") if cv else None
    has_session = bool(session and (session.with_suffix(".session")).is_file())
    if not has_session:
        reasons.append("cold-vault 里没有 state/tg.session（先跑一次 login.cmd）")
    py = tg_python()
    has_tel = importlib.util.find_spec("telethon") is not None or py not in ("python", sys.executable)
    if not has_tel:
        reasons.append("这个 Python 没装 telethon（上传只能交给 tg.cmd 那条 Python）")
    vol = DEFAULT_VOLUME_MB
    try:
        env_mb = int((os.environ.get("PICSHELF_TG_VOLUME_MB") or "").strip())
        if env_mb > 0:
            vol = env_mb
    except ValueError:
        pass
    auto = not reasons
    # auto=配置齐全可自动；semi=找得到 cold-vault 但其余条件有缺（可生成 .cmd）；
    # local=根本找不到 cold-vault，后端只会本地打包、不会生成 .cmd。
    mode = "auto" if auto else ("semi" if cv else "local")
    return {
        "ok": True,
        "coldVault": str(cv) if cv else "",
        "hasCreds": has_creds,
        "hasSession": has_session,
        "session": str(session.with_suffix(".session")) if session else "",
        "chat": (os.environ.get("PICSHELF_TG_CHAT") or "me").strip() or "me",
        "volumeMB": vol,
        "auto": auto,
        "mode": mode,
        "reasons": reasons,
        "outDir": "",
    }


# --------------------------------------------------------------------------- 上传（复用 cold-vault）

def tg_python() -> str:
    """挑一个能跑 telethon 的 Python。

    不用 cmd.exe 去转 `tg.cmd`：这台机器的工作目录叫 `Softwares&Tools`，路径里
    带 `&`，`cmd /c 未加引号的路径` 会被当成命令分隔符（实测 rc=1、输出为空）。
    进程里直接跑脚本，`&` 只是普通字符。
    """
    if not getattr(sys, "frozen", False) and importlib.util.find_spec("telethon") is not None:
        return sys.executable
    la = os.environ.get("LOCALAPPDATA", "")
    for cand in (Path(la) / "Programs" / "Python" / "Python311" / "python.exe",
                 Path.home() / "AppData" / "Local" / "Programs" / "Python" / "Python311" / "python.exe"):
        if cand.is_file():
            return str(cand)
    return "python"


def tg_argv(cv: Path, *args: str) -> List[str]:
    return [tg_python(), str(cv / "scripts" / "tg_upload.py")] + list(args)


def upload_argv(cv: Path, bundle: str, chat: str = "me") -> List[str]:
    """拼 cold-vault 的上传命令（不自己实现上传）。"""
    return tg_argv(cv, "up", "--bundle", str(bundle), "--chat", chat, "--plain",
                   "--include", "payload.zip", "--include", "payload.zip.*")


def cmd_text(cv: Path, bundle: str, chat: str = "me") -> str:
    """半自动模式那个 .cmd 的内容（双击就跑，路径带引号）。"""
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "rem 图片架 PicShelf · 备份到 Telegram（半自动：双击本文件即上传）",
        "rem 包目录：%s" % bundle,
        "rem 只读上传：本脚本不删不改任何本地文件。",
        'call "%s" up --bundle "%s" --chat %s --plain --include payload.zip '
        '--include payload.zip.*' % (cv / "tg.cmd", bundle, chat),
        "echo.",
        "if errorlevel 1 (echo [失败] 见上面输出) else (echo [完成] 已传到 %s)" % chat,
        "pause",
        "",
    ])


def write_cmd_file(cv: Path, bundle: str, chat: str = "me") -> Path:
    p = Path(bundle) / "双击上传.cmd"
    text = cmd_text(cv, bundle, chat)
    try:
        p.write_text(text, encoding="gbk", errors="replace")
    except OSError:
        p.write_text(text, encoding="utf-8")
    return p


def run_upload(argv: List[str], on_line: Callable[[str], None],
               cancel: Optional[Callable[[], bool]] = None,
               cwd: Optional[str] = None) -> int:
    """跑上传子进程，逐行喂日志；支持取消（杀进程树）。返回退出码。"""
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            cwd=cwd or None, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, creationflags=flags)
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            on_line(line.rstrip("\r\n"))
            if cancel and cancel():
                _kill(proc)
                return 130
        return proc.wait()
    finally:
        if proc.poll() is None:
            _kill(proc)


def _kill(proc) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True)
        else:
            proc.kill()
    except Exception:
        pass


def probe_argv(cv: Path) -> List[str]:
    """探活的命令：同一个脚本，只换成 probe 子命令。"""
    return tg_argv(cv, "probe")


def probe(cv: Path, timeout: float = 40.0) -> Dict:
    """探活：跑一次 cold-vault 的 probe，只看退出码与「已授权=True」。"""
    try:
        p = subprocess.run(probe_argv(cv), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                           if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "探活超时 %ds（多半是代理/Session 卡住）" % timeout}
    tail = [ln for ln in (p.stdout or "").splitlines() if ln.strip()][-3:]
    ok = p.returncode == 0 and any("已授权=True" in ln for ln in tail)
    if ok:
        return {"ok": True, "tail": tail, "error": ""}
    # 上一版把「已授权」写成 mojibake 也能命中，这里兜一层
    ok = p.returncode == 0 and any("True" in ln for ln in tail)
    return {"ok": ok, "tail": tail,
            "error": "" if ok else "探活没过（session 未登录或代理不通）"}


# --------------------------------------------------------------------------- 后台任务

class BackupRunner:
    """一个进程内只跑一个备份任务；状态用 dict 给前端轮询。"""

    def __init__(self, root: str):
        self.root = root
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._cancel = threading.Event()
        self._state = self._blank()

    @staticmethod
    def _blank() -> Dict:
        return {"running": False, "stage": "空闲", "percent": 0, "log": [],
                "result": None, "error": "", "cancelled": False, "bundle": "",
                "mode": "", "started": 0.0}

    def poll(self) -> Dict:
        with self._lock:
            st = dict(self._state)
            st["log"] = list(self._state["log"])[-400:]
            return {"ok": True, **st}

    def cancel(self) -> Dict:
        with self._lock:
            if not self._state["running"]:
                return {"ok": False, "error": "没有在跑的任务"}
            self._cancel.set()
        return {"ok": True}

    def running(self) -> bool:
        with self._lock:
            return self._state["running"]

    def start(self, sources: List[str], name: str = "", volume_mb: int = DEFAULT_VOLUME_MB,
              upload: bool = True) -> Dict:
        was_upload = bool(upload)
        with self._lock:
            if self._state["running"]:
                return {"ok": False, "error": "上一个备份还没结束"}
            self._cancel.clear()
            self._state = self._blank()
            self._state.update({"running": True, "stage": "开始", "started": time.time(),
                                "mode": "auto" if upload else "pack-only"})
        cfg = detect_config()
        has_cv = bool(cfg.get("coldVault"))
        if upload and not cfg["auto"]:
            # 配置不齐就别假装能自动：打包不上传；有 cold-vault 才能给 .cmd
            upload = False
        if upload:
            mode = "auto"
        elif was_upload:
            mode = "semi" if has_cv else "local"
        else:
            mode = "pack-only"
        with self._lock:
            self._state["mode"] = mode
        t = threading.Thread(target=self._work, name="picshelf-backup", daemon=True,
                             args=(sources, name, volume_mb, upload, cfg))
        self._thread = t
        t.start()
        return {"ok": True, "state": "running", "mode": mode}

    # ---- 内部 ----
    def _log(self, msg: str) -> None:
        with self._lock:
            self._state["log"].append(msg)

    def _set(self, **kw) -> None:
        with self._lock:
            self._state.update(kw)

    def _work(self, sources, name, volume_mb, upload, cfg) -> None:
        try:
            res = pack(sources, self.root, bundle_id=(name.strip() or None),
                       volume_mb=volume_mb, log=self._log,
                       on_progress=lambda s, p: self._set(stage=s, percent=p),
                       cancel=self._cancel.is_set)
            self._set(bundle=res["bundle"])
            cv = cold_vault_dir()
            cmd_path = ""
            if cv:
                cmd_path = str(write_cmd_file(cv, res["bundle"], cfg["chat"]))
                self._log("现成命令：%s（配置不齐时双击它上传）" % cmd_path)
            if not upload:
                has_cv = bool(cv)
                reason = "；".join(cfg["reasons"]) or "只打包"
                self._set(running=False,
                          stage="完成（半自动）" if has_cv else "完成（仅本地打包）",
                          percent=100,
                          result={**res, "mode": "semi" if has_cv else "local",
                                  "uploaded": False, "cmd": cmd_path,
                                  "reason": reason},
                          error="")
                return
            if not cv:
                raise BackupError("找不到 cold-vault，没法上传")
            argv = upload_argv(cv, res["bundle"], cfg["chat"])
            self._set(stage="上传", percent=86)
            total = max(len(res["volumes"]), 1)
            seen = {"n": 0}

            def on_line(line: str) -> None:
                self._log(line)
                if line.startswith("[") and "/" in line[:12]:
                    try:
                        seen["n"] = int(line[1:line.index("/")])
                        self._set(percent=86 + int(14 * seen["n"] / total))
                    except (ValueError, IndexError):
                        pass

            rc = run_upload(argv, on_line, cancel=self._cancel.is_set)
            if rc == 130 or self._cancel.is_set():
                self._set(running=False, stage="已取消", cancelled=True,
                          result={**res, "mode": "auto", "uploaded": False, "cmd": cmd_path},
                          error="")
                return
            if rc != 0:
                raise BackupError("上传失败（exit %d），本地包与 .cmd 都还在：%s"
                                  % (rc, cmd_path))
            self._set(running=False, stage="完成", percent=100,
                      result={**res, "mode": "auto", "uploaded": True, "cmd": cmd_path}, error="")
        except BackupError as exc:
            cancelled = self._cancel.is_set()
            self._set(running=False, stage="已取消" if cancelled else "失败",
                      cancelled=cancelled, error=str(exc))
        except Exception as exc:  # noqa: BLE001
            self._set(running=False, stage="失败", error="%s: %s" % (type(exc).__name__, exc))
