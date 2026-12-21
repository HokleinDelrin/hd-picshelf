# 更新日志

图片架 PicShelf 的版本变化。版本号见 `picshelf/__init__.py` 的 `__version__`。

## v1.0.1 — 2026-12-21

修复 v1.0.0 审稿暴露的三处真实行为问题；版本号 `1.0.1`。Windows x64 发布资产：`picshelf-windows-v1.0.1.zip`，34,504,266 字节，SHA-256 `a29497f516f3e71561b95f4c787a3349198c01aae2b499576c6c02ff36c30247`。本版不重建、不修改 v1.0.0 资产。

### 修复

- **EXIF：读取 Exif 子 IFD（0x8769）并与顶层合并**。`picshelf/api.py` 的 `_read_exif()` 与 `picshelf/groups.py` 的 `exif_time()` 以前只做 `im.getexif().get(tag)`，只读顶层 IFD0；标准相机写在 Exif 子 IFD 的 `DateTimeOriginal`（拍摄时间）、`DateTimeDigitized`（数字化时间）、`ISO`、`FNumber`（光圈）、`ExposureTime`（曝光）、`FocalLength`（焦距）读不到。现在先用 `exif.get_ifd(0x8769)` 取子 IFD，再与顶层合并（同名标签子 IFD 优先；顶层旧布局仍兼容），看图详情按实际值显示上述字段；连拍准入优先取真实 `DateTimeOriginal`，其次 `DateTimeDigitized`，最后回退顶层 `DateTime`。新增 `tests/test_exif.py`：用 Pillow 写出真实嵌套布局的 JPEG（顶层 `get(36867)` 等为 `None`、子 IFD 才有值），断言详情读到拍摄时间/数字化时间/ISO/光圈/曝光/焦距，覆盖旧顶层写法的向后兼容，并验证只有子 IFD 有 `DateTimeOriginal` 时 `exif_time()` 取到的是原始拍摄时间且能组成连拍。
- **待删清单：安全默认，默认全部不勾**。`picshelf/assets/index.html` 的 `renderReport()` 不再把每组的 `g.drop` 全部预填进 `picked`，打开分组报告时 `picked` 为空、所有候选复选框未勾选；只有用户在分组弹窗里明确勾选的项，才进入「生成待删清单.txt」/导出。「全选建议删除」按钮仍保留，但必须由用户主动点击。缩略图网格的勾选框仍只用于「勾选加入备份」（`state.picked` → `备份 (n)`/`backup_start`），与分组弹窗的 `picked` 是两套变量，不参与待删。界面底部计数/提示同步改为「已选 N 条待删候选 · 只把已勾选的项写入…」；`Api.write_delete_list([])` 现在返回 `ok=False`（「还没勾选任何一条待删项，未写入清单」），不创建/不覆盖清单文件，前后端都保证空选择不导出。
- **备份：缺 cold-vault 时明确为「仅本地打包」**。`backup.detect_config()` 在找不到 cold-vault 时返回 `mode="local"`（找得到但凭据/session/telethon 缺仍为 `mode="semi"`）；`BackupRunner.start()` 缺 cold-vault 时返回 `mode="local"`；后台结束状态为「完成（仅本地打包）」，结果带 `mode="local"`、`cmd=""`、`reason` 列出缺失原因（含「找不到 cold-vault 目录」），只写 `payload.zip`/`manifest.json`，不生成 `双击上传.cmd`。前端配置区显示「● 仅本地打包」和原因，开始备份时 toast「找不到 cold-vault → 仅本地打包，未生成 .cmd」，结果区显示「仅本地打包，未生成 .cmd，原因…」。找到 cold-vault 但其余缺项时仍显示半自动并生成 `.cmd`。
- **测试**：原 32 个用例 + 新增 9 个，共 **41 passed**（新增 `tests/test_exif.py` 3 个、`tests/test_safe_defaults.py` 5 个、`tests/test_backup.py` 缺 cold-vault 本地打包 1 个；更新 `tests/test_empty_dir.py` 期望空选择不再写清单）。前端 JS 无测试框架，`test_safe_defaults.py` 对 `index.html` 做静态契约检查，真实 DOM 渲染未在浏览器/GUI 自动化实测。
- **构建与验证**：用仓库现有 `build.ps1`（PyInstaller 6.22.3，onedir）实际重建，输出 `PicShelf\PicShelf.exe`（8,294,781 字节）+ `_internal\`，共 146 个文件；压缩为 `picshelf-windows-v1.0.1.zip`（34,504,266 字节）。解包后运行 `PicShelf.exe --version`（非 GUI）输出 `图片架 1.0.1`（exit 0）；包内 `_internal\picshelf\assets\index.html` 与更新后源码字节一致，包内 `picshelf` 字节码含 `merged_exif`/`get_ifd`、空选择守卫与 `local` 模式/「完成（仅本地打包）」常量。

### v1.0.1 已知限制

- WebView2 Runtime 仍是系统前提：包内不含也不会安装 Evergreen Runtime，缺失时 pywebview 可能回退到旧的 MSHTML 引擎，界面可能显示异常或无法操作（未在未安装 Runtime 的干净机实测）。
- 连拍阈值（`1.0 s` / 至少 `3` 张）仍未用真实相机/手机连拍校准；成簇间隔仍只用 `mtime`，EXIF 日期只作准入门槛、值不参与计时；连拍只对 `.jpg/.jpeg/.jfif/.tif/.tiff/.heic/.heif/.dng` 尝试读取 EXIF，PNG/WebP/GIF 等不参与。
- 「按年月」视图与「时间」排序仍按文件 `mtime`，不是 EXIF 拍摄时间；EXIF 时间现已正确读取并用于看图详情与连拍准入，但未用于归月/排序。
- 分组仍是保守粗筛（重名/极相似靠字节大小 + 文件前 1 MB 的 SHA-1 指纹，非感知哈希）；每档最多 500 组建议。
- 备份自动上传仍依赖外部 cold-vault 项目（本仓库不含上传脚本、telethon、session、凭据）；仅本地打包时不会生成 `.cmd`。
- 其他界面边界同 v1.0.0：按年月侧栏最多列出最近 36 个月；文件夹视图超过 500 张时按文件名筛选只过滤已加载项；按年月视图里「名称」排序实际按时间；HEIC/HEIF/DNG 等缩略图/预览取决于 Pillow 能否解码。

## 2026-12-21 文档修订（不改资产，针对 v1.0.0）

本次只修订文档：程序源码、测试、版本号（仍为 `1.0.0`）和 v1.0.0 发布资产都没有改动。`picshelf-windows-v1.0.0.zip` 仍是 2026-11-28 发布的原包，大小 34,664,574 字节，SHA-256 为 `sha256:c74f7e5daa3552b3816600bb6acfa58c4cb3fc721c9418baa0bb1e9300b5fb2d`。

README.md（含独立事实审阅后的补正）：

- 「下载」区新增「系统要求」：Windows 10/11 x64；需要系统已安装 Microsoft Edge WebView2 Runtime（Evergreen）。写明发布包不含也不安装 Runtime、Windows 11 和多数保持更新的 Windows 10 已自带、缺失时的微软官方下载页；缺少 Runtime 时 pywebview 可能回退到旧的 MSHTML 引擎，界面可能显示异常或无法操作（未在未安装 Runtime 的干净机器上实测具体表现）。
- 修正写操作表述：核心看图/分组对图片库只写 `待删清单.txt`；启动和看图另写缩略图缓存（可用 `PIC_SHELF_CACHE` 指定，默认 `%LOCALAPPDATA%\PicShelf\thumbs`，不可写时回退到程序旁的 `thumbs` 或临时目录）；只有用户主动备份时才写 `<根目录>\out\backup\<包名>\` 下的 `payload.zip`（或分卷）、`manifest.json`，找得到外部 cold-vault 时还会生成 `双击上传.cmd`。原图只读。
- 修正「不联网、不上传」的范围：核心看图/分组不联网；可选的备份自动上传需要外部 cold-vault 上传脚本与凭据，由它联网把备份包传到用户自己的 Telegram。
- 修正 EXIF 能力表述：看图详情与连拍准入实际只读顶层标签，不读标准相机常用的 Exif 子 IFD；真实相机样张上详情通常只显示相机厂商 / 机型 / 文件内时间，拍摄时间 / ISO / 光圈 / 曝光 / 焦距等子 IFD 字段本版读不到。连拍的间隔实际只用 mtime，顶层 EXIF 日期字段仅作非空准入门槛、其值不参与计时且通常只读到顶层「文件内时间」。原 README 把详情能力写成可显示拍摄时间 / ISO / 光圈 / 曝光 / 焦距，已删去过述并写入「已知限制」。
- 修正交互说明：打开「找重复 / 找连拍」后程序默认预勾全部建议删除项（每组保留一张、保留项无勾选框），用户需核对并取消不想删的；缩略图网格的勾选框是「勾选加入备份」（顶栏变 `备份 (n)`），只影响备份来源，不参与分组/待删清单。原文把待删选择说成从零自选、把网格勾选说成分组/清单入口，已按实际行为改正。
- 修正备份模式说明：改为「自动 / 半自动 / 仅本地打包」三种结果。找得到 cold-vault 但凭据 / session / telethon 有缺时才半自动（打包 + `双击上传.cmd`）；找不到 cold-vault 时只本地打包、不生成 `.cmd`。同时注明当前版本界面在找不到 cold-vault 时仍可能先显示「半自动」并提示会给 `.cmd`，与实际不符，已列入已知限制。
- 把原「待办」整理为显式的「已知限制」：WebView2 Runtime 前提与缺 Runtime 的未实测表现、EXIF 只读顶层字段不读子 IFD、连拍阈值（1.0 s / 至少 3 张）未用真实连拍校准、年月视图和「时间」排序按 mtime 而非 EXIF 拍摄时间、分组为保守粗筛（字节大小 + 文件前 1 MB 的 SHA-1 指纹，不做感知哈希）、备份自动上传依赖外部 cold-vault 且前端提示可能与实际不符；并补充按年月侧栏最多 36 个月、超过 500 张时筛选只覆盖已加载项、按年月视图「名称」排序实际按时间等其他界面边界。
- 新增「反馈」小节：GitHub Issues <https://github.com/HokleinDelrin/hd-picshelf/issues>。
- 下载表补上资产的精确字节数；目录说明里补上 `api.py` 的缩略图缓存写动作；增加指向本文件的链接。

新增 CHANGELOG.md（本文件）。

## v1.0.0 — 2026-11-28

首个公开版本。发布资产：`picshelf-windows-v1.0.0.zip`（34,664,574 字节），解压得到 `PicShelf\` 文件夹（`PicShelf.exe` + `_internal\`）。

### 主要变化

- **看图台**：左边目录树（每层带图片数）+ 右边缩略图网格；「按年月」可跨目录看某个月的全部图；点图看大图 + EXIF 详情（本版只读顶层标签：真实相机样张上通常显示相机厂商 / 机型 / 文件内时间；拍摄时间 / ISO / 光圈 / 曝光 / 焦距等写在 Exif 子 IFD 的字段读不到，见「已知限制」）。
- **整理与筛选**：排序（名称 / 时间新→旧 / 大小大→小）、按文件名即时筛选、滚到底自动续拉（501 张以上）。
- **只读分组建议**：「找重复 / 找连拍」给出重名 / 极相似 / 连拍三档建议；打开报告默认预勾全部建议删除项（每组保留一张、保留项无勾选框），核对并取消不想删的之后只生成 `待删清单.txt`，写在当前打开的库根目录。缩略图网格的勾选框只用于加入备份（顶栏显示 `备份 (n)`），不参与待删清单。
- **零删除**：对用户的图片没有删除、移动、改名功能，连回收站都不碰；删不删、怎么删由用户自己动手。
- **缩略图缓存**：Pillow 生成缩略图并写磁盘缓存（默认 `%LOCALAPPDATA%\PicShelf\thumbs`，启动即探测，看图写 jpg），大图预览先缩放再交给 WebView；「重扫」会清空缩略图缓存后重扫。
- **可选备份**：把所选图片打包为 `payload.zip`（ZIP_STORED）+ `manifest.json`（张数、总大小、逐张 sha256、`filesDigest`、整包与各分卷 sha256），默认 1900 MB 一卷、超过单卷上限才分卷；只写 `<根目录>\out\backup\<包名>\`，只复制/打包，不改原图（自动上传时的联网发送与 session/`telegram.json` 记账由外部 cold-vault 脚本负责）。上传复用外部 cold-vault 的 Telegram 上传脚本（MTProto 用户会话）：找得到 cold-vault 且凭据、session、telethon 齐时自动上传；找得到但其余缺项时退化为半自动（打包 + `双击上传.cmd`）；找不到外部 cold-vault 时仅本地打包、不生成 `.cmd`。
- **Windows 打包**：PyInstaller onedir，自带 Python 3.11 与所需 Python 依赖，无需另装 Python、Pillow 等；运行前提（2026-12-21 文档补记）：Windows 10/11 x64，系统需已安装 Microsoft Edge WebView2 Runtime（Evergreen），发布包不含也不安装 Runtime；缺失时 pywebview 可能回退到旧的 MSHTML 引擎，界面可能显示异常或无法操作（未在干净机实测具体表现）。
- **测试**：32 个 pytest 用例（其中备份 10 项）。

### 发布时自测记录

- 6713 张 / 27.2 GB 的真实图库：扫描建树 0.4 s，全库分组 3.2 s；重名 38 组、极相似 66 组、连拍 13 组；建议删合计 138 个 / 451 MB。
- 32 个单元测试全绿。
- 2026-12-21 在公开基线复跑 `python -B -m pytest -p no:cacheprovider -q tests`：32 passed。

### 已知限制

见 README.md「已知限制」：WebView2 Runtime 是系统前提，缺失时的界面异常/无法操作表现未在干净机实测；EXIF 详情与连拍准入只读顶层标签，不读 Exif 子 IFD，真实相机样张上通常读不到拍摄时间 / ISO / 光圈 / 曝光 / 焦距；连拍阈值（1.0 s / 至少 3 张）未用真实连拍校准，间隔只用 mtime，顶层 EXIF 日期字段仅作非空门槛；年月视图与时间排序使用 mtime 而非 EXIF 拍摄时间；分组为保守粗筛而非感知哈希；备份自动上传依赖外部 cold-vault 项目，找不到 cold-vault 只打包不生成 `.cmd`（前端可能仍提示半自动会给 `.cmd`，与实际不符）；另有「按年月」侧栏最多 36 个月等界面边界，详见 README。
