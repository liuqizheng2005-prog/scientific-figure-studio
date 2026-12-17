[English](README.md) | **简体中文**

# Scientific Figure Studio

**v0.1.4 · Internationalization & UI Refinement**　面向生命科学实验室的本地胶图编辑器。用浏览器标注泳道、复核 DNA Marker 条带、编辑图件并保存可重现的项目。无需账号或 AI 服务。

[下载最新正式版](https://github.com/liuqizheng2005-prog/scientific-figure-studio/releases/latest) · [中文图文指南](docs/使用说明.html) · [版本记录](CHANGELOG.md) · [反馈问题](https://github.com/liuqizheng2005-prog/scientific-figure-studio/issues)

![模拟胶图及中文标注界面](docs/guide/zh-CN-editor.png)

## 快速安装 Lab Edition

1. 打开上方正式版下载页，在 Assets 中选择带有 Lab-Edition 的 ZIP。检查版本号，发布页可能仍提供上一版。自动生成的源码压缩包需要手动配置。
2. 完整解压到本机可写目录。双击 Mac 的 `Start_Mac.command` 或 Windows 的 `Start_Windows.bat`。如有提示，先安装 [64 位标准 CPython 3.11–3.14](https://www.python.org/downloads/)，再启动。
3. 首次联网自动安装依赖，浏览器打开后保留启动窗口。右上角切换界面语言，软件会记住本机偏好。切换不会翻译实验内容或改变导出。以后可离线双击启动。退出前保存项目，在启动窗口按 Ctrl+C。

ZIP 内的 `使用说明.html` 可离线阅读。可以从 Examples 导入模拟胶图练习。无需手工配置绘图包、编辑器或 Notebook。

## 编辑流程

新版可单击 Expected 和 bp 分别改字体、颜色或隐藏，双击 Expected 可修改显示文字。bp 单位固定。调整后会自动为标题留出空间。详见[对象编辑与校正](docs/styling.md)和[泳道表与 Marker 助手](docs/editing.md)。

1. 首次打开显示带有 SIMULATED 标识的示例。拖入胶图，或选择「导入胶图」。默认按原色显示。先检查方向，需要时旋转、裁剪再点「自动识别」。旋转会同时映射泳道、实际条带和文字锚点，可整步撤销。裁剪保留范围外的对象，重置裁剪可找回，重新识别会替换泳道列表。
2. 单击文字或括号改样式，Shift 多选同类，双击文字改内容。拖动泳道时关联的标签、括号和引物同步移动。点「泳道」后点击胶面可补空道。按 Delete 隐藏所选文字或线条。选中整道后按 Delete 会删除该道标注。Esc 回到选择工具，空格拖动画布，滚轮平移，按住 ⌘ 或 Ctrl 滚动可围绕指针缩放。
3. 打开底部「泳道表」，单击样品名称格粘贴 Excel 内容。默认依次为类型、样品名称、模板、引物、预期 bp、分组、颜色。可选显示条件和重复。双击编辑，拖选后用 ⌘/Ctrl+D 向下填充。相邻同组共享括号。拖选引物格后点「配色」默认只改选中文字，也可按同类、整道、分组或全图上色。新增行后请核对实际位置。
4. 将实际 Marker 泳道设为 Marker，选择规格，点「识别与匹配条带」。拖动检测框四边，松手自动重检。点击补点、拖动修正，选可见规格或填两个已知锚点，检查建议后勾选确认。未知 bp 留空。新规格需名称、来源和降序 bp。示例规格仅用于模拟项目。
5. 按原图检查候选、空道、反光及融合峰，再点「已核对候选位置」。Expected 行只代表用户填写的预期长度，不表示鉴定结果。请避免让自由文字遮挡真实信号。
6. 按 ⌘S 或 Ctrl+S 保存项目。导出菜单可单独下载 SVG、PNG、PDF 或 JSON。SVG 用 Inkscape 打开后可直接改字，原胶图嵌入且锁定。精修请另存，手动改动不会回写 JSON。SVG 如需跨机复现同一字体，请在两台电脑安装相同字体。

## 适用范围与反馈

网页当前支持单排、单面板胶图，单帧文件不超过 40 MiB、3200 万像素。整图旋转、裁剪和分析副本与原始文件分开。候选位置须人工复核，尤其是弱带、空道和反光区域。完整项目兼容 v0.1.0 至 v0.1.3。请另存新版文件，跨电脑字体可能替换。已在 macOS 和 Edge 测试，Windows 尚未实机验证。

通过 [GitHub Issues](https://github.com/liuqizheng2005-prog/scientific-figure-studio/issues) 提供版本、操作系统、浏览器、操作步骤及预期和实际结果。请用模拟图复现，勿提交真实实验文件、原图、未脱敏日志或个人路径。

## 从源码运行

建议 Python 3.11–3.14，新版测试见[交互验收](docs/styling.md)，初版环境见[历史测试记录](docs/verification.md)。仅需四个 Python 包。首次安装依赖需要软件包来源，日常使用可以离线。请在项目目录中创建独立环境。

**macOS / Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
chmod +x Start.command
./Start.command
```

**Windows 命令提示符**

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Start.bat
```

已有合适的解释器可直接运行 `python studio.py`。默认仅监听 127.0.0.1 的 8765 端口。浏览器未打开时访问 http://127.0.0.1:8765/ 。端口冲突可运行 `python studio.py --port 8766`。更换端口会改变浏览器预设的存储范围。

## 项目与隐私

- `*.studio.json` 含原始文件字节、源文件名、SHA-256、图像方向和裁剪、样品、实测位置、排版及处理记录。跨机继续编辑选这个文件。它含敏感实验信息和原图元数据，请按原始数据保管。只打开可信项目。程序不读取 JSON 指定的任意磁盘路径。
- 「仅配置 JSON」用于原有单面板 schema 1 工作流，需要同名原图。默认让原 CLI 输出 SVG，旧版按自己的字体和画布规则重新排版。已旋转 EXIF 的原图请保存完整 Studio 项目。旧配置导入时手动关联对应图片，若提供哈希会核对。旧项目的自定义配色、画布大小、引导线端点和部分元数据不迁移。多排、多面板、多层括号、特殊显示调整、旧 expected 数组请沿用 CLI。
- 本页小图草稿用 sessionStorage 暂存，容量受浏览器限制。约 2.2 MiB 以上的源文件请立即手动保存。实验预设和 Marker 规格保存在当前浏览器的 localStorage。可在「规格库」导出和导入个人 Marker JSON，已应用的规格也随项目保存。共享电脑上使用独立浏览器配置，离开前保存项目并清除本站数据。
- 服务器不收集遥测。导入时原图发送到本机回环服务，显示副本留在浏览器；导出临时文件使用系统临时目录。项目内不存放实验样本。请将下载文件和真实数据保存在仓库外。
- `examples/` 中只有模拟数据。没有附带商业 Marker 参数、私人图像、账号、安装环境或授权声明。尚未决定公开许可。

## Python 与命令行

`Quick_Start.ipynb` 仅展示在项目根目录如何调用 `render_panel`。Notebook、浏览器自动化工具和 Inkscape 都不是 Web 运行依赖。

```python
import json
from pathlib import Path
from scientific_figure import inspect_image, render_panel, export

raw = Path("examples/simulated.png").read_bytes()
candidates = inspect_image(raw)
record = json.loads(Path("examples/example.json").read_text(encoding="utf-8"))
svg = render_panel(raw, record["panels"][0], data_kind="simulated")
# 使用 export(project, "pdf") 重放 Web 保存的完整 JSON 排版快照。
```

```sh
python scripts/figure.py gel-render --config examples/example.json --output demo-export
python scripts/figure.py gel-preview --input examples/simulated.png --data-kind simulated --output demo-preview
python scripts/figure.py plot --help
```

输出目录须是尚不存在的新目录。CLI 原有统计绘图和复杂胶图功能保留，暂不在网页内提供。设计与迁移说明见[开发与验证记录](docs/verification.md)，版本边界见[更新记录](CHANGELOG.md)。

## 开发验证与数据保护

在项目根目录运行 `python tests/check.py`、`python tests/geometry.py`、`python tests/markers.py` 和 `python tests/alignment.py` 即可检查模拟数据。浏览器验收见[验证记录](docs/verification.md)。

请将实验图、私有测试参数、项目 JSON 和测试输出放在仓库外。提交前检查变更内容，尤其是已追踪的示例、截图和 Notebook 输出。忽略规则不会保护已追踪的文件。版本标签保留各版功能演进，发布前已整理测试资料并重建本地提交历史。
