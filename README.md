# Scientific Figure Studio

**Gel Editor · v0.1.1 — Interaction & Marker Optimization**　单面板、单排胶图标注工具。界面、识别和导出均在本机运行，无需账号、联网服务或 AI。

![使用模拟数据的编辑器截图](docs/editor.png)

[新版操作说明、实测误差及限制](docs/interaction.md) · [版本记录](CHANGELOG.md)

## 实验室快速使用

首次使用请让维护者按下节配置 Python 环境。以后双击 Mac 上的 `Start.command` 或 Windows 上的 `Start.bat`。浏览器会打开本地编辑器。保留终端窗口，结束时在窗口内按 Ctrl+C。

1. 首次打开显示带有 SIMULATED 标识的示例。拖入胶图，或选择「导入胶图」。默认按原色显示。先检查方向，需要时旋转、裁剪再点「自动识别」。旋转会清除原标注，可撤销。裁剪保留范围外的对象，重置裁剪可找回，重新识别会替换泳道列表。
2. 点击泳道或标题改属性。拖动泳道时关联的标签、括号和引物同步移动。点「泳道」后点击胶面可补空道。按 Delete 只删标注。Esc 回到选择工具，空格拖动画布，滚轮平移，按住 ⌘ 或 Ctrl 滚动可围绕指针缩放。
3. 在「泳道表」中选中粘贴起点，例如第一个样品名称格，直接粘贴 Excel 区域。按从左到右的泳道顺序匹配，包含 Marker 时注意行号。列顺序为 ID、样品名、模板、引物、条件、重复编号、预期 bp、分组、颜色。颜色可填 #RRGGBB。新行自动分配空隙，请再复核横坐标。相邻同组自动连成括号。也可用「括号」依次点击首、末泳道。
4. 确认实际 Marker 泳道，在属性里选择 Marker 类型。点击数字或圆点编辑长度，拖动圆点修正位置。需要补点时选「点选实际条带」。新规格需填写名称、来源和从大到小的 bp 列表。可用 Marker 助手只检测当前泳道，选择可见规格，或通过至少两个实测锚点提出部分匹配。所有匹配均需人工确认。未知大小显示问号。示例中的模拟规格只用于模拟项目。
5. 按原图检查候选、空道、反光及融合峰，再点「已核对候选位置」。Expected 行只代表用户填写的预期长度，不表示鉴定结果。请避免让自由文字遮挡真实信号。
6. 按 ⌘S 或 Ctrl+S 保存项目。导出菜单可单独下载 SVG、PNG、PDF 或 JSON。SVG 用 Inkscape 打开后可直接改字，原胶图嵌入且锁定。精修请另存，手动改动不会回写 JSON。SVG 如需跨机复现同一字体，请在两台电脑安装相同字体。

## 首次配置

建议 Python 3.11–3.14，新版测试见[交互验收](docs/interaction.md)，初版环境见[历史测试记录](docs/verification.md)。仅需四个 Python 包。首次安装依赖需要软件包来源，日常使用可以离线。请在项目目录中创建独立环境。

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
