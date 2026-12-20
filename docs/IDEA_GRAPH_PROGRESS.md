# Idea Graph 进度报告

更新于 2026-12-13。记录本轮「只补充 Idea Graph」工作到当前暂停点的结果，以及下一步行动方案。

## 1. 已完成

### A1 图核心机制（graph-core，已核验）
- `src/ideaagent/idea_graph/relations.py`：`RELATIONS` 增 `dependency`，判边提示词升 `idea-relations-v2`（dependency 正例 + “仅主题相近不算”反例），校验逻辑不变。
- `src/ideaagent/idea_graph/prefilter.py`（新）：`rank_pairs(cards, limit=8)` 字符 bigram Jaccard + 度约束贪心，纯函数、确定性、无模型调用；21 卡压到 ≤84 对。
- `src/ideaagent/idea_graph/store.py`：权重 `min(1.0, base+bonus)`；`RETRIEVAL_BONUS` 默认关；新增 `idea_graph_pair_candidates` 表区分“判过无关系”与“未判定”；`ensure_relations(..., pairs=None)`；`delete_meeting` 清理新表。
- `src/ideaagent/idea_graph/retrieval.py`：抽出 `_order`，`scores` 只保留可达节点。
- `src/ideaagent/meetings/organizer.py`：判边前 `rank_pairs`，`history_context.json` 写入 `pair_counts`/`prefiltered`（写入点移到报告生成后，以便包含新卡）。
- 测试：全量 `unittest discover` **98 项通过**（基线 87 + 新增 11，约 10.6s）。

### 卡片数据回填
- `experiments/card_backfill/backfill_cards.py`：不引入 FastAPI 的轻量回填脚本，复刻 `app.complete` 的 DeepSeek 调用，逐场容错、可重跑（已就绪的卡跳过）。
- 结果：**6 张卡全部 `ready`**，`reload=ok`：

| meeting_id | rev | idea_len |
|---|---|---|
| 0dbb843a-b3cc-4720-bfc1-aad9549e017e | 1 | 217 |
| 0dbd34c1-16b2-4a29-8f2e-ad97f66f2a1e | 1 | 249 |
| 286026a5-d338-4123-ba96-8d1e7469252b | 2 | 248 |
| 312335e0-4abb-42f5-b9aa-89579a84ea70 | 1 | 262 |
| 901d5c6e-b84f-4914-943d-5dd7e788cdce | 1 | 231 |
| dd4971b7-b465-4c4e-b5b6-d774fa93861c | 1 | 292 |

### 稿件（较早提交）
- `manuscripts/overleaf-project` 提交 `722f4b5`：§3.4 / §4 时态 / intro 措辞已按“当前实现”对齐，尚未填实测数字（留待 A5）。

### 计划文档
- `docs/IDEA_GRAPH_GAPS.md`：差距清单与阶段计划（预筛措辞已改为度约束贪心）。
- `docs/IDEA_GRAPH_EXECUTION_PLAN.md`：五智能体分工与文件级验收。

## 2. 当前数据状态与约束

- 现有卡片 **6 张 → 15 个无向对、5 个查询点**（首场无历史）。
- 原计划“抽 100 对 / 显著性比较”不可行：只能做**小样本机制验证**，报告逐查询结果与置信区间，不做显著性宣称。
- AMI 20 场是不同小组单次会议，无跨会议时间线，**不能用于图检索评测**；早前四场 AMI 卡在已失效的临时目录 `work/idea-graph-prep` 中，未接入。

## 3. 暂停点

- `task-2`（A2 关系检出）、`task-3`（A3 检索）、`task-4`（A4 标注）、`task-5`（A5 稿件）均在共享任务板 **pending 未认领**。
- 尚未派发 A2/A3；本轮在数据就绪处暂停。

## 4. 下一步行动方案

1. **A2 + A3 并行**（task-2、task-3）：
   - A2 在 6 卡上抽**全量 15 对**（原“100 对”目标降级），测关系 precision/recall/空判率/边产出率，首要回答“边产出是否仍接近 0”。
   - A3 建 5 查询点三条件对比（BM25/静态 PPR/动态 PPR），锁 `source_report_revision`、空图护栏、逐字节可复现。
2. **A4**（task-4）：15 对/5 查询点的小标注，按“模型标注 + 人工抽检 20%”处理，协议里写明非双人独立。
3. **A5**（task-5）：依 A2/A3 结果改 §3.4/RQ3/§6，小样本明写“预实验”。

## 5. 决策记录

- 预筛：**度约束贪心**（非字面每卡 top-k，以守住 ≤84 硬验收）；**无时间衰减**（纯成本优化、非论文主张）。
- `co-retrieval` 强化：**默认关**，仅留消融。
- 数据来源：用户选择**回填 6 张真实卡**（DeepSeek 生成）。

## 6. 关键发现（2026-12-14）

- **真实卡判边产出率 = 0/15**：6 张回填卡两两成 15 对，`judge_pair`（v2）14 对成功判边全部返回空（1 对网络超时）。
- **不是提示词问题**：合成 sanity 对明显相关卡对，`refinement`/`objection`/`dependency` 均正确出边（`method_transfer` 被误判为 `dependency`，小瑕疵）。说明提示词在有真实关系时能出边。
- **根因是数据**：6 场会议是六个互不相关的研究方向（通用遥控器协议、ARC 视觉推理、儿童遥控器、可穿戴关节角标定、骨架动作时序先验、数字人直播文化理解），不存在跨会议的细化/质疑/依赖/方法迁移关系，故空边是**正确弃权**。
- **对论文的影响**：RQ3（跨会议关系召回）在现有真实数据上无法演示正收益；需要同主线会议数据，或受控合成演示机制本身。

## 7. 当前状态（2026-12-14 暂停）

- 用户决定：**先不做 RQ3 验证**（合成演示 / 采真实同主线会议 / 改口径三条路径均暂缓）。
- 已交付并保存：A1 图核心（`e4ef2e6`）、6 张卡回填、A2 关系评测（`363bafe`，含 0/15 结论与 sanity 证明）、稿件 `722f4b5`（§3.4/§4/§6 按当前实现对齐，RQ3 标注“未评估/计划中”，与暂停状态一致）。
- 暂停点：A3/A4/A5 未启动（task-3/4/5 在共享任务板 pending）。恢复时从“A3 三条件评测（需先定数据：合成或同主线会议）”进入。
