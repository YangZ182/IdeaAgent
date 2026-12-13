# Idea Graph 执行计划（按智能体分工）

更新于 2026-12-13。范围：`src/ideaagent/idea_graph/`、`meetings/organizer.py` 接线、`experiments/` 两个评测目录、`manuscripts/overleaf-project` 的三节。卡片字段与 RQ1 不在其中。

基线：`.venv\Scripts\python.exe -m unittest discover -s tests -t .` → 87 项通过，约 8 秒。该命令在 DSH 沙箱内会因 `tempfile` 的 chmod 被拒而失败，需在沙箱外运行或一次性授权。

## 1. 分工总览

| 智能体 | 模块 | 独占写域 | 依赖 | 预计 |
|---|---|---|---|---|
| `graph-core` | 图核心机制 + 编排接线 | `src/ideaagent/idea_graph/`、`src/ideaagent/meetings/organizer.py`、`tests/unit/test_idea_graph.py`、`tests/unit/test_graph_prefilter.py`、`tests/integration/test_idea_graph_workflow.py` | — | 1 天 |
| `eval-relation` | 关系检出评测 | `experiments/relation_quality/` | A1 | 2–3 天 |
| `eval-retrieval` | 三条件检索评测 | `experiments/graph_retrieval/`（不含 `annotations/`） | A1 | 3–4 天 |
| `annotation` | 池化标注与一致性 | `experiments/graph_retrieval/annotations/` | A3 的 manifest | 2 天 |
| `paper` | 稿件 §3.4 / §4 / §6 | `manuscripts/overleaf-project/{3_methodology,4_experiments,6_limitations}.tex` | A2 + A3 | 1 天 |

写域不重叠；`graph-core` 独占 `organizer.py`，避免两个智能体同时改同一文件的等待逻辑。

## 2. 各智能体的文件与职责

### A1 `graph-core`

| 文件 | 动作 | 负责什么 |
|---|---|---|
| `src/ideaagent/idea_graph/relations.py` | 改 | `RELATIONS` 增 `dependency`；判边提示词升到 `idea-relations-v2`，加 dependency 正例与“仅主题相近不算”反例；`judge_pair` 校验保持“ID/方向/枚举/有限权重大于 0”四项 |
| `src/ideaagent/idea_graph/prefilter.py` | 新建 | `rank_pairs(cards, limit=8)`：字符 bigram Jaccard，度约束贪心（每卡伙伴数 ≤8），纯函数、无模型调用；把 21 张卡的全量 210 对压到 ≤84 对 |
| `src/ideaagent/idea_graph/store.py` | 改 | 权重 `min(1.0, base + bonus)`；`RETRIEVAL_BONUS` 开关默认关（事件仍记录，不参与权重）；新增 `idea_graph_pair_candidates` 表记录“未判定”，区分“判过且无关系”和“没判”；`ensure_relations(cards, complete, pairs=None)` 接受预筛结果 |
| `src/ideaagent/idea_graph/retrieval.py` | 改 | 抽出 `_order(seeds, expanded, direct, limit)`；`scores` 只返回可达节点，避免下游误把全图分数当排序依据 |
| `src/ideaagent/meetings/organizer.py` | 改 | `ensure_relations` 前先 `rank_pairs`；`graph_snapshot` 增加 `pair_counts` 与 `prefiltered`，供事后审计 |
| `tests/unit/test_idea_graph.py` | 改 | 现有 `0.62` 断言改为显式开启 `RETRIEVAL_BONUS` 后成立；新增 dependency 合法/非法、截断、开关、预筛计数 |
| `tests/unit/test_graph_prefilter.py` | 新建 | 同主题卡高分段、无关卡低分段、上限与确定性 |
| `tests/integration/test_idea_graph_workflow.py` | 改 | 断言编排在 21 卡场景下判边次数 ≤84；图不可用时仍回退到直接历史 |

约定：`dependency` 方向语义写进提示词与测试注释（A 的问题以 B 为前提），避免与 `refinement` 混淆。

### A2 `eval-relation`

| 文件 | 动作 | 负责什么 |
|---|---|---|
| `experiments/relation_quality/sample_pairs.py` | 新建 | 分层抽样 100 对：同场/跨场 × 时间近/远 × 同人物/跨人物；输出 `pairs.csv` 与 `manifest.json`（含分层计数、随机种子、卡片版本） |
| `experiments/relation_quality/label_sheet.py` | 新建 | 生成 `label_sheet.md`：两张卡的 idea、证据片段、会议时间；**不显示系统判边结果**，避免锚定 |
| `experiments/relation_quality/score.py` | 新建 | 读 `labels.csv` 与系统 `decisions.csv`，出各关系 precision/recall、空判率、边产出率、混淆矩阵 |
| `experiments/relation_quality/test_score.py` | 新建 | 手算样例校验 precision/recall 与混淆矩阵 |
| `experiments/relation_quality/README.md` | 新建 | 复现步骤、prompt 版本与结果的对应关系 |

