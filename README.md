# 图片架 PicShelf

打开就能按文件夹/时间看图，能圈出该删的那几张。**不做图库管理**（不导入、不打标签、不评分、不联网）。

## 这是什么

给「硬盘里堆了几千张图、想筛掉重复的」人用的**看图台**：左边目录树 + 右边缩略图网格，也能按年月横着看整库；
觉得重复的勾上，程序给你写一份 `待删清单.txt`。

- Windows 上是个**双击即用**的窗口程序（Python + pywebview 装进 WebView2 原生窗口，不是「起个本地服务再拉浏览器」那套），不用装 Python、不用装依赖。
- **一行删除代码都没有**：没有删除、没有移动、没有改名，连回收站都不碰。它只负责**告诉你哪几张重复**，删不删、怎么删由你自己动手。
  整程序唯一的写操作，是往图片库根目录写一个 `待删清单.txt`。
- 不联网、不上传、不打标签、不做导入。你的图只在本地被读。

## 下载

[![最新版](https://img.shields.io/github/v/release/HokleinDelrin/hd-picshelf?label=%E6%9C%80%E6%96%B0%E7%89%88&color=2ea44f)](https://github.com/HokleinDelrin/hd-picshelf/releases/latest)
[![下载量](https://img.shields.io/github/downloads/HokleinDelrin/hd-picshelf/total?label=%E4%B8%8B%E8%BD%BD&color=1f6feb)](https://github.com/HokleinDelrin/hd-picshelf/releases)

**Windows 解压即用**（不用装 Python、不用装依赖）：

| 下载 | 大小 | 内容 |
|---|---|---|
| [picshelf-windows-v1.0.0.zip](https://github.com/HokleinDelrin/hd-picshelf/releases/download/v1.0.0/picshelf-windows-v1.0.0.zip) | 33.1 MB | 解压得到一个 `PicShelf\` 文件夹，里面有 `PicShelf.exe`（7.9 MB）和 `_internal\` |

其他版本见 [Releases](https://github.com/HokleinDelrin/hd-picshelf/releases)。

> **别只把 exe 拖出来用**：这是 onedir 打包，`_internal\` 是运行库，缺了打不开。要挪位置就整个文件夹一起挪。
> 杀软对 PyInstaller 程序偶尔误报，把整个文件夹加白名单即可（源码全在这，可自己打包复现）。

## 怎么用

1. 解压，双击 **`PicShelf.exe`**。默认打开系统「图片」文件夹；要指向别的库：命令行 `PicShelf.exe --root "D:\Pictures"`，
   或设环境变量 `PIC_SHELF_ROOT`。
2. 左栏是**文件夹树**（每层带图片数），右边是**缩略图网格**；点「按年月」里的某个月，就跨目录看那个月的全部图。
   点图看大图 + EXIF（拍摄时间 / 机型 / ISO / 光圈 / 曝光 / 焦距）。
3. 点顶栏「**找重复 / 找连拍**」→ 三档只读建议（重名 / 极相似 / 连拍）→ 勾你想删的 → **生成 `待删清单.txt`**，
   写在当前打开的库的根目录。清单只是清单，程序不替你删任何东西。

## 截图或界面说明

![界面](docs/gui-01-main.png)

- **顶栏**：左边「图片架 18 张 · 224 KB」是本库总数；右边依次是文件名筛选框、排序（名称 / 时间 / 大小）、
  `找重复 / 找连拍`、`备份`、`重扫`。
- **左栏**：`文件夹` = 目录树（每层带图片数）；`按年月` = 跨目录的月份列表。
- **中间**：缩略图网格，每张左上角一个勾选框，勾完再去点分组/清单按钮。
- 图里的示例图是临时生成的色块，不是任何人的真实图库。

## 为什么做这个

本机已装的看图工具是 **HoneyView 5.53**（绿色版，装在软件盘，`.jpg/.png/.webp` 默认关联都指向它）。
它是「看图器」：一次看一张、按文件夹顺序翻页，没有目录树 + 网格总览，没有按时间/重名的分组，
看不到全库有几张、哪几张是重复的。

用户的图库约 **6713 张 / 27.2 GB**，其中 6219 张在一个 Galgame 图集里。
真正的需求是**总览 + 找重复 + 出一份待删清单**，看图器给不了，所以自建。

## 现在能干什么

- 首屏：左边目录树（带每层图片数）+ 右边缩略图网格；根目录只有子文件夹时自动进入图片最多的那个
- 「按年月」第二栏：点某个月直接看那个月的全部图（跨目录）
- 点图看大图 + EXIF 拍摄时间/机型/ISO/光圈/曝光/焦距
- 排序（名称 / 时间新→旧 / 大小大→小）、按文件名即时筛选、滚到底自动续拉（501 张以上）
- 「找重复 / 找连拍」：三档只读建议 —— 重名、极相似、连拍；勾选后**只生成** `待删清单.txt`
- **没有任何删除 / 移动 / 改名功能**，一行都没有

## 从源码跑（开发态）

```bat
:: 开发态
python main.py --root "D:\Pictures"

:: 自己打包（PyInstaller onedir，产物目录用 -Dest 指定，默认 %USERPROFILE%\PicShelf）
pwsh -File build.ps1 -Dest "D:\Apps\PicShelf"
```

## 判据（用了就知道准不准）

对一个 6713 张 / 27.2 GB 的真实图库实测：

| 项 | 数值 |
|---|---|
| 扫描建树 | 6713 张 / 27.2 GB，耗时 0.4 s |
| 全库分组 | 3.2 s |
| 重名 | 38 组（跨目录同名 + 同大小 + 同 sha1） |
| 极相似 | 66 组（同目录同内容不同名） |
| 连拍 | 13 组（有 EXIF 拍摄时间 + 时间相邻 + 同尺寸） |
| 建议删合计 | 138 个 / 451 MB |

## 目录

```
main.py               入口（--root / --debug / --version），窗口标题「图片架」
picshelf/scan.py      目录扫描：只读文件名/大小/时间，剪掉无图分支
picshelf/thumbs.py    缩略图 + 预览，Pillow 生成、磁盘缓存（键含 mtime/size）
picshelf/groups.py    三种粗分组 + 文件头 sha1 指纹
picshelf/api.py       pywebview js_api 层；写动作只有 write_delete_list() 和备份
picshelf/backup.py    备份：zip + manifest.json（逐张 sha256）+ 分卷 + 调 cold-vault 上传
picshelf/assets/      index.html（全部界面，无外部依赖）
tests/                32 个用例（其中备份 10 项）
tools/gen_icon.py     生成 assets/app.ico
build.ps1             PyInstaller onedir → 复制到 -Dest 目录（默认 %USERPROFILE%\PicShelf）
e2e_check.py          真开窗口自检（标题/首屏/续拉/js_api），自己关掉
e2e_backup.py         真开窗口自检备份面板（配置/来源/勾选角标），不发起上传
```

## 备份到 Telegram（可选，复用外部上传脚本）

> 这节是**可选功能**：本仓库不含上传脚本本身（上传走作者本机另一个项目的 `scripts/tg_upload.py`）。
> 你手上没有它也没关系——程序会退化成「打包到 `out\backup\<包名>\` + 生成 `双击上传.cmd`」的半自动模式，
> 自己拿 Telegram 客户端把包传上去同样成立。打包、清单、分卷这些都不依赖网络。

工具栏「备份」→ 勾来源（当前目录 / 网格里勾的图 / 子文件夹）→「开始备份」。

- **只复制/打包**：不删、不移、不用压缩包替换原图；写入位置只有 `<根目录>\out\backup\<包名>\`。
- **「待删清单.txt」与备份互不触发**：备份不改清单，写清单不动包
  （`test_delete_list_and_backup_do_not_touch_each_other`）。
- 包内容：`payload.zip`（ZIP_STORED —— 图片本来压不动，别拿 27 GB 去换 2%）
  + `manifest.json`：`count` 张数 / `bytes` 总大小 / `files[].sha256` 逐张 + `filesDigest`
  / `zip.sha256` / `volumes[]`（卷号 + 总卷数 + 每卷 sha256）。
- 上传**复用 cold-vault**：`scripts/tg_upload.py up --bundle <包> --chat me --plain --include payload.zip*`
  —— 代理、session、限流重试、`telegram.json` 记账全走它，本项目没有第二套上传代码。

### 两种模式

| 模式 | 触发条件 | 行为 |
|---|---|---|
| **自动** | `TG_API_ID`/`TG_API_HASH` 在 + `cold-vault/state/tg.session` 在 + 跑得动 telethon | 后台打包 → 分卷 → 上传；进度条 + 取消；结果回显卷名与 message_id |
| **半自动** | 上面任一条缺（界面写明缺哪条） | 打包到 `out\backup\<包名>\` 并生成 `双击上传.cmd`，双击它上传 |

「探活」按钮会真跑一次 `tg_upload.py probe`（握手 + session 是否已登录），过了才敢写「自动可用」。

### 分卷

- 默认 **1900 MB/卷**（沿用 cold-vault 的 `DEFAULT_VOLUME`，卡在 Telegram 免费账号 2 GB 线下），界面可改。
- 超上限就按字节切 `payload.zip.001/002/…`；拼回去的 sha256 与整包一致
  （`test_oversize_is_split_into_volumes`）。整包切完即删，只留卷。
- **不需要 50 MB 分卷**：走的是 MTProto 用户会话（单文件上限 3.9 GB），不是 Bot API。
  真要压到 45 MB，把「分卷上限」填 45 即可。

### 凭据

只从 cold-vault 既有配置读（`TG_API_ID`/`TG_API_HASH` 环境变量或 `state/telegram.json`），
**不写进代码、不进日志、不进清单**。

### 实测（2026-11-19）

真跑一遍：`probe` → `已授权=True（id 6977395914）`；3 张图 → `payload.zip` + `manifest.json`
→ Saved Messages `msg#152` / `msg#153`，日志末行「上传 picshelf-smoke → me，共 2 个文件」。
即**全自动这条路是通的**，没有人工确认步骤。

## 测试

```bat
python -m pytest tests -q
```

## 待办

- [ ] 连拍阈值（1.0 s / 至少 3 张）对真实相机连拍是否合适，等有手机照片进库后再校
- [ ] 年月视图目前按 mtime；相机照片应优先用 EXIF 拍摄时间（`groups.exif_time` 已有）
