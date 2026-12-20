# Introduction 修改方案：承认进展 → 划清界限 → 收敛创新

> 针对 `overleaf-project/1_introduction.tex`（并联动 `2_related_work.tex` 与 `reference.bib`）。
> 目标：不再被审稿人抓住「首次图检索 / 首次主动问答 / 首次跨会话记忆」的越界声称，把贡献收敛为
> **「以研究 idea 为单位的跨会议生命周期 + 情境主动澄清 + idea 粒度图（PPR + Hebbian）复用」**。

---

## 一、诊断：当前 intro 的三个越界风险

| # | 现状 | 风险 |
|---|---|---|
| 1 | 图记忆只引了 HippoRAG（`gutierrez2024hipporag`），**完全没引** RMM / SynapticRAG / GAAMA / MapDia / LoCoMo | 「Cross-Meeting Idea Graph = 图 + PPR + 动态边权」读起来像是在声称"首次图/联想记忆"，而 GAAMA、HippoRAG、SynapticRAG 早已做图+PPR / 时间联想检索 |
| 2 | P3 只引类比检索 / Omakase / IdeationWeb，**没引** SciMON / ResearchAgent / IRIS | 「Idea Card Generator 从讨论中抽取 idea」读起来像声称"首次 idea 生成/抽取"，而 SciMON 等已从文献生成 idea |
| 3 | 三条贡献的措辞（"We propose a graph…", "We introduce an agent…"）没有任何边界从句 | 主动澄清（Ask-before-Plan / AskBench / PPP / PROPER）与跨会话记忆（RMM / LoCoMo）已是先例，容易被指 overclaim |

**核心结论**：不是"别写图 / 别写主动"，而是**每一处都要先承认既有技术、再点出你换了什么"单位/粒度/落点"**。

---

## 二、总体策略（三句话模板，贯穿全文）

1. **承认进展**（acknowledge）：`<技术>` 已是成熟做法，现有系统 `<做了什么>` `\citep{...}`。
2. **划清界限**（boundary，用 "however / do not / rather than" 转折）：现有做法召回/维护的是 `<事实/片段/话题/文档>`，**它们没有** `<维护 idea 的生命周期 / 保留质疑 / 把召回与复用绑定>`。
3. **收敛创新**（narrowed claim）：我们不是第一个做 `<图检索/主动问答/跨会话记忆>`；我们贡献的是 **`<idea 为单位的持久对象 + 溯源>`、`<按信息来源分类的选择性澄清>`、`<idea 粒度的图 + 观测复用驱动的边权更新>`**。

---

## 三、逐段修改（before → after）

### P3（科研/创意工具）——补 idea 生成先例 + 划界

在 IdeationWeb 句（`\citep{shen2025ideationweb}`）之后**新增一句**：

> Language-model systems also generate research directions directly from the literature, iterating toward novelty or turning them into experimental designs \citep{wang2024scimon,baek2025researchagent,garikaparthi2025iris}. These systems begin from papers and explicit queries, however, rather than from the half-formed ideas already circulating in a researcher's own meetings.

（要点：承认"idea 生成"已有；划界在**起点是文献还是本人会议**、以及**是否追踪跨会话变化**。）

### P4（记忆/主动）——补 RMM / SynapticRAG / GAAMA / MapDia 先例 + 关键划界句

在 Memoro/InsightToast 句之后、"Studies of interruptions…" 之前**新增一段**：

> Long-term memory systems for conversational agents already recall relevant past material as a dialogue unfolds, through layered summaries \citep{tan2025rmm}, temporal association \citep{hou2025synapticrag}, or graph-based associative retrieval with personalized PageRank \citep{gutierrez2024hipporag,paul2026gaama}, and proactive dialogue systems re-introduce past topics \citep{wu2025mapdia}. These methods retrieve facts, fragments, or topics, however; they do not carry a research idea forward as an object that keeps its proposal, its objections, and its open questions across meetings.

