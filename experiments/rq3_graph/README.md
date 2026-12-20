# RQ3 图索引实验归档（探索性，非确认性）

归档于 2026-12-20。来自两个不同工作区的产物：主线「重设计 RQ3」回放位于 OneDrive 论文工作区，审计与稳健性链位于 Codex 工作区。**全部结果来自已看过的六个开发团队，属于探索性证据；预留的 12 个系列未进入确认性评价。**

## 一句话结论

现有证据不支持 Idea Graph 相对于强多样化基线的总体优势；真实图位置确实携带信息、图确实扩大探索范围，但没有证据表明图提高了同一领域内的启发质量或使用价值。

## 目录

`outputs/` 保留源目录的相对层级，脚本中的同级依赖（如 `full_pool/`、`fresh/`、`displays.csv`）无需修改即可解析；`work/` 为 `figures.py` 生成缩略图时的输出位置。

| 目录 | 内容 | 保留理由 |
| --- | --- | --- |
| `outputs/diversity_traversal/` | 主线回放：RRF / MMR / xQuAD / Graph 的六折留一、11 点参数网格、帕累托前沿，以及 Hybrid / 单跳 / PPR 的 Recall@k、NDCG@k；含 `protocol.json`、`input_hashes.json`、`paired_comparisons.json`、3 个复现脚本、`bridge_pilot_qrels.json` 与 `PROTOCOL.md` | 唯一能改写论文 RQ3 段落的主结果，优先级最高 |
| `outputs/edge_test/` | 连边身份置换（19,999 次）、等探索预算随机对照、限额试验可行性 | 唯一针对「真实图结构贡献」的强证据；对应方案中图身份置换与等预算分析 |
| `outputs/full_pool/` + 顶层主回放文件 | `replay.py`、`tests.csv`、`teams.csv`、`repeat.csv`、`displays.csv`、`REPORT.md` 及 `full_pool/` 的对比与图 | 6 队 / 24 场 / 200 窗口 / 1,927 对 R/I 的数据底座；给出「至少九个独立团队」的数学上限 |
| `outputs/yield_check/` | 曝光量 / 命中率分解、固定领域配额后的选卡质量 | 机制归因，用于写「适用条件与失败案例」，防止把覆盖提升误读为质量提升 |
| `outputs/fresh/` | 15 个新窗口配对盲评，隐藏方法、图与分数；含 `rule.md`、`blind/` 原始返回、向量缓存 | 独立桥接 gold 的 pilot 与可复用标注模板 |
| `outputs/rank_limit/` | 六折留队限距、15 个新窗的事后检查 | 唯一内部验证；同时是参数敏感性与负向案例 |
| `outputs/controlled/` | **仅** `choices.csv`、`windows.csv` | 仅作 `full_pool/compare.py` 与 `yield_check/decompose.py` 的复现输入，不保留缺卡模拟实验 |
| `artifacts/runs/rq3/` | 冻结输入缓存副本：BM25 / 向量排名、R/I 与复评标签、18 个图快照、200 个向量排名、582 个 E5 向量缓存、`prepared/` 查询与逐词稿、冻结配置与清单（838 文件 / 58 MB） | 复现所需的全部原始数据，逐字节复制自原 OneDrive 缓存，不再依赖外部工作区 |
| `scripts/` | `bm25_graph_experiment.py`、`embeddings.py`；`inventory.py`、`graph_adapter.py` 位于 `outputs/diversity_traversal/` | 各复现脚本 import 的模块与 BM25 / 编码工具 |

`artifacts/runs/rq3/` 保持与原始工作区相同的相对层级：`inventory.py` 的 `ROOT` 恰好推导到 `experiments/rq3_graph/`，主线脚本 `RUN = ROOT/'artifacts/runs/rq3'` 因此自动指向项目内副本，哈希键 `artifacts/runs/rq3/...` 也与 `input_hashes.json` 完全一致。

## 关键数字

- 多样性（六折留一，R 损失 ≤10%）：α-nDCG@3 RRF 0.4685 / MMR 0.4643 / **xQuAD 0.4756** / Graph 0.4681；四项团队级 Holm 校正后均为 1.0。
- 图遍历：低 BM25 子集的 R Recall@5 从 0.2612（Hybrid）升至 0.4933（单跳），但总体 R Recall@5 从 0.7847 降至 0.7393，PPR 为 0.7100。
- 结构消融：`edge_test` 身份置换 Holm 0.0016–0.0042，等预算双尾 Holm 0.01643–0.04973；团队 Holm 0.125。
- 机制：跨域命中增益约 78% 来自曝光量而非命中率，固定领域配额后 p=0.75 / 1.00；`fresh` 盲评覆盖 0.40→0.73，方案偏好 5 胜 6 平 4 负（p=1）。
- 样本量上限：六队符号翻转的双侧最小 p=0.03125，八项 Holm 首门槛 0.00625，**无论排序多好均无法通过**；至少九个独立团队才有数学可能。`edge_test/feasibility.csv` 给出新样本达到 p<0.01 的概率约 5.1×10⁻⁷。

