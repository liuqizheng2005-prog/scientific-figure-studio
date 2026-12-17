# Changelog · 版本记录

## v0.1.4 — Internationalization & UI Refinement · Unreleased

- Switch between English and Simplified Chinese in the editor. The interface follows the browser language at first launch and remembers a manual choice. Project data and figure text are independent of the UI locale.
- Edit the Expected caption and style individual bp headings. Margins and row heights adjust to the text. The bp unit and SIMULATED notice remain protected.
- Open prior Studio projects, retain styles in full project JSON, and replay PNG, editable SVG and PDF exports.
- Package both launchers, offline guides and practice data in one Lab Edition ZIP. See the [English guide](docs/User_Guide.html) or [中文指南](docs/使用说明.html). No changes to lane detection, peak fitting or alignment algorithms.

界面支持中英文实时切换，保留实验字段和选区。Expected 可改字，bp 可独立设样式，表头自动重排。统一发行包包含双语启动器、离线指南和模拟练习。

## Earlier versions

- **v0.1.3** introduced individual annotation styles and preserved anchors through rotation and cropping.
- **v0.1.2** added the interactive lane table and improved single-lane peak review.
- **v0.1.1** added anchored zoom, ladder matching, image correction and multi-marker review.
- **v0.1.0** introduced the local SVG gel editor, simulated example and project export.

## Archived release notes · 历史版本记录

## v0.1.3 — Object-level Styling · 2026-12-17

- 13 类标注可直接点选，支持同类多选、独立文字与线条样式、双击改字和单元格配色。表头按字号重排。
- 更换方向、微调角度、重设裁剪范围均保留实验信息与样式。泳道、刻度和自由标注按同一矩阵变换，操作可整步撤销。
- 图像校正加入 Marker、多 Marker、加样孔及胶边参考。可预览拟合线和前后对照，冲突时停用综合建议。
- 兼容 v0.1.0 至 v0.1.2 的完整项目。现有泳道和峰识别算法、统计核心及 CLI 不变。见[操作说明和测试](docs/styling.md)。

## v0.1.2 — Detection & Editing Experience · 2026-12-17

- Marker 助手支持独立检测框、多尺度峰检测、三档预设、曲线切换、过滤原因和草稿撤销。重检默认保留手动位置与 bp。
- 底部泳道表支持拖选、批量填充、TSV 交换、类型选择、实时联动与整批撤销。颜色可按单道、选择范围或分组应用。
- 保留四种样式、嵌入且锁定原图的 SVG、JSON 保存及旧项目读取。原有 CLI 版本和统计核心保持不变。
- [操作说明与实测限制](docs/editing.md) · [模拟操作演示](docs/demo.html)

## v0.1.1 — Interaction & Marker Optimization · 2026-12-17

- 画布支持双轴平移、指针锚定缩放、适应宽度和选中对象定位。
- 新增整图刚性校正、参考线、自动裁剪建议框、已知总数和首末双锚点定位。项目记录可复现的旋转与裁剪参数。
- 支持多个待确认 Marker、局部强度曲线、单道重检、按可见规格或实测锚点部分匹配、个人规格 JSON 交换。
- 兼容 0.1.0 便携项目。统计、四种胶图样式及原 CLI 入口保留。[操作与测试](docs/interaction.md)

## 0.1.0 · 2026-12-17

首次本地试用版，面向单面板、单排、明带暗底胶图。独立项目基于绘图代码 1.0.4。保留原命令行版本号以区分 Studio 和 CLI 输出协议。

- 新增中文 SVG 编辑器、图像导入、90° 旋转、裁剪、候选复核、批量表格与预设、撤销重做、项目恢复。
- 复用四种胶图样式和峰位检测。只给出候选，未知规格留空。新增模拟示例和便携 JSON，支持高清 PNG、PDF 与分层 SVG。
- 保留统计、复杂版面和回归脚本。未修改已有安装，不要求使用 AI 或外部图像软件。

## 早期版本限制

- 只在 macOS 和 Edge 上完成浏览器实测。Windows 启动脚本、Linux 和其他浏览器待验证。建议新版桌面浏览器，宽度至少 1100 px。
- 文件最大 40 MiB、3200 万像素、单帧。TIFF 栈暂不支持。16 位整图按完整值域映射为 8 位显示，不做自动拉伸。高分辨率显示副本最长边 1800 px，正式输出使用原始分辨率的裁剪区域。复杂背景、反光、弱带、挤压、空道、反相图和倾斜拍照均可能导致定位偏差。支持整图旋转，不做透视校正。
- v0.1.3 起旋转保留标注，全图重新识别可能重置标注，支持撤销。自动识别最多载入前 120 条候选泳道，每条最多 150 个峰。过密时请先裁剪。同侧多个 Marker 使用独立数字列，列头按泳道序号区分。非最外侧的 Marker 只画边缘刻线，避免横线穿过其他泳道。图上无大小信息时以 ? 表示。
- 单层连续分组，文字自动缩小有下限。过密需缩短标签。手动输入的自由文字需自行避开条带。字体替代、中文字符覆盖及浏览器与 Matplotlib 的基线差异可能影响字形和间距。图中 600 dpi 指导出尺寸，不能增加源图细节。
- 跨机还原请用 Studio JSON。SVG 支持在 Inkscape 中手工调整，未实现网页直接拉起桌面应用或 SVG 反向同步。大图不保证关闭或刷新后仍有草稿。没有浏览器统计编辑器、多人协作或云同步。
- 下一版优先收集实验室对真实胶图定位、批量录入和新用户操作耗时的反馈，再决定改动。
