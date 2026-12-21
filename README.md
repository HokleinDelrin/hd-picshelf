# 图片架 PicShelf

当前版本：**1.0.1**（2026-12-21）。

打开就能按文件夹/时间看图，能圈出该删的那几张。**不做图库管理**（不导入、不打标签、不评分；看图不联网，可选备份上传见下）。

## 这是什么

给「硬盘里堆了几千张图、想筛掉重复的」人用的**看图台**：左边目录树 + 右边缩略图网格，也能按年月横着看整库；
打开「找重复 / 找连拍」，程序把建议删除的重复/连拍项列出来（**默认全部不勾**）；你自己勾选要删的项之后，它才给你写一份 `待删清单.txt`。

- Windows 上是个**双击即用**的窗口程序（Python + pywebview 装进 WebView2 原生窗口，不是「起个本地服务再拉浏览器」那套），不用装 Python、不用装 Python 依赖；系统需已装 Microsoft Edge WebView2 Runtime（见「下载」）。
- **对你的原图一行删除代码都没有**：没有删除、没有移动、没有改名，连回收站都不碰。它只负责**告诉你哪几张重复**，删不删、怎么删由你自己动手。
- **它会写什么**：核心看图/分组对图片库只往根目录写一个 `待删清单.txt`；启动和看图时还会在本地缓存目录写缩略图缓存（默认 `%LOCALAPPDATA%\PicShelf\thumbs`，可用 `PIC_SHELF_CACHE` 指定；不可写时回退到程序旁的 `thumbs` 或临时目录。启动时就会探测该目录，看图时写入 jpg，点「重扫」会清掉这份缓存）。只有你主动点「备份」时，才写 `<根目录>\out\backup\<包名>\` 下的 `payload.zip`（超过单卷上限时切成 `payload.zip.001…` 分卷）、`manifest.json`，找得到外部 cold-vault 时还会生成 `双击上传.cmd`。原图始终只读。
- 核心看图/分组不联网、不上传、不打标签、不做导入，你的图只在本地被读。只有你主动用备份的自动上传、且本机已配置外部的 cold-vault 上传脚本与凭据时，才会联网把备份包传到你的 Telegram。

## 下载

[![最新版](https://img.shields.io/github/v/release/HokleinDelrin/hd-picshelf?label=%E6%9C%80%E6%96%B0%E7%89%88&color=2ea44f)](https://github.com/HokleinDelrin/hd-picshelf/releases/latest)
[![下载量](https://img.shields.io/github/downloads/HokleinDelrin/hd-picshelf/total?label=%E4%B8%8B%E8%BD%BD&color=1f6feb)](https://github.com/HokleinDelrin/hd-picshelf/releases)

**Windows 解压即用**（不用装 Python、不用装 Python 依赖；系统需已装 WebView2 Runtime，见下）：

| 下载 | 大小 | 内容 |
|---|---|---|
| [picshelf-windows-v1.0.1.zip](https://github.com/HokleinDelrin/hd-picshelf/releases/download/v1.0.1/picshelf-windows-v1.0.1.zip) | 32.9 MB（34,504,266 字节） | 解压得到一个 `PicShelf\` 文件夹，里面有 `PicShelf.exe`（8,294,781 字节，约 7.9 MB）和 `_internal\` |

SHA-256（`picshelf-windows-v1.0.1.zip`）：`a29497f516f3e71561b95f4c787a3349198c01aae2b499576c6c02ff36c30247`。

其他版本见 [Releases](https://github.com/HokleinDelrin/hd-picshelf/releases)；变更记录见 [CHANGELOG.md](CHANGELOG.md)。

### 系统要求

- **Windows 10/11 x64**。发布包是 x64 的 onedir 程序，自带 Python 3.11 和所需的 Python 依赖，不用另装 Python、Pillow 等。
- **需要系统已安装 Microsoft Edge WebView2 Runtime（Evergreen）**。界面跑在 WebView2 原生窗口里；发布包只带 WebView2 的加载器与托管封装（`WebView2Loader.dll`、`Microsoft.Web.WebView2.*.dll`），**不含也不安装** Evergreen Runtime。Windows 11 和多数保持更新的 Windows 10 已自带；如果缺失，本包不包含也不会安装它，请从微软官方下载页安装：[Microsoft Edge WebView2 下载页](https://developer.microsoft.com/microsoft-edge/webview2/)。
- 缺少 WebView2 Runtime 时，pywebview 可能回退到旧的 MSHTML 引擎，界面可能显示异常或无法操作（具体表现未在未安装 Runtime 的干净机器上实测）；遇到这种情况请先安装 WebView2 Runtime。

> **别只把 exe 拖出来用**：这是 onedir 打包，`_internal\` 是运行库，缺了打不开。要挪位置就整个文件夹一起挪。
> 杀软对 PyInstaller 程序偶尔误报，把整个文件夹加白名单即可（源码全在这，可自己打包复现）。

## 怎么用

1. 解压，双击 **`PicShelf.exe`**。默认打开系统「图片」文件夹；要指向别的库：命令行 `PicShelf.exe --root "D:\Pictures"`，
   或设环境变量 `PIC_SHELF_ROOT`。
2. 左栏是**文件夹树**（每层带图片数），右边是**缩略图网格**；点「按年月」里的某个月，就跨目录看那个月的全部图。
   点图看大图 + EXIF 详情（拍摄时间 / 数字化时间 / 文件内时间 / 相机厂商 / 机型 / ISO / 光圈 / 曝光 / 焦距）。读取时合并顶层 IFD0 与 Exif 子 IFD（`0x8769`），子 IFD 同名标签优先；真实相机写在子 IFD 的拍摄时间等现在能正常显示。
3. 点顶栏「**找重复 / 找连拍**」→ 看三档只读建议（重名 / 极相似 / 连拍）。打开后**默认全部不勾**；只有你明确勾选的项才进入待删清单（每组保留一张，保留项没有勾选框）。核对并勾选要删的项后点「**生成 `待删清单.txt`**」，写在当前打开的库的根目录；全不勾不会写清单，程序也不替你删任何东西。

## 截图或界面说明

![界面](docs/gui-01-main.png)

- **顶栏**：左边「图片架 18 张 · 224 KB」是本库总数；右边依次是文件名筛选框、排序（名称 / 时间 / 大小）、
  `找重复 / 找连拍`、`备份`、`重扫`。
- **左栏**：`文件夹` = 目录树（每层带图片数）；`按年月` = 跨目录的月份列表。
- **中间**：缩略图网格。每张左上角的勾选框是「勾选加入备份」（顶栏按钮会变成 `备份 (n)`），只用于挑选备份来源，**不影响**分组建议 / 待删清单；要挑待删候选，请在「找重复 / 找连拍」弹窗里自己勾选要删的项（默认全不勾），再点「生成待删清单.txt」。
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
- 点图看大图 + EXIF 详情（拍摄时间 / 数字化时间 / 文件内时间 / 相机厂商 / 机型 / ISO / 光圈 / 曝光 / 焦距；合并顶层 IFD0 与 Exif 子 IFD `0x8769`，子 IFD 优先，旧顶层布局仍兼容）
- 排序（名称 / 时间新→旧 / 大小大→小）、按文件名即时筛选、滚到底自动续拉（501 张以上）
- 「找重复 / 找连拍」：三档只读建议 —— 重名、极相似、连拍；打开后**默认全部不勾**，只有你明确勾选的项才进入待删清单（每组保留一张，保留项没有勾选框）；点生成后**只写** `待删清单.txt`
- **对你的原图没有任何删除 / 移动 / 改名功能**，一行都没有

## 从源码跑（开发态）

```bat
:: 开发态
python main.py --root "D:\Pictures"

