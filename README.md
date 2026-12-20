# Research Studio ZH · 中文科研工作室

**从逐次观测复算结果，画出差异，再把同一组数放进中文稿件与研究简报。**

一个面向中文工科研究的 Codex Skill 和一组可独立运行的 Python 工具。支持高光谱数据、配对实验、消融比较和可编辑研究简报。当前为 **0.2.0-rc.1** 候选版。

![合成数据生成的波段对照、绝对误差、局部放大与平均谱线](docs/cube.png)

上图完全由 [示例程序](examples/demo.py) 生成。左上与中上两图共用亮度范围，两个误差面板共用色标。局部光谱来自框选的原数组。图中不包含真实实验数据。

## 五分钟试用

需要 Python 3.10+ 和可用的中文字体。Windows 可使用微软雅黑，macOS 可使用苹方，Linux 可安装 Noto Sans CJK SC。以下命令在仓库根目录运行，建议使用独立虚拟环境。

```sh
python -m pip install -r requirements.txt
python examples/demo.py
python -m unittest discover -s tests -v
```

打开 `build/gallery.html` 查看三个可筛选案例，打开 `build/slides/brief.html` 放映。相同页稿生成的 `build/slides/brief.pptx` 含原生表格和备注。其他产物包括 `build/pipeline.drawio`、`build/paired.json`、`build/reviewed.json` 及三组图片与数值文件。示例会重写同名输出，可用 `python examples/demo.py another-dir` 改目录。

安装到 Codex 时，只把仓库内的 **[research-studio-zh 子目录](research-studio-zh/SKILL.md)** 放入用户技能目录。设置过 CODEX_HOME 时使用其下的 skills，否则使用 ~/.codex/skills。安装后在新会话输入：

> $research-studio-zh 请核对实验的比较条件，复算逐景差异，指出退化样本，并生成一张用于组会的定量图。

## 按任务选择工具

| 任务 | 脚本 | 检查重点 |
|---|---|---|
| 配对实验 | [paired.py](research-studio-zh/scripts/paired.py) | 配对键、缺失场景、观测标识、初始化与指标方向 |
| 实测谱线 | [figure.py](research-studio-zh/scripts/figure.py) | 波长轴、重复均值、焦点容差和离线读数 |
| 定量图组 | [atlas.py](research-studio-zh/scripts/atlas.py) | 高光谱立方体、误差与区域光谱、逐景比较、成对消融 |
| 示意图 | [schematic.py](research-studio-zh/scripts/schematic.py) | draw.io 节点、边、光路、数据流和训练监督 |
| 审美样例 | [gallery.py](research-studio-zh/scripts/gallery.py) | 离线评阅、保存适用条件、导出项目偏好 |
| 写作核查 | [review.py](research-studio-zh/scripts/review.py) | 术语、跨章节数值、引文登记和公式片段 |
| 数值同步 | [bind.py](research-studio-zh/scripts/bind.py) | 按占位符填写 Word、PPTX、HTML、Markdown 和 TXT |
| 同源简报 | [brief.py](research-studio-zh/scripts/brief.py) | 用一份 JSON 生成 HTML、PPTX 及字号调整记录 |
| 交付复核 | [audit.py](research-studio-zh/scripts/audit.py) | 查指定页、表格行列和数字、页数与部分越界情况 |

![模拟的逐景配对比较](docs/compare.png)

两个面板共享场景顺序，以零为参照。上图仅演示如何显示与总体趋势不一致的观测，不能用于推断某种方法的实际性能。

## 复用自己的数据

参阅 [实验输入](research-studio-zh/references/evidence.md)、[扩展工具配置](research-studio-zh/references/studio.md)、[中文写作](research-studio-zh/references/writing.md) 和 [答辩核对](research-studio-zh/references/defense.md)。以下命令复用演示生成的配置：

```sh
python research-studio-zh/scripts/atlas.py build/cube.json build/second
python research-studio-zh/scripts/review.py examples/review.json build/check.json
python research-studio-zh/scripts/brief.py build/brief.json build/talk
```

PDF 提取和网页自动预览是可选能力。仅在需要时安装以下依赖：

```sh
python -m pip install -r requirements-preview.txt
python -m playwright install chromium
python research-studio-zh/scripts/brief.py build/brief.json build/talk --preview
```

## 范围与数据处理

- 只处理自己信任的输入。网页检查会执行本地 JavaScript，规则检查会执行配置的正则。合成示例运行时无需外部 API。
- 输入配置、个人偏好、论文原件、图像、原始数据与导出成品应保存在仓库外。导出的页面可能嵌入完整图像或采样点，分享前先复核内容。
- 文献支持程度由使用者阅读原文后填写，公式检查只验证指定片段。没有自动证明数学正确性、实验公平性或统计显著性的功能。
- 简报生成器支持单图和表格两类页面，图为图片对象。HTML 截图不能证明 Office 中的最终排版。光路图为逻辑示意，未做光线追迹。
- 核心运行依赖见 [requirements.txt](requirements.txt)，第三方项目按各自条款使用。当前候选版尚未指定项目许可证。
