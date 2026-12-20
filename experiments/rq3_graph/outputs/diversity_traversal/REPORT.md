# RQ3 六团队图索引与关联启发探索性回放

## 结论

本轮恢复六个现有 AMI 系列的 200 个讨论窗口与 1,927 个 R/I 对，比较 RRF、MMR、xQuAD 及图去冗余，并评价 Hybrid、单跳扩展和 PPR。预留的十二个系列不在输入或评价范围内。

- 在预先约定的六团队留一、10% 相对直接相关性损失约束下，Graph 的标准 α-nDCG@3 接近 MMR，低于 xQuAD。四项团队级比较经 Holm 校正均为 1.0。现有证据不支持 Idea Graph 相对于强多样化基线的总体优势。
- 图方法在较高探索强度下出现较高的跨设计子领域覆盖，但直接相关性明显下降。例如 λ=0.8 的严格 α-nDCG@3 为 0.2655，R 为 0.7986；这是全数据开发点，不能作为独立测试结果。
- 对 BM25 排名较靠后的 R≥2 历史端点，单跳与 PPR 的 Recall@5 分别为 0.4933、0.4279，高于 Hybrid 的 0.2612。然而总体相关性 Recall@5 分别为 0.7393、0.7100，低于 Hybrid 的 0.7847。图的收益呈现任务依赖性。

## 1 数据来源与重要限制

本地未找到所引用的 `outputs/edge_test/REPORT.md`、原领域评分表、RRF 与图重排序产物。因此本轮是**可复现的重建回放**，无法宣称复现原先的 0.659/0.521 与 19,999 次置换结果。

依据 `six_team_v3/labels_joined.csv`、`bm25_graph/rankings.json`、`results/rankings`、`cache/embeddings` 与 `graph_snapshots` 恢复完整历史候选。图快照哈希与原 BM25、向量记录一致。R/I 来自既有模型评分，仍缺人类验证。领域标签采用固定双语词典，从卡片标题与当前讨论文本独立生成，不读取排序结果或图关系。识别出 190 个当前窗口和 1,625 个具有领域标签的查询–卡片对，137 个窗口具有严格跨领域启发候选。这些词典标签仅为探索性代理，存在多义词、遗漏和粗粒度订类问题，且与上一报告的 158 有效窗口不同。

## 2 标准指标及对照

RRF 使用 BM25 与 E5 向量名次（常数 60）；RRF Top-1 固定，每种方法同一历史池、最多三张卡。MMR 使用卡间归一化余弦相似度；xQuAD 使用历史卡片向量的至多四个聚类及均匀子主题先验；Graph 使用原历史关系边权的双向最大值作为冗余惩罚，并保留原节点和边。三者共用 0–1 的 11 个多样化权重与每查询归一化 RRF 分数；具体细节见 `protocol.json`。

- α-nDCG@3 沿用 Clarke 等（SIGIR 2008）的重复子主题折损，α=0.5，采用同一候选池的精确最佳前三排列进行归一化。多标签情况下该精确归一化与 TREC 的贪心实现可能存在细微差异。
- S-Recall@3 为已发现的合格领域占候选池全部合格领域的比例。合格领域要求 I≥2。严格版本额外要求 R<2 及领域不在当前已识别领域中。无可发现领域的窗口按 0 计入，未知当前领域的严格指标也按 0 计入。域识别代理决定这些指标的适用范围。
- Serendipity@3 使用 Ge 等（RecSys 2010）的基线外有用推荐概念，计算推荐中位于 RRF 前三之外且 I≥2 的比例。因此 RRF 自身为 0。严格版本同时要求符合跨领域启发条件。
- 因现有原始标签的复评一致性有限，以下结果不能作为人类实际启发的测量。

## 3 多样化检索结果

六团队留一验证，主参数在其余五团队中按 α-nDCG 最大与 R 损失不超过 RRF 的 10% 选择；保留所有参数点，并报告其他相关性预算。

| 方法 | 平均 R | α-nDCG@3 | S-Recall@3 | Serendipity@3 | 严格 α-nDCG@3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| RRF | 0.9723 | 0.4685 | 0.5669 | 0.0000 | 0.2272 |
| MMR | 0.9810 | 0.4643 | 0.5623 | 0.0065 | 0.2241 |
| xQuAD | 0.9771 | **0.4756** | **0.5892** | **0.0372** | **0.2421** |
| Graph | 0.9530 | 0.4681 | 0.5737 | 0.0347 | 0.2321 |

Graph 与 MMR 的 α-nDCG 差为 +0.0038，Graph 与 xQuAD 差为 −0.0075；精确团队级双侧 p 分别为 0.5、0.40625。严格版本差分别为 +0.0081、−0.0100。四项 Holm 校正均为 1.0。见 `paired_comparisons.json`。

R-NDCG@3 的团队宏平均分别为 RRF 0.5694、MMR 0.5742、xQuAD 0.5745、Graph 0.5626（无正分的窗口按零）。