:: 自己打包（PyInstaller onedir，产物目录用 -Dest 指定，默认 %USERPROFILE%\PicShelf）
pwsh -File build.ps1 -Dest "D:\Apps\PicShelf"
```

## 判据（v1.0.0 发布时自测记录；v1.0.1 未重测）

以下数字来自 **v1.0.0 发布时**对一个 6713 张 / 27.2 GB 真实图库的自测，仅作历史参考；**v1.0.1 没有重新跑这套图库**，下面不是 v1.0.1 的实测结果。v1.0.1 修改了 EXIF 读取与连拍准入，分组建议条数/耗时可能变化，未重测前不沿用为新版结论。

| 项 | 数值（v1.0.0 发布时口径） |
|---|---|
| 扫描建树 | 6713 张 / 27.2 GB，耗时 0.4 s |
| 全库分组 | 3.2 s |
| 重名 | 38 组（跨目录同名 + 同大小 + 同 sha1） |
| 极相似 | 66 组（同目录同内容不同名） |
| 连拍 | 13 组（**v1.0.0 当时口径**：只读顶层 EXIF 日期字段非空 + mtime 相邻 + 同尺寸；v1.0.1 改为合并顶层与 Exif 子 IFD、优先 DateTimeOriginal，**未重测**，13 组不是新算法的结果） |
| 建议删合计 | 138 个 / 451 MB |

## 目录

```
main.py               入口（--root / --debug / --version），窗口标题「图片架」
picshelf/scan.py      目录扫描：只读文件名/大小/时间，剪掉无图分支
picshelf/thumbs.py    缩略图 + 预览，Pillow 生成、磁盘缓存（键含 mtime/size）
picshelf/groups.py    三种粗分组 + 文件头 sha1 指纹
picshelf/api.py       pywebview js_api 层；写动作只有 write_delete_list()、缩略图缓存和备份
picshelf/backup.py    备份：zip + manifest.json（逐张 sha256）+ 分卷 + 调 cold-vault 上传
picshelf/assets/      index.html（全部界面，无外部依赖）
tests/                41 个用例（其中 test_backup.py 11 个；EXIF 新增 tests/test_exif.py，安全默认/界面契约新增 tests/test_safe_defaults.py）
tools/gen_icon.py     生成 assets/app.ico
build.ps1             PyInstaller onedir → 复制到 -Dest 目录（默认 %USERPROFILE%\PicShelf）
e2e_check.py          真开窗口自检（标题/首屏/续拉/js_api），自己关掉
e2e_backup.py         真开窗口自检备份面板（配置/来源/勾选角标），不发起上传
```

## 备份到 Telegram（可选，复用外部上传脚本）

> 这节是**可选功能**：本仓库不含上传脚本本身（上传走作者本机另一个项目 cold-vault 的 `scripts/tg_upload.py`）。
> 你手上没有它也没关系——打包、清单、分卷都不依赖网络，也不依赖外部脚本，包会落在 `out\backup\<包名>\`，自己拿 Telegram 客户端把包传上去同样成立。
> 注意：找不到外部 cold-vault 时只打包，**不会**生成 `双击上传.cmd`（界面显示「● 仅本地打包，未生成 .cmd」并列出原因）；找得到它但凭据、session 或 telethon 不齐时，才退化成「打包 + 生成 `双击上传.cmd`」的半自动模式。

工具栏「备份」→ 勾来源（当前目录 / 网格里勾的图 / 子文件夹）→「开始备份」。

- **只复制/打包**：不删、不移、不用压缩包替换原图；备份功能写入的位置只有 `<根目录>\out\backup\<包名>\`（自动上传时联网发送、以及 session/`telegram.json` 记账，都由外部 cold-vault 脚本负责，见「凭据」）。
- **「待删清单.txt」与备份互不触发**：备份不改清单，写清单不动包
  （`test_delete_list_and_backup_do_not_touch_each_other`）。
- 包内容：`payload.zip`（ZIP_STORED —— 图片本来压不动，别拿 27 GB 去换 2%）
  + `manifest.json`：`count` 张数 / `bytes` 总大小 / `files[].sha256` 逐张 + `filesDigest`
  / `zip.sha256` / `volumes[]`（卷号 + 总卷数 + 每卷 sha256）。
- 上传**复用 cold-vault**：`scripts/tg_upload.py up --bundle <包> --chat me --plain --include payload.zip*`
  —— 代理、session、限流重试、`telegram.json` 记账全走它，本项目没有第二套上传代码。

### 三种结果

| 模式 | 触发条件 | 行为 |
|---|---|---|
| **自动** | 找得到 cold-vault，且凭据（`TG_API_ID`/`TG_API_HASH` 或 `state/telegram.json`）、`cold-vault/state/tg.session`、可用的 telethon 都齐（界面显示「自动可用」），并勾选「打包后自动上传」 | 后台打包 → 分卷 → 上传；进度条 + 取消；结果回显卷名与 message_id |
| **半自动** | 找得到 cold-vault，但凭据 / session / telethon 有缺（界面列出缺项），或手动取消自动上传 | 打包到 `out\backup\<包名>\` 并生成 `双击上传.cmd`，双击它上传（不自动上传） |
| **仅本地打包** | 找不到 cold-vault（`cold_vault_dir()` 为空） | 只打包到 `out\backup\<包名>\`，**不生成** `双击上传.cmd`；界面明确显示「仅本地打包，未生成 .cmd，原因…」，需要的话自己用 Telegram 客户端把包传上去 |

「探活」按钮会真跑一次 `tg_upload.py probe`（握手 + session 是否已登录），过了才敢写「自动可用」。

### 分卷

- 默认 **1900 MB/卷**（沿用 cold-vault 的 `DEFAULT_VOLUME`，卡在 Telegram 免费账号 2 GB 线下），界面可改。
- 超上限就按字节切 `payload.zip.001/002/…`；拼回去的 sha256 与整包一致
  （`test_oversize_is_split_into_volumes`）。整包切完即删，只留卷。
- **不需要 50 MB 分卷**：走的是 MTProto 用户会话（单文件上限 3.9 GB），不是 Bot API。
  真要压到 45 MB，把「分卷上限」填 45 即可。

### 凭据

只从 cold-vault 既有配置读（`TG_API_ID`/`TG_API_HASH` 环境变量或 `state/telegram.json`），
**不写进代码、不进日志、不进清单**。这些凭据只在本机交给外部上传脚本使用，本仓库不含任何凭据或上传脚本；不用自动上传就不需要配置。

### 实测（2026-11-19）

真跑一遍：`probe` → `已授权=True（id 6977395914）`；3 张图 → `payload.zip` + `manifest.json`
→ Saved Messages `msg#152` / `msg#153`，日志末行「上传 picshelf-smoke → me，共 2 个文件」。
即**全自动这条路是通的**，没有人工确认步骤。

