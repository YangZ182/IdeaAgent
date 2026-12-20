# 场内说话人归类 · 结果（第一步，20 场 AMI）

运行时间：2026-12-08。提取器：`extract.py`（复用 `speaker-threshold-pilot/extract_annotated.py` 逻辑）。
输入 20 场 `AMI *.m4a`，排除 ES2003b/c；ES2003a 复用上一轮结果（核对 hash/模型/快照/版本一致）。

## 覆盖与失败

- 20 场全部完成，40 个半段，0 失败。
- 20 场 × 4 人 = 80 人。可评分（前后半段声纹均有效）78 人，覆盖率 97.5%。
- 失效 2 人：ES2010a 前半段 1 人、IS1001a 后半段 1 人（干净语音不足 3 秒，向量记为无效，未冒充负例）。

## 主指标（场内闭合集）

| 指标 | 值 |
|---|---|
| top-1 归类准确率 | **76 / 78 = 97.4%**（随机基线 1/K = 25%） |
| 固定 0.5：同人命中（召回） | 73 / 78 = **93.6%** |
| 固定 0.5：异人误接受（FAR） | 1 / 228 = **0.44%** |
| 0.5 下两两判定准确率 | 98.0% |

## 分数分布

- 同人对（78）：min 0.161，max 0.933。
- 异人对（228）：min −0.074，max 0.586。

## 汇总混淆矩阵（18 个标准 A/B/C/D 场，72 次判定）

对角线 A=18 / B=18 / C=17 / D=18，唯一错误 C→D（IS1004a）。
另 1 个 top-1 错误在 IS1001a（3 人场，未计入 4×4）。

## 值得注意

- 5 个同人对低于 0.5（ES2003a、ES2011a、ES2013a、IS1004a、IS1001a）；其中 ES2003a/ES2011a/ES2013a 三人虽 <0.5 仍被 top-1 正确归类——0.5 比 argmax 更严。
- 唯一误接受在 ES2015a（异人对 0.586）。

## 产物

- `results/attribution.csv`（逐场 + pooled）
- `results/pairs.csv`（全部同人/异人配对分数）
- `results/decisions.csv`（每个 probe 的 top-1 判定）
- `results/confusion_matrix.csv`（汇总 4×4）
- `results/summary.json`
- 图：`artifacts/figures/speaker-attribution/figure1_attribution.png/.svg`、`artifacts/figures/speaker-attribution/figure2_scores.png/.svg`
