## Research Brief

基线为已确认的 IdeaAgent 20 页大纲及来源记录，已有四项核心研究与三个可穿戴产品。本补充仅填补选择性澄清与问题价值、混合主动控制、会议目标反思、活动断点与可打扰性、记忆与跨会议连续性五类背景缺口。面向学术汇报，目标是支持研究定位和公平比较，不改变项目成果或替代真实实验。公开来源允许检索，项目材料仍为自身结果的依据。共补充九篇原始研究，并核对四项已有核心工作的元数据。

## 选择性澄清与问题价值

**Kuhn et al., 2023**  CLAM: Selective Clarification for Ambiguous Questions with Generative Language Models
CLAM 将选择性澄清分为歧义检测、生成追问和答复后回答，并使用带特权信息的模拟用户自动评价多轮对话。它处理已由用户提出的问题，不能直接证明从多人讨论主动发现研究前提的能力。 [F001]
证据范围：论文摘要、§3–5；模拟澄清问答，非真实科研会议研究；书目信息：arXiv:2212.07769v2，2023-02-20。 [F001]

**Kobalczyk et al., 2025**  Active Task Disambiguation with LLMs
Active Task Disambiguation 将歧义消解建模为贝叶斯实验设计，采样兼容解和候选问题，以预期信息增益减成本选择问题。实验包括二十问与代码生成；实验中成本设为常数，代码任务通过程序执行取得答案和检验兼容性。 [F002]
证据范围：§2–4；可操作化的信息增益先例，尚不能外推真实科研研究决定的效用；书目信息：arXiv:2502.04485v1，2025-02-06。 [F002]


## 混合主动交互与控制

**Horvitz, 1999**  Principles of Mixed-Initiative User Interfaces
Horvitz 提出混合主动界面原则，强调用户目标不确定性、自动动作成本收益、注意与时机，并把对话作为行动和不行动之外的选项，以 LookOut 日程辅助系统说明预期效用决策。 [F003]
证据范围：原文原则、预期效用与对话章节；设计原则和示例系统，不作为IdeaAgent效益证据；书目信息：CHI '99，159–166；DOI 10.1145/302979.303030。 [F003]

**Chen et al., 2025**  Are We On Track? AI-Assisted Active and Passive Goal Reflection During Meetings
Are We On Track? 以 15 名知识工作者的真实会议数据进行技术探针研究，对比被动可视反馈与主动提问。主动介入可引发即时反思与行动，也有打断讨论的风险；提出反思内容、时机与参与者的设计权衡。 [F004]
证据范围：作者机构摘要与书目；技术探针，评价会议目标反思，未评价会后文献检索约束传播；书目信息：CHI '25，22页；DOI 10.1145/3706598.3714052。 [F004]


## 活动断点与可打扰性

**Iqbal & Bailey, 2008**  Effects of Intelligent Notification Management on Users and Their Tasks
Iqbal 与 Bailey 的通知管理系统使用统计模型把通知延迟至任务断点。两项研究分别检验断点检测和通知安排的用户影响；相较立即投递，断点投递减少挫折与反应时间，通知相关性影响适合的断点类型。 [F005]
证据范围：原论文摘要和实验；桌面任务断点与通知安排，不等于手机运动识别或科研澄清收益；书目信息：CHI '08，93–102；DOI 10.1145/1357054.1357070。 [F005]

**Obuchi et al., 2016**  Investigating interruptibility at activity breakpoints using smartphone activity recognition API
Obuchi 等在 30 人、4 天的野外研究中考察智能手机活动识别 API 支持的断点通知。摘要报告步行转静止情形下最佳情况响应时间改善 70.0%；该值是特定情形的结果，不能当总体平均或移用为IdeaAgent效果。 [F006]
证据范围：作者机构记录与摘要；未取得该页之外全文，保留 best-case 与场景条件；书目信息：UbiComp 2016 Adjunct，1602–1607；DOI 10.1145/2968219.2968556。 [F006]


## 记忆与跨会议连续性

**Zulfikar et al., 2024**  Memoro: Using Large Language Models to Realize a Concise Interface for Real-Time Memory Augmentation
Memoro 用对话上下文推断记忆需求、检索历史并通过骨传导耳机给出简短反馈。20 人对话研究报告较少设备交互时间及较高回忆信心。Queryless Mode 仍需用户触发；实验使用键盘触发键，文中移动场景设想为戒指按钮。 [F007]
证据范围：原论文§3、§5及摘要；对话内记忆辅助，Queryless不代表无需触发的全自主推送；书目信息：CHI '24；DOI 10.1145/3613904.3642450。 [F007]