## 口径差异（重要）

两套产物的评价口径不同，**不要合并 p 值或把某一套当作另一套的复现**：

- `diversity_traversal/` 是**重建回放**：领域标签为固定双语词典生成的代理，识别 190 个当前窗口、1,625 个带领域标签的查询–卡片对、5 类 facet；使用 RRF 首卡与 11 点多样化权重网格。
- `edge_test/` 等审计链沿用上轮助手的 11 主题 / 4 领域映射与英文词典，158 个可识别窗口；使用 BM25 + 向量倒数名次融合与图去冗余，不用 PPR。
- 主线 `REPORT.md` 中「本地未找到 `outputs/edge_test/REPORT.md`」是针对原论文工作区而言；本次归档已把该报告放在同级 `outputs/edge_test/`，两者是不同工作区的独立实验，不是同一结果的两个版本。

论文 `manuscripts/overleaf-project/4_experiments.tex` 的 RQ3 仍写「两名标注者独立 + 第三名裁决」「三种 PPR 条件」，与上述模型 R/I 标签 + 图去冗余 + 混合检索口径不一致。**归档不等于论文结果替换**，正式替换待 12 队确认性评价后决策。

## 复现（归档自足，无外部依赖）

所有原始数据与依赖模块已随归档复制。原先 6 处硬编码的 OneDrive 绝对路径已改为基于 `__file__` 的相对推导（指向 `artifacts/runs/rq3/`），两处 `bm25_graph_experiment.py` 引用改指 `scripts/`，主线 `OUT` 改指本归档的 `diversity_traversal/` 目录。**不需要 OneDrive、网络或额外数据**。运行条件仅为项目 `.venv` 的 Python 环境（pandas / numpy / scipy / sklearn / matplotlib）与 `src/ideaagent/idea_graph/retrieval.py`（`graph_adapter.py` 经 `D:/projects/IdeaAgent/src` 导入生产检索函数）。使用项目 Python 环境：

```powershell
# 主线
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3_graph/outputs/diversity_traversal/graph_diversity_replay.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3_graph/outputs/diversity_traversal/evaluate_bridge_pilot.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3_graph/outputs/diversity_traversal/replay_repeat_sensitivity.py
# 审计链（在各自目录内执行，详见各 REPORT.md 的「复现」段）
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -X utf8 experiments/rq3_graph/outputs/replay.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3_graph/outputs/edge_test/edge.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3_graph/outputs/yield_check/within.py
```

**已实测**（2026-12-20）：上述 3 个主线脚本，以及 `replay.py`、`full_pool/compare.py`、`edge_test/{edge,matched,feasibility,verify}.py`、`rank_limit/{test_limit,audit}.py`、`yield_check/{within,verify}.py`、`fresh/score.py` 全部在项目内副本上跑通；重算产物与归档内容字节级一致（仅 5 个 PDF 因生成时间戳不同，已恢复原始文件），关键数值如 `yield_check` 的 1.019937 / p=0.75、`edge_test` 的 Holm 0.0016–0.0042、限额概率 5.132e-7、`fresh` 覆盖 0.400→0.733 均逐项吻合。

两个**非复现入口**：`fresh/blind.py` 会发起计费 API 请求；`fresh/prepare_sample.py` 重建 15 窗盲评样本需本地 `multilingual-e5-base` 模型权重（约 1.1 GB，属运行环境，未随归档复制）。已有 `fresh/sample.json`、`fresh/blind/`、`fresh/vectors/` 缓存足以用 `fresh/score.py`、`fresh/figures.py` 重算全部统计与图。各目录下 `plan.md` / `PLAN.md` / `rule.md` 为运行前的本地规则记录，不是外部预注册。

## 未归档内容（仅留结论）

- `holdout/` 全套（含 `locked/`、`calibration/`）：2 队 4 窗小试，两轮零 2 分以上评分、κ=0.207，结论仅「未达扩展条件」；其中「九队下限、九队任一终点零差异则 p≥0.0078125」已并入上文样本量说明。
- `controlled/` 的缺卡模拟：Fisher p=0.0000426 是固定面板上的算法随机化检验，人为隐藏一张非首位卡，易被误读为确认性显著；主分析已由 `full_pool/` 覆盖。
- `validation/` 空白盲评表：未产生人工验证结果；仅保留结论「24 / 23 次判定翻转即可抹平主效应，相对文本去重仅需 5 / 6 次」。
- `work/` 中间缩略图：正式 PNG / PDF 已在各实验目录内。

## 下一步

1. 补齐独立图盲桥接 gold（当前仅 6 窗 pilot / 15 窗盲评），并复核领域标签的人类一致性。
2. 把「语义相关但字面检索困难的历史卡」的低 BM25 子集预先锁定为主终点，固定指标、图与对照。
3. 在预留 12 队上做一次预注册确认性评价，放行条件为两终点均正且团队双侧 Holm p<0.01。不要再在六队上调参。
