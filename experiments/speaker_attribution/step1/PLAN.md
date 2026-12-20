# 场内说话人归类准确率 · 第一步（20 场 AMI）

## 目标

统计每场会议内，说话人归类结果与 AMI 官方标注说话人的对应比例。
第一步只做场内的闭合集分类；跨会议（系列会议认人）留到下一步。

## 数据与方法

- 输入：`data/datasets/` 下 20 场 `AMI *.m4a`。排除额外的 ES2003b/c。
- 真值：`annotations.zip` 的 `segments/{code}.{agent}.segments.xml` + `corpusResources/meetings.xml`
  （agent → global_name）。场内的 agent 字母即本场说话人。
- 提取：复用 `speaker-threshold-pilot/extract_annotated.py` 的标注辅助干净声纹逻辑——
  官方发言区间减去他人重叠、每人每半段最多 30 秒、10 秒块、时长加权平均 + L2 归一化，
  模型 pyannote/speaker-diarization-community-1（与生产同 embedding）。
- 划分：每场前后两半，中间留 10 秒间隔。前半=enroll，后半=probe。
- ES2003a 复用上一轮已完成结果，先核对输入 hash / 模型 / 快照 / 版本一致。

## 评分（场内，闭合集）

- 每个 probe（后半段某人声纹）与 K 个 enroll（前半段各人声纹）比较，取余弦最大者为归类结果。
- 主指标：top-1 归类准确率 = 正确归类人数 / 可评分人数（基线 1/K）。
- 固定阈值 0.5：同人对（对角线）≥0.5 为命中（召回），异人对（非对角）≥0.5 为误接受。
- 只统计同场同人（agent 相同）为“同人”，同场不同 agent 为“异人”；不跨会议。

## 输出

- `results/attribution.csv`、`results/pairs.csv`、`results/confusion_matrix.csv`、`results/summary.json`
- 图在 `artifacts/figures/speaker-attribution/` 单独绘制：Figure 1 每场 top-1 准确率 + 汇总 4×4 混淆矩阵；Figure 2 同人/异人分数分布 + 0.5 参考线。

## 命令

```powershell
.\.venv\Scripts\python.exe .\experiments\speaker-attribution-step1\extract.py
.\.venv\Scripts\python.exe .\experiments\speaker-attribution-step1\score.py
.\.venv\Scripts\python.exe .\artifacts\figures\speaker-attribution\plot.py
```
