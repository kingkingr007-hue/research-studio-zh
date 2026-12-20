# 实验复算与科研图表

## 选对比较对象

先找配置、日志、检查点清单及逐观测表。记录目标工况、单一改变的因素、数据划分、预算和检查点选择规则。预算与最佳步数分开记录。独立测试、开发复测、文献数值、历史对照分列。未经控制的比较可描述差异，避免归因。

`python scripts/paired.py study.json RUN` 只用标准库。适合两方法、完整平衡的场景 × 训练种子 × 观测重复。最小配置示例：

```json
{
  "csv":"observations.csv","scope":"验证集，固定照度与曝光时间",
  "where":{"condition":"low"},"methods":["base","trial"],
  "seeds":[11,23],"reps":[0,1],"n_scenes":12,
  "observation_id":"observation",
  "metrics":{
    "angle":{"better":"low","unit":"°","ratio":true,"min_gain":0,"strict":true},
    "psnr":{"better":"high","unit":"dB","min_gain":-0.2}
  }
}
```

- UTF-8 CSV 默认标识列为 scene、method、seed、noise_rep。用 `"fields":{"scene":"sample","rep":"repeat","seed":"run","method":"model"}` 改列名。where 精确筛选。种子与重复必须全列出。若场景身份已知，补 scenes 数组，防止等量替换。检查配对前先独立确认 methods 与 metrics 指向正确列。
- observation_id 是同一观测在两方法中共享的标识或摘要。缺少该列可去除该选项，明确写出仅按键对齐。摘要相同证明表中标识匹配，不能证明未读的原文件未变。可选 checkpoints 仅适合 status 为 verified、models 含 condition、method、seed、sha256、best_step、initial_state_sha256 的 JSON。此时需 where.condition、budget 和 CSV 的 checkpoint_sha256。可以用 parameters 按方法核对模型清单中指定的权重字段。
- 输出 paired.json 与配对复算.md。delta 始终为第二组减第一组。gain 正数代表改善。只有对严格正基线、存在有意义比率的指标才启用 ratio，分贝不算相对百分比。min_gain 是逐种子允许的最低增益，strict 为真时必须严格大于。无预设门槛不要添加。未达标会写报告并返回非零，保留负结果。
- 重复、缺失、非有限数、检查点或观测不符时先定位，不静默去重、补零或删异常。对于不平衡设计、重复测量、缺失随访等，另行说明估计目标和统计单位。不要把同一场景的重复观测当成独立场景。

## 生成实测曲线

`python scripts/figure.py study.json RUN` 需 Matplotlib 和中文字体。只要求配置内的 curve，可与配对配置同文件。

```json
{"curve":{"csv":"curve.csv","x":"nm","xlabel":"波长（nm）","ylabel":"相对强度",
 "count":123,"focus":681.31,"tolerance":0.005,
 "series":{"参考光谱":"ref","基线":"base","改进组":"trial"},
 "replicates":{"trial":["trial1","trial2"]},
 "caption":"局部光谱对比","detail":"在同一次观测上对固定区域取均值。"}}
```

按实际列填写。replicates 可省，指定后会逐点核对算术均值。支持 2–5 条等轴曲线。横坐标须严格递增，focus 使用实测点，超出容差即停止。导出 PDF、SVG、PNG 两套尺寸、读数网页、数据表和 probe.json。核对图例、横轴单位、采样点、打印字号和边距。自动扩边会改变物理图幅。可用 font 指定已安装字体。参考线、基线、改进组在不同页保持一致。滑块用于原始点读数，图中标记始终固定于 focus。

选图时先问读者要比较什么。逐场景差值适合以零为参照的排序点图，保留退化样本。不同光通量用共尺度分面，缺少光通量与方法的交互检验时，仅描述观测到的变化。空间误差图共用色标，注明归一化和裁剪。展示选区要保存原始行列、窗口、方向变换和显示框大小。区分预设位置与事后挑出的例子。不能从渲染图片反推精确原始数值。

涉及掩膜时逐项写清训练集合、评价集合、阈值单位、零向量和空集合处理。若分亮度区间，用固定界限，记录有效像素数、排除比例和各组误差。在同一图像内按有效像素数核算整幅误差，再按原统计规则汇总。