**Park et al., 2023**  Generative Agents: Interactive Simulacra of Human Behavior
Generative Agents 用自然语言记录经验，检索记忆、形成反思并规划行为，在含 25 个代理的交互沙盒中展示社会行为；消融评价观察、规划与反思对行为可信度的作用。其对象是模拟代理，不证明真实科研历史记忆的正确性或收益。 [F008]
证据范围：原论文摘要、§4、§6–7；模拟行为与架构消融；书目信息：UIST '23；arXiv v2 2023-08-06；DOI 10.1145/3586183.3606763。 [F008]

**Vanukuru et al., 2025**  Designing Interfaces that Support Temporal Work Across Meetings with Generative AI
Vanukuru 等从真实周期性会议的探索分析出发，以回顾与前瞻组织跨会议时间性工作，提出框架、工具及界面概念与原型，支持跨多个时间尺度的知识工作。 [F009]
证据范围：作者机构摘要与书目；作者全文链接因体积限制未读取，不追加未核实样本量或效果；书目信息：DIS '25，21页；DOI 10.1145/3715336.3735833。 [F009]


## 已有核心工作元数据与边界

**Abolnejadian & Brehmer, 2026**  InsightToast: Proactive Information Retrieval & Glanceable Visualization in the Side Channel of Data-Rich Meetings
InsightToast 实时监测会议发言，识别信息需求并主动检索，通过简短文字与图表呈现可追溯结果。原文将输出关联到触发发言和底层资料；比较研究为 16 人的政策决策任务。 [F010]
证据范围：原论文摘要、§4及arXiv书目；政策任务不等于科研调研验证；书目信息：UIST '26；arXiv:2608.31115v2，2026-09-04；DOI 10.1145/3830398.3830522。 [F010]

**Siangliulue et al., 2026**  Omakase: proactive assistance with actionable suggestions for evolving scientific research projects
Omakase 监测项目文档，推断及时科研问题，再把深度研究输出整理成与项目相关的行动建议。论文摘要的 N=42 汇总多个研究；其形成性观察阶段为 28 人、8 周，不能把42人当作单次统一实验。 [F011]
证据范围：原论文摘要、§3.2与系统章节；本次未确认正式发表会议；书目信息：arXiv:2604.08898v1，2026-04-10。 [F011]

**Radensky et al., 2026**  Scideator: Human-LLM Compound System for Scientific Ideation through Facet Recombination and Novelty Evaluation
Scideator 从用户提供及相关论文中提取目的、机制、评估要素，支持要素重组、类比检索和新颖性检查。当前 v7 标明 ACM CAIS 2026；早期 arXiv 首发为2024年，引用当前结果时应说明版本。 [F012]
证据范围：原论文v7图1、摘要与会议信息；与原始2024预印本版本区分；书目信息：ACM CAIS '26；arXiv:2409.14634v7，2026-05-16；DOI 10.1145/3786335.3813161。 [F012]

**Wu et al., 2026**  “Excuse me, may I say something…” CoLabScience, A Proactive AI Assistant for Biomedical Discovery and LLM-Expert Collaborations
CoLabScience 用 PULI 学习在科研讨论中何时介入与如何提出建议，主要实验基于 PubMed 派生的模拟科研对话。另请两名有生物医学背景的硕士研究者盲评100对干预回复；这不构成真实科研团队长期使用研究。 [F013]
证据范围：原论文摘要与§5.6；模拟数据加人工评分，不能称无人类评价；书目信息：arXiv:2604.15588v1，2026-04-16；arXiv注释标明ACL 2026 Main Conference。 [F013]

## 对研究定位的含义

以下为基于已列事实的定位推论，不作为论文已证明的结果：选择性提问、信息增益、混合主动控制、断点投递、记忆检索和跨会议延续均有先例。IdeaAgent 可聚焦真实科研讨论中尚未明确提出的决策前提，以及答复对检索约束和建议的可复核影响。是否超过通用 Agent，需要同资源对照；运动识别分数不能代替可打扰性实验。

## 需要保留的差异与不确定性

Scideator 的年份须跟随所用版本。活动断点论文以 Obuchi 为第一作者，且属于 Adjunct。Memoro 的 Queryless 模式仍需触发；CoLabScience 有人工评分，但主要材料为模拟对话。未确认的发表 venue 不补写。部分原始论文全文链接访问受限，只采用已打开的原始摘要与机构书目所支持的窄事实。