（这是全文最重要的"划界句"：直接点名四个最接近的先例，并用 "facts, fragments, or topics" vs "research idea as an object" 划出边界。）

### P6（Idea Graph）——把"图+PPR 是既有技术"写进正文

把 "…drawing on prior work on graph-based associative retrieval \citep{gutierrez2024hipporag}." 这句**扩写**为：

> These cards serve as starting points for personalized PageRank, which ranks other cards connected to them. Graph-based associative retrieval and personalized PageRank are established techniques \citep{gutierrez2024hipporag,paul2026gaama}; what is new here is to apply them to research ideas rather than facts, and to update each edge's strength from observed reuse rather than from the graph structure alone.

（把 "novel graph / novel PPR" 降级为"既有技术在新粒度上的应用"，新意落在 **idea 粒度 + 复用驱动的边权更新**。）

### P8（三条贡献）——每条加一句"边界从句"

**贡献 1 · Idea Card Generator**（在原文描述前加一句）：

> Whereas idea-generation systems start from the literature \citep{wang2024scimon,baek2025researchagent,garikaparthi2025iris}, IdeaAgent maintains the ideas that are already present in a researcher's own discussions. We introduce a module that turns tentative proposals …（接原文）

**贡献 2 · Context-Aware Clarification Agent**（在原文描述前加一句）：

> Proactive clarification is established for under-specified tasks \citep{zhang2024ask,zhao2026askbench,sun2026ppp}. Our contribution is to classify a missing detail by its information source—a personal constraint versus external evidence—and to defer the question to a wearable-identified opportunity, keeping each deferred question attached to the card that prompted it. （接原文）

**贡献 3 · Cross-Meeting Idea Graph**（在原文描述前加一句）：

> Graph-based and temporal memory already retrieve facts and fragments \citep{tan2025rmm,hou2025synapticrag,gutierrez2024hipporag,paul2026gaama}. IdeaAgent's graph instead stores idea-level reuse relations and is updated by observed co-use, so that a new discussion brings back an earlier proposal together with the rationale that had stalled it. （接原文）

---

## 四、句式模板（可直接复用）

- **承认**：`X has been studied as a way to <outcome> \citep{...}.` / `<Technique> is well established \citep{...}.`
- **划界（转折）**：`These methods retrieve <facts, fragments, topics, documents>, however; they do not <preserve the idea's lifecycle / keep objections / tie recall to reuse>.`
- **点出真正缺口**：`The remaining gap is therefore not <recall / asking>, but <carrying a tentative idea from one conversation to the next while preserving why it changed>.`
- **收敛创新**：`We do not claim to be the first to <graph retrieval / proactive questioning / cross-session memory>; we contribute <idea-as-unit with provenance / source-classified clarification / idea-granularity graph updated by observed reuse>.`
- **低调定位（可选，结尾）**：`We position this work as an early step toward <...>, rather than a complete solution to <...>.`

---

## 五、措辞清单：避免 vs 主张

| 避免（易被指 overclaim） | 改为主张（可辩护） |
|---|---|
| first / novel graph-based memory | 以 **Idea Card 为节点、以 idea 级复用关系为边** 的图 |
| first / novel Personalized PageRank retrieval | 将 **PPR 用于 idea 卡片排序**（PPR 为既有技术：HippoRAG、GAAMA） |
| first / novel associative recall | **对研究 idea 做联想召回，并带回质疑与状态** |
| first proactive questioning / clarification | **按信息来源分类**（个人约束 vs 外部证据）的选择性澄清 |
| first cross-session / long-term memory | **跨会议的持久 idea 对象**（含溯源 + 生命周期） |
| first to re-surface past ideas in meetings | **把早先 idea 连同"曾使其搁置的原因"一起带回**，供复用判断 |
| novel graph / novel PageRank / novel edge update | **边权由观测到的复用 Hebbian 式更新**（算法本身不声称新，新在绑定到复用） |