50 个既有复评窗口的固定排序敏感性见 `repeat_sensitivity_summary.csv`。第一轮/第二轮 α-nDCG@3 分别为 Graph 0.4561/0.4448、xQuAD 0.4497/0.4431、MMR 0.4432/0.4478。这说明小效应存在评分敏感性；该子集没有提供独立的人类标签。

`pareto.pdf` 包含完整参数点及各方法实测非支配点。Graph 在较低 R 区域拥有严格 α-nDCG 的局部优势，较高 R 区域的 xQuAD 更有优势；不能把折线上的插值理解为已测试配置。

固定 Graph λ=1 的条件对照中，严格 α-nDCG@3 为 0.2533，等换卡量与同排名和的随机策略期望为 0.2325，同来源会议内卡片图身份随机置换的均值为 0.2167。本轮使用每窗口 199 次位置置换的描述性对照，没有联合团队层面的随机置换显著性检验。其约束与原实验不同。

## 4 正向图遍历与弱关键词端点

同一 RRF 基础排序、共享前二种子、预算与补齐规则。PPR 使用生产函数、0.85 阻尼、历史强化边权与 neutral 查询意图，同时测试统一边权 PPR。Recall 目标为 R≥2，NDCG 使用 0–3 分级评分，分母空的窗口不参与对应平均。低 BM25 子集根据各历史池中 BM25 排名后半段确定，表示词法检索困难，尚不证明多跳依赖关系。

| 方法 | R Recall@3 | R NDCG@3 | R Recall@5 | R NDCG@5 | 低 BM25 R Recall@5 | 低 BM25 R NDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybrid | 0.5734 | 0.6360 | **0.7847** | **0.6961** | 0.2612 | 0.1614 |
| One-hop | **0.5746** | **0.6366** | 0.7393 | 0.6830 | **0.4933** | **0.2723** |
| PPR | 0.5588 | 0.6292 | 0.7100 | 0.6717 | 0.4279 | 0.2638 |
| Uniform PPR | 0.5428 | 0.6224 | 0.6930 | 0.6637 | 0.4245 | 0.2547 |

独立关系端点评价仍缺完整 200 窗口的桥接标签。补充了六团队各一窗口（固定 Random(42) 从 c/d 窗口抽样）的图盲文本评审 pilot，保存 7 对潜在桥接关系，5 个窗口具有正例。逐案例评审仅查看当前讨论、早期卡片内容及来源引文，未查看对应图边或个案排名。评审由同一 Codex 完成且此前已看到聚合结果，不能当做人类验证或独立确认性 gold。

| Pilot 方法 | 端点 Recall@3 | 端点 NDCG@3 | 两端共同 Recall@5 |
| --- | ---: | ---: | ---: |
| Hybrid | 0.5333 | 0.4054 | 0.4000 |
| One-hop | 0.5333 | 0.4054 | 0.6667 |
| PPR | 0.6000 | 0.4524 | 0.6667 |
| Uniform PPR | 0.6000 | 0.4524 | 0.6000 |

这个 pilot 仅提供图关联检索可进一步研究的过程证据。完整图盲桥接标注及既有真实领域标签需要补齐后，才能采用它们作为 RQ3 的正式评价数据。

## 5 复现

在 IdeaAgent 论文工作区 PowerShell 下使用实际项目 Python 环境：

```powershell
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3/graph_diversity_replay.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3/evaluate_bridge_pilot.py
& 'D:/projects/IdeaAgent/.venv/Scripts/python.exe' -B -X utf8 experiments/rq3/replay_repeat_sensitivity.py
```

主要数据为 `frontier.csv`、`crossfit_summary.csv`、`diversity_by_query.csv`、`traversal_summary.csv`、`traversal_by_query.csv`、`rankings.json`、`bridge_pilot.csv` 与 `facet_coverage.csv`。桥接 pilot 标注独立保存于 `experiments/rq3/bridge_pilot_qrels.json`。相关性和启发评分源于原冻结文件。

## 参考

- [Carbonell & Goldstein, SIGIR 1998, MMR](https://www.cs.cmu.edu/~jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)
- [Santos et al., ECIR 2010, xQuAD](https://doi.org/10.1007/978-3-642-12275-0_11)
- [Clarke et al., SIGIR 2008, α-nDCG](https://cormack.uwaterloo.ca/novelty.pdf)
- [TREC 2009 Web Track, diversity evaluation](https://trec.nist.gov/pubs/trec18/papers/WEB09.OVERVIEW.pdf)
- [Ge et al., RecSys 2010, serendipity](https://web-ainf.aau.at/pub/jannach/files/Conference_RecSys2010.pdf)
- [HippoRAG, NeurIPS 2024](https://papers.nips.cc/paper/2024/hash/6ddc001d07ca4f319af96a3024f6dbd1-Abstract-Conference.html)
- [GraphRAG](https://arxiv.org/html/2404.16130)