### A3 `eval-retrieval`

| 文件 | 动作 | 负责什么 |
|---|---|---|
| `experiments/graph_retrieval/dataset.py` | 新建 | 构建查询点（每场为 query，候选为其更早的卡）；锁 `source_report_revision`；生成 `manifest.json` 并内置“无未来会议”断言 |
| `experiments/graph_retrieval/conditions.py` | 新建 | `transcript_similarity()`（默认 BM25，可插拔 embedding）、`static_ppr()`、`dynamic_ppr()`，统一返回有序 card 列表 |
| `experiments/graph_retrieval/metrics.py` | 新建 | Recall@5、NDCG@5、P@5、Hit@5、bootstrap 95% CI（1000 次重采样） |
| `experiments/graph_retrieval/run.py` | 新建 | 三条件 × 查询点跑批；消融开关（意图加权、dependency 边、co_retrieval）；导出 `runs.csv` / `summary.csv` / `metrics.json`；边数为 0 时显式报错 |
| `experiments/graph_retrieval/test_metrics.py` | 新建 | 手算 NDCG/Recall 样例，防止指标实现错位 |

### A4 `annotation`

| 文件 | 动作 | 负责什么 |
|---|---|---|
| `experiments/graph_retrieval/annotations/protocol.md` | 新建 | 4 级相关性定义、示例、裁决与弃权规则 |
| `annotations/labels_a.csv`、`labels_b.csv` | 新建 | 两名标注者独立结果 |
| `annotations/adjudicated.csv` | 新建 | 第三人对分歧的裁决 |
| `annotations/kappa.py` | 新建 | Cohen's κ、分歧清单、覆盖率检查 |

### A5 `paper`

| 文件 | 动作 | 负责什么 |
|---|---|---|
| `manuscripts/overleaf-project/3_methodology.tex` | 改 | §3.4 终稿：依赖集合、种子来源、权重公式含截断、判边缓存与预筛、意图加权显式披露 |
| `manuscripts/overleaf-project/4_experiments.tex` | 改 | RQ3 由“计划”改为“已完成”，填 Recall@5/NDCG@5 与 CI、κ、消融表 |
| `manuscripts/overleaf-project/6_limitations.tex` | 改 | 收窄为“单一研究者数据、标注规模、图增益未显著”三类 |

## 3. 顺序与排期

```text
D0      A1（代码 0.5 天 + 测试与接线 0.5 天）
D1-D3   A2 ∥ A3
D3-D4   A4（A3 产出 manifest 后开工）
D5      A5
```

A2 与 A3 只读运行库与卡片，互不改文件，可并行；A4 需要 A3 的池化 top-5，故排在 manifest 之后。

## 4. 验收标准

```text
# 全量回归（沙箱外）
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

- A1：87 项基线全绿 + 新增 ≥8 项用例；`0.95 + 2 场共现 = 1.0`；默认配置下 co_retrieval 不加权；21 卡场景判边调用 ≤84；`grep -n "dependency" src/ideaagent/idea_graph/relations.py` 命中枚举与校验分支。
- A2：`pairs.csv` 100 对无重复且分层计数齐全；`score.py` 在样例上跑通；给出 v1 提示词的真实产出率与各关系 precision。
- A3：`manifest.json` 断言通过；同一 manifest 两次运行 `runs.csv` 逐字节一致；`summary.csv` 覆盖 3 条件 × 4 指标 + CI；空图时 `run.py` 非零退出并打印原因。
- A4：κ 有数值、分歧清单与 adjudicated 行数一致、池化覆盖率 100%。
- A5：intro / method / exp / limitation 四处对关系集合、种子来源、权重公式的措辞一致；文中数字与 `metrics.json` 逐项对应；单独提交、不夹带其他改动。

## 5. 风险

1. **A1 的开关改动会破坏现有断言**（`0.62` 来自 co_retrieval）。必须同一次提交内改测试，否则后续所有智能体的回归都红。
2. **A3 若在空图上跑**，三条件会输出完全相同的结果。`run.py` 的显式报错是护栏，不要为了“先跑通”把它降级成 warning。
3. **A4 的标注质量**决定 A5 能写多强。若凑不齐两名标注者，改为“模型标注 + 人工抽检 20%”，并在 §4 写明，不能写成双人独立。
4. **A5 依赖 A2/A3 的最终数字**。数字未定时只写方法，不要先写结论再回填。