---

## 六、Related Work 增补（`2_related_work.tex`）

**§3 Research Assistants and Idea Development**——在 Omakase/IdeationWeb 之后加：

> Language-model systems also generate research directions directly from the literature, iterating toward novelty \citep{wang2024scimon} or operationalizing them into experiments \citep{baek2025researchagent,garikaparthi2025iris}. They begin from papers and queries rather than from ideas voiced in the user's own meetings, and they do not track how a single idea changes across sessions.

**§4 Personal Memory and Proactive Assistance**——在 HippoRAG 之后、划界句之前加：

> Beyond single-session aids, memory systems for dialogue maintain cross-session state: reflective memory management summarizes at multiple granularities and adapts retrieval online \citep{tan2025rmm}; SynapticRAG adds temporal triggering and synaptic propagation to recall conversation fragments \citep{hou2025synapticrag}; HippoRAG and GAAMA combine knowledge graphs with personalized PageRank for associative recall \citep{gutierrez2024hipporag,paul2026gaama}; and proactive dialogue systems re-introduce past topics from conversational history \citep{wu2025mapdia}. These systems retrieve facts, fragments, or topics, however; they do not maintain a research idea as an object with a proposal, objections, and open questions, nor update it as the researcher reuses it.

**§5 Clarification and Interruption Timing**——在 AskBench 之后加：

> Training agents for proactivity and personalization formalizes the cost of asking alongside task success and preference adherence \citep{sun2026ppp}, and PROPER agents generate and rank candidate knowledge-gap dimensions \citep{kaur2026proper}. These methods clarify under-specified tasks; IdeaAgent applies selective clarification to an evolving research idea and ties each answer back to the card that prompted the question.

---

## 七、需新增的 bib 条目（可直接整段粘贴到 `reference.bib`）