## 测试

```bat
python -m pytest tests -q
```

## 已知限制

- **WebView2 Runtime 是系统前提**：界面需要系统已安装 Microsoft Edge WebView2 Runtime（Evergreen）。发布包不含也不安装 Runtime；Windows 11 和多数保持更新的 Windows 10 已自带，缺失时请按「下载 → 系统要求」从微软官方页面安装。缺少 Runtime 时 pywebview 可能回退到旧的 MSHTML 引擎，界面可能显示异常或无法操作（未在未安装 Runtime 的干净机器上实测具体表现）。
- **连拍阈值还没用真实相机/手机连拍校准**：当前判据是同目录、每张带 EXIF 日期字段（合并顶层 IFD0 与 Exif 子 IFD `0x8769`，优先 `DateTimeOriginal`，其次 `DateTimeDigitized`，最后 `DateTime`）、像素尺寸相同、`mtime` 相邻间隔 ≤ 1.0 s 且至少 3 张（`picshelf/groups.py`：`BURST_GAP_SEC = 1.0`、`BURST_MIN_COUNT = 3`）。注意：实际成簇间隔只用 `mtime`，EXIF 日期只当准入门槛、取到的值不参与计时；没有可读 EXIF 日期的文件不会进入连拍候选。对真实相机连拍是否合适，等有手机照片进库后再校。
- **年月视图和「时间」排序仍按 mtime，不是 EXIF 拍摄时间**：`scan.month_histogram`、`Api.list_month` 和按时间排序都用文件修改时间；EXIF 时间现在能正确读取，但只用于连拍准入门槛和看图详情展示，不参与归月/排序。相机照片的 mtime 若被拷贝或解压改写，会被归到错误的年月；后续应改为优先用 EXIF 拍摄时间归月/排序。
- **分组是保守的粗筛，不是识图**：只有重名 / 极相似 / 连拍三档，宁可少给。「重名」要求不同目录同名 + 字节大小相同 + 文件前 1 MB 的 SHA-1 指纹相同；「极相似」是同目录下不同文件名 + 字节大小相同 + 同样的文件头指纹相同，抓的是改名副本这一类，不做感知哈希，重新压缩或缩放过的相似图认不出；「连拍」只对 `.jpg/.jpeg/.jfif/.tif/.tiff/.heic/.heif/.dng` 这 8 种扩展名尝试读取 EXIF（顶层 + Exif 子 IFD），PNG/WebP/GIF 等不参与。每档最多返回 500 组建议。
- **备份的自动上传依赖外部项目**：本仓库不含上传脚本、telethon、session 或凭据；找不到外部 cold-vault 时只本地打包，不会生成 `双击上传.cmd`（界面明确显示「仅本地打包，未生成 .cmd，原因…」）。详见「备份到 Telegram」。
- **其他界面边界**：「按年月」侧栏最多列出最近 36 个月（`api.py` 的 `months[:36]`），更早的月份请走文件夹树；文件夹视图超过 500 张时，按文件名筛选只过滤已加载的项，滚动续拉的新页不再按筛选词过滤；「按年月」视图里「名称」排序会按时间排（`index.html` 的 `loadMonth`）。HEIC/HEIF/DNG 等格式的缩略图/预览取决于 Pillow 能否解码，解不开时显示占位或无法预览。

## 反馈

遇到问题、发现误判或有建议，请到 GitHub Issues 反馈：<https://github.com/HokleinDelrin/hd-picshelf/issues>。
