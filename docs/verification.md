# v0.1.0 历史实现与验证记录

新版请看 [v0.1.1 操作与验收](interaction.md)。

## 复用审计

检查了 1.0.4 的入口、胶图流程、编辑说明、脚本和样式资源。回归用例在 scripts 下。工作目录中未发现可直接复用的 Notebook 转换项目。未复制个人参考图片。

| 部分 | 处理 |
|---|---|
| scripts 与 assets | 保留原 CLI、统计计算、单面板和复杂胶图排版、四种胶图主题、统计样式、坐标变换、输出检查和原回归测试。 |
| gel_preview | 提取内存接口 detect。原 CLI 保留既有过滤逻辑。Web 仅把边界作为建议，避免单边误判丢失 Marker。 |
| scientific_figure | inspect_image 复用读取、检测与质量提示。render_panel 走既有测量排版。export 重放 Studio 场景。共享原有导出、图层锁定及校验逻辑。 |
| 路径与环境 | 去除原解释器和本机程序路径依赖。仅用 Python 标准库 HTTP 服务，静态资源白名单，回环地址与同源检查。常规操作无环境探测。 |
| web | 原生 SVG、表格、快捷键、历史栈、预设。layout.js 在浏览器中按 pt 输出场景和命中区域，Marker 拖动只移动关联矢量对象，松开后重新排版。 |
| 暂不迁移 | 多面板、多排交互与统计编辑界面。原 CLI 仍可用于这些输出。无教学体系或独立 Notebook 编辑器。 |

## 坐标和复现

JSON 中的 panels 保留 schema 1 的基本字段。完整项目额外包含原文件的 Base64、编辑模型、场景与 processing 记录。原图先按 EXIF 归一，再顺时针旋转。泳道 x 和条带 y 使用旋转后、裁剪前的像素边缘坐标，左上角为原点。processing 中的仿射数组 [a,b,c,d,e,f] 表示 (ax+by+c, dx+ey+f)。预览与导出共享图像矩形和文字锚点。手动修改 JSON 时请勿只编辑布局快照。Web 打开时以 editor 为准重建，Python export 直接使用保存的 scene。通过 Python 修改参数可用 render_panel，其排版由原 CLI 算法计算。

图像处理仅包含全局方向、矩形裁剪和记录在案的显示转换。导入时不推断样品、引物和型号。原图保留并验证哈希。数据不离开本机。赠送软件副本时请只分享干净的源代码包。

## 实测

2026-12-17，macOS 26.7.1 arm64，Python 3.14.11，NumPy 2.5.5、SciPy 1.18.1、Pillow 13.0.0、Matplotlib 3.11.2。使用 Node Playwright 驱动本地 Microsoft Edge 159.0.4402.55 无头窗口与独立临时配置。界面截图为模拟数据。测试未上传任何胶图。

| 测量项 | 实测值 | 范围 |
|---|---:|---|
| 本机服务启动 | 3.25 s，复启 0.48 s | 进程内导入核心至监听，不含安装或系统权限等待 |
| 浏览器打开示例 | 584 ms | 已启动浏览器，含测试固定等待 400 ms |
| 导入并给出候选 | 185 ms | 文件选择至浏览器显示复核入口 |
| 导入中后端处理 | 106 ms | 包括解码、分析和预览副本，已包含在上一行 |
| 编辑阶段 POST | 0 次 | 增删、拖动、表头、分组、改色、样式、粘贴与撤销重做期间 |
| 仅配置 / 便携 JSON | 71 / 63 ms | 从点击到浏览器下载保存 |
| SVG / PDF / PNG | 196 / 182 / 499 ms | 分别单独导出，PNG 600 dpi |
| 自动操作序列 | 3.37 s | 导入到三格式下载完成，不含启动及随后附加检查 |

以上是最后一轮模拟图单次计时，不是平均值。模拟图为 1440 × 780，9 个位置，其中 1 个没有信号。检测得到 8 条泳道和 8 个候选 Marker 峰。普通用户独立完成所需 1–3 分钟仍需真人试用，以上计时不能代替人工判断。

### 已执行

- 浏览器通过文件选择导入模拟 PNG，旋转与撤销、框选裁剪与恢复、补空道、删除、拖动、改色、修改模板/引物/预期大小、分组、切换四种样式。用浏览器粘贴事件注入 TSV，未调用 Excel 本体。
- 匹配模拟规格、拖动 Marker、重做与撤销、实验预设保存和复用、自由文字增删、便携项目重开、刷新恢复、旧配置手动关联原图、重新识别、手动增加及删除刻度。截图检查不同窗口宽度。
- 检查实际下载文件。SVG 内只有一张嵌入图，图层锁定属性、可编辑文字、原图字节哈希和解码后的 RGB 像素均通过检查。PDF 通过 pdftoppm 渲染并目检。PNG 可解码，600 dpi，Python 重放项目得到相同尺寸及像素。篡改哈希被拒绝。旧配置另经 gel-render 成功重绘。没有用 Inkscape GUI 逐个编辑对象。
- Python 测试覆盖模拟 PNG、JPEG 和 TIFF 读取、旋转和裁剪，四样式导出。原 self_test、workflow_test、performance_test 共 16 组通过，含统计、原始保护、坐标和多面板。外部工具探测只用于开发回归。中文字体缺少粗体时可能回退其他字重。
- Quick_Start.ipynb 用 Python 顺序执行示例代码，检验 SVG 生成。未验证 JupyterLab 或 VS Code 的完整图形界面。

### 开发者复验

在项目根目录运行 `python tests/check.py`。浏览器测试需要开发机另有 Node、Playwright 和 Edge，启动本地服务后运行 `node tests/browser.cjs`。将该脚本打印的临时目录传给 `python tests/check.py 目录` 检查浏览器下载物。测试使用模拟数据，截图写入测试临时目录，不需要放进日常启动流程。

原回归脚本各接收一个尚不存在的目录，分别为 `python scripts/self_test.py 新目录1`、`python scripts/workflow_test.py 新目录2` 和 `python scripts/performance_test.py 新目录3`。这些旧脚本使用 Bash，可用 SCIENTIFIC_FIGURE_PYTHON 指定解释器绝对路径。self_test 还会探测 VS Code 和 Fiji，可配置 SCIENTIFIC_FIGURE_CODE 与 SCIENTIFIC_FIGURE_FIJI。开发测试输出含本机路径，务必放在仓库外。
