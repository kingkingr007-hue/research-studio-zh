# 扩展工具与数据格式

所有命令从技能目录执行。JSON、Markdown 与 CSV 使用 UTF-8，输入文件相对于配置位置。将输出放进新目录，不要把自己的原始数据放进技能目录。完整仓库中的 examples/demo.py 可以在空目录生成这些格式的合成示例。运行外部提供的正则和包含脚本的网页前先确认来源可信。

## 1　定量图组

运行 `python scripts/atlas.py config.json RUN`。需要 NumPy、Matplotlib 和中文字体。三个模式均导出 PNG、PDF、SVG、CSV、JSON。config 的 font 可指定已安装的字体名。元数据记录输入和配置摘要。将可证明的观察放进图题，注明是否为仿真或合成数据。外部提供的 CSV 标签在电子表格中按纯文本导入。

### cube

```json
{"kind":"cube","input":"sample.npz","title":"指定波段误差与局部光谱","unit":"相对强度","focus":665,"tolerance":0.01,"center":[54,96],"window":9,"crop":31}
```

NPZ 存三个数组。reference 和 prediction 的维度顺序为行、列、波段，wavelength 是以 nm 为单位的严格递增一维轴。先独立确认两组的方向、波段配准、曝光和归一化方法相容。center 按从零开始的原始行列填写。crop 与 window 必须为正奇数，前者为局部框边长，后者为谱线均值窗口。选点取容差内最近的一个采样点。遇到距离相等时取较低波长。前两图共用强度色标，后两张空间误差图共用绝对误差范围，局部图内框是取样窗口。MAE 和最大误差均为指定波段全图的数值。只导出均值谱，不输出完整原始立方体。大文件需要预估内存。

### paired

```json
{"kind":"paired","input":"paired.json","title":"逐景配对比较","metrics":{"angle":"光谱角","psnr":"PSNR"}}
```

使用 [配对复算输出](evidence.md)，同时展示一至三个指标。按首个指标增益降序排列，所有面板共享行序。正值代表改善，零代表持平，赭红菱形表示退化。保留原始场景标识，外发前另做脱敏。

### ablation

```json
{"kind":"ablation","input":"ablation.csv","title":"模块消融","ylabel":"模拟评分","variants":["基线","模块 A","模块 B"]}
```

CSV 每行包含 variant、unit、value 三列。unit 是跨方法共享的独立重复单元。至少两个单元，同一单元在每个方案出现一次。细线连接同一单元，粗线连接均值。组别之间不配对时不要套用。均值曲线不代表置信区间。

## 2　技术路线与网络结构

`python scripts/schematic.py flow.json RUN/flow.drawio`。JSON 包含 title、nodes、edges。节点含唯一 id、label 和 position 像素坐标 [x,y]，可选 size [宽,高]，画布 1200 × 760。shape 为 lens 时呈椭圆。边用 from 与 to 指向节点 id，kind 为 light、data 或 train，可带 label。示例：

```json
{"title":"光路示意","nodes":[{"id":"x","label":"入射光","position":[40,90]},{"id":"y","label":"探测器","position":[370,90]}],"edges":[{"from":"x","to":"y","kind":"light"}]}
```

生成可编辑 XML，检查重叠、越界与边的端点。光学元件方位、光线追迹、网络维度和连线交叉需要结合真实装置或代码另审。不要把流程框图称作精确光学设计图。

## 3　个人审美库

`python scripts/gallery.py gallery.json RUN/gallery.html`。配置示例：

```json
{"examples":[{"id":"fig-1","image":"panel.png","type":"论文图","title":"局部误差","status":"candidate","rule":"核对色标和选区。"}]}
```

仅嵌入本地 PNG、JPEG，页面完全离线。用户可切换 accepted、avoid、candidate，修改备注并导出 preferences.json。刷新前先导出。将文件保存在对应研究项目，下一次任务按其 id 和适用条件取用。导出文件不含图片，但标题、备注仍可能涉及隐私。没有用户选择时维持 candidate。不同任务的偏好分开保存。

## 4　文字与证据检查

`python scripts/review.py review.json RUN/reviewed.json`。只处理可信 Markdown 和文本。见仓库 examples/review.json。最小配置：

```json
{"documents":["paper.md"],"terms":{"谱角度":"光谱角"},"flag":["结果显著提升"],"facts":[{"name":"样本数","pattern":"([0-9]+) 个场景","expected":12,"numeric":true}],"sources":{"demo":{"title":"原文标题","source":"原文链接或文件","locator":"第 2 页表 1","status":"pending"}},"formula_checks":[{"anchor":"G=","contains":["a-b"]}]}
```

- facts 用带第一个捕获组的正则按行取值。section 可限定最近的标题。可省去 expected 以第一处为比对值。numeric 为真时可给非负 tolerance。务必先统一量纲、数据集和分母。没有匹配会发出提示。
- 引文采用 [@key]，sources 逐条给出题名、来源和定位。checked 只能由核过原文的使用者设定。报告标示未登记与待确认的记录，不能自动证明引用支持结论。
- 独立公式用双美元符号包围，可检查 anchor、contains、重复编号和未闭合分隔符。只比对文本片段，无法证明数学等价。不同章节允许独立编号时分开检查。警告写入 JSON，退出码为 1。修改语句前回看上下文。

## 5　研究简报

`python scripts/brief.py brief.json RUN` 需要 python-pptx、Pillow。可加 `--preview --channel chrome` 用 Playwright 离线逐页截图，未指定 channel 时用已安装的 Playwright Chromium。适合短结果简报。每页用一幅图或一个原生表格，避免堆叠多个结论。示例：

```json
{"pages":[{"title":"模拟对比","context":"相同输入条件下的演示数据","table":[["组别","得分"],["基线","0.51"],["对照","0.59"]],"finding":"本例两组得分相差 0.08。","notes":"说明数据仅作演示。"}]}
```

表格为 2–8 行、2–6 列。图页将 table 换成 image，路径指向本地 PNG/JPEG，可给 alt。HTML 单文件离线放映，使用方向键、空格、Home、End。PPTX 标题、正文、表格和备注可编辑，图作为图片，保留其 CSV 和矢量源。字号按估计宽度在下限内回退并记录到 fit.json。无法容纳时停止并标示位置，优先精简或拆页。HTML 截图仅反映浏览器。用独立渲染器检查 PPTX，复核目标字体与应用兼容性。全套开题、学校母版或复杂动画另见 [答辩制作](defense.md)。