```bibtex
@inproceedings{tan2025rmm,
    title = "In Prospect and Retrospect: Reflective Memory Management for Long-term Personalized Dialogue Agents",
    author = "Tan, Zhen and Yan, Jun and Hsu, I-Hung and Han, Rujun and Wang, Zifeng and Le, Long and Song, Yiwen and Chen, Yanfei and Palangi, Hamid and Lee, George and Iyer, Anand Rajan and Chen, Tianlong and Liu, Huan and Lee, Chen-Yu and Pfister, Tomas",
    booktitle = "Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)",
    month = jul, year = "2025", address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.acl-long.413/",
    doi = "10.18653/v1/2025.acl-long.413", pages = "8416--8439"
}

@inproceedings{hou2025synapticrag,
    title = "{S}ynaptic{RAG}: Enhancing Temporal Memory Retrieval in Large Language Models through Synaptic Mechanisms",
    author = "Hou, Yuki and Tamoto, Haruki and Zhao, Qinghua and Miyashita, Homei",
    booktitle = "Findings of the Association for Computational Linguistics: ACL 2025",
    month = jul, year = "2025", address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.findings-acl.1048/",
    doi = "10.18653/v1/2025.findings-acl.1048", pages = "20422--20436"
}

@inproceedings{wu2025mapdia,
    title = "Interpersonal Memory Matters: A New Task for Proactive Dialogue Utilizing Conversational History",
    author = "Wu, Bowen and Wang, Wenqing and Li, Haoran and Deng, Yunhan and Li, Ying and Yu, Jingsong and Wang, Baoxun",
    booktitle = "Proceedings of the 29th Conference on Computational Natural Language Learning",
    month = jul, year = "2025", address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.conll-1.4/",
    doi = "10.18653/v1/2025.conll-1.4", pages = "47--67"
}

@inproceedings{maharana2024locomo,
    title = "Evaluating Very Long-Term Conversational Memory of {LLM} Agents",
    author = "Maharana, Adyasha and Lee, Dong-Ho and Tulyakov, Sergey and Bansal, Mohit and Barbieri, Francesco and Fang, Yuwei",
    booktitle = "Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)",
    month = aug, year = "2024", address = "Bangkok, Thailand",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2024.acl-long.747/",
    doi = "10.18653/v1/2024.acl-long.747", pages = "13851--13870"
}

@inproceedings{wang2024scimon,
    title = "{S}ci{MON}: Scientific Inspiration Machines Optimized for Novelty",
    author = "Wang, Qingyun and Downey, Doug and Ji, Heng and Hope, Tom",
    booktitle = "Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)",
    month = aug, year = "2024", address = "Bangkok, Thailand",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2024.acl-long.18/",
    doi = "10.18653/v1/2024.acl-long.18", pages = "279--299"
}

@inproceedings{baek2025researchagent,
    title = "{R}esearch{A}gent: Iterative Research Idea Generation over Scientific Literature with Large Language Models",
    author = "Baek, Jinheon and Jauhar, Sujay Kumar and Cucerzan, Silviu and Hwang, Sung Ju",
    booktitle = "Proceedings of the 2025 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (Volume 1: Long Papers)",
    month = apr, year = "2025", address = "Albuquerque, New Mexico",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.naacl-long.342/",
    doi = "10.18653/v1/2025.naacl-long.342", pages = "6709--6738"
}

@inproceedings{garikaparthi2025iris,
    title = "{IRIS}: Interactive Research Ideation System for Accelerating Scientific Discovery",
    author = "Garikaparthi, Aniketh and Patwardhan, Manasi and Vig, Lovekesh and Cohan, Arman",
    booktitle = "Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics (Volume 3: System Demonstrations)",
    month = jul, year = "2025", address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.acl-demo.57/",
    doi = "10.18653/v1/2025.acl-demo.57", pages = "592--603"
}

@inproceedings{kaur2026proper,
    title = "{PROPER} Agents: Proactivity Driven Personalized Agents for Advancing Knowledge Gap Navigation",
    author = "Kaur, Kirandeep and Gupta, Vinayak and Gupta, Aditya and Shah, Chirag",
    booktitle = "Findings of the Association for Computational Linguistics: ACL 2026",
    month = jul, year = "2026", address = "San Diego, California, United States",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2026.findings-acl.2082/",
    doi = "10.18653/v1/2026.findings-acl.2082", pages = "41951--41975"
}

@misc{paul2026gaama,
    title = {GAAMA: Graph Augmented Associative Memory for Agents},
    author = {Paul, Swarna Kamal and Sharma, Shubhendu and Sareen, Nitin},
    year = {2026},
    eprint = {2603.27910}, archivePrefix = {arXiv}, primaryClass = {cs.AI},
    url = {https://arxiv.org/abs/2603.27910}
}

@misc{sun2026ppp,
    title = {Training Proactive and Personalized LLM Agents},
    author = {Sun, Weiwei and Zhou, Xuhui and Du, Weihua and Wang, Xingyao and Welleck, Sean and Neubig, Graham and Sap, Maarten and Yang, Yiming},
    year = {2026}, note = {COLM 2026},
    eprint = {2511.02208}, archivePrefix = {arXiv}, primaryClass = {cs.AI},
    url = {https://arxiv.org/abs/2511.02208}
}

@misc{packer2023memgpt,
    title = {MemGPT: Towards LLMs as Operating Systems},
    author = {Packer, Charles and Fang, Vivian and Patil, Shishir G. and Lin, Kevin and Wooders, Sarah and Gonzalez, Joseph E.},
    year = {2023},
    eprint = {2310.08560}, archivePrefix = {arXiv}, primaryClass = {cs.AI},
    url = {https://arxiv.org/abs/2310.08560}
}
```

> 注：`packer2023memgpt` 属可选（related work §4 如需把"记忆层次管理"这条线补全时再引）；`maharana2024locomo` 用于支撑"跨会话记忆已有评测，但非 idea 单位"的论证。二者可只进 related work、不进 intro，以保持 intro 精炼。
