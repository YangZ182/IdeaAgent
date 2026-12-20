# IdeaAgent ACL 投稿 Introduction 范式与定位分析报告

> 依据：7 篇论文前 3 页（含 Introduction 及同页 Abstract / Related Work / Task Definition）。`>` 后为英文原句＋中文直译，均出自所读文本；PDF 断词连字符与页码残留已按原句还原。未见于文本者不作陈述。结论先行见 §5。

## 1. 逐篇推导链与创新落点

### 1.1 ProActor（ACL 2026，主动时机）
① 起点是"反应式→预期式"范式转移。② 把 prompting / SFT / reward 等收窄到对话式任务调度并判其失效。③ 第一缺口是**标签形式**：> "proactive behavior allows multiple valid timing choices rather than a single correct answer (Sodhi et al., 2023), making SFT unsuitable because reproducing exact reference timings penalizes valid alternatives" / 「主动行为允许多个有效时机而非单一答案，SFT 因复现精确时机会惩罚有效替代方案而不适用」。④ 第二缺口是缺量化（"readiness and termination" 等时机因素），叠加缺自动标注与 RL 算力瓶颈。⑤ 收敛为："何时主动"能否可标注、可度量、可优化？**创新落在"转化为可标注问题＋新指标"**：> "generating full opportunity time windows instead of rigid point labels" / 「生成完整机会时间窗而非僵化点标签」，以 reference actions 为锚定义 timing quality / alignment，用 turn-level GRPO 求解；其 oracle 可 "access to the full conversation—including future turns"，属**离线 hindsight 标注**而非在线输入。

### 1.2 FAMER（ACL 2026，沟通预算下的偏好适应）
① 现象：长期重复交互中用户不愿反复下指令。② 矛盾：适应需信息，但 > "Frequent clarification or excessive communication can interrupt interaction and increase user burden" / 「频繁澄清或过度交流会打断交互、增加用户负担」。③ 缺口靠场景失真的引用：ad-hoc teamwork / ZSC 多在棋类与网格，> "These settings lack realistic embodied actions, natural language interaction, and human-like, value-driven preferences" / 「这些设定缺真实具身动作、自然语言交互与类人价值偏好」；LLM agent 又多假设目标已知或偏好静态。④ 收敛为"有限沟通内快速对齐"。⑤ 以 HA-Desire（value-driven proxy user）＋ FAMER（记忆、欲望推理、反思式高效沟通）作答。**创新落在"定义新任务＋新评测环境"**：把"少打扰"变成可测的 communication efficiency，策略是**靠推断少问**。

### 1.3 ProactiveEval（ACL 2026，统一评测）
① 现象：反应式交互有认知负担、削弱动机、限制自主解题。② 承认主动对话工作已多，却把矛盾从"能力不足"转为"**评测不可比**"。③ 缺口是共同体碎片化：> "existing evaluation frameworks often rely on datasets for specific tasks and domains, employ inconsistent evaluation criteria, and utilize disparate metrics" / 「现有评测依赖领域专用数据集、标准不一、指标分散」，故 > "there is an urgent need for a unified evaluation framework" / 「亟需统一评测框架」。④ 研究问题即"能否跨领域统一评估主动性"。⑤ 先形式化再规模化：> "ProactiveEval divides proactive dialogue into two key tasks: target planning and dialogue guidance" / 「把主动对话拆为目标规划与对话引导」，配 LLM-as-a-judge、328 环境 / 6 域 / 22 模型。**创新落在"新任务分解＋新评测维度＋基准"**；其 Ambiguous Instruction 领域仅 "Seek clarification about vague elements in the user's instructions"（槽位级）。

### 1.4 SAGE-Agent（Findings ACL 2026，结构化不确定性）
① 现象：工具调用智能体遇含糊指令即错误调用。② 以 API schema"一查询映射多个合法配置"放大矛盾。③ 缺口是**空间错误**：> "Current methods operate primarily in unstructured language spaces—generating clarifying questions as arbitrary text sequences through prompting strategies" / 「现有方法在非结构化语言空间把澄清问题生成为任意文本序列」，故"过度澄清低影响细节、澄清不足关键信息"；Figure 1 另列 "Assumes default phone number for Maya" 为失败。④ 研究问题：> "The key challenge is determining which clarifying question provides the most value—too many questions frustrate users, while too few lead to incorrect executions" / 「关键挑战是判定哪个问题价值最高——太多惹恼用户，太少导致错误执行」。⑤ 在参数 / 值域空间建模，> "cleanly separating specification uncertainty (what the user wants) from model uncertainty (what the LLM predicts)" / 「干净区分规格不确定性与模型不确定性」，用 EVPI 定"问什么 / 何时停"、cost 防冗余，并建 ClarifyBench。**创新落在"新形式化＋可计算判据＋新基准"**；评测仍 "Evaluation compares ground truth tool calls with agent-generated actions"（比对真值工具调用）。

### 1.5 Ask-before-Plan（Findings EMNLP 2024，规划前澄清）
① 现象：智能体难消化含糊指令。② 缺口用**两点编号清单**：> "(1) The exclusive reliance on query understanding for clarification without considering the observations from the environment interaction; and (2) The negligence of the effect of user intention disambiguation in subsequent planning" / 「(1) 澄清仅依赖查询理解、不考虑环境观测；(2) 忽视意图消歧对后续规划的影响」。③ 于是 > "we formulate a novel task named Proactive Agent Planning" / 「形式化新任务 Proactive Agent Planning」，要求依环境观测预测澄清需求、调工具收集信息、综合两类历史定决策。④ 以 Ask-before-Plan 数据集＋ CEP 三智能体＋ trajectory tuning 作答；数据缺口证据是现有基准"要么只测提问、要么假设指令清晰"。⑤ **创新落在"定义新任务＋新基准＋新机制"**；**关键限定**：含糊性由 > "by discarding corresponding information from the original complete instruction" / 「从原始完整指令中丢弃信息」人工构造、每条 0–3 个细节（"the size of indefinite details from 0 to 3"），即单一初始查询的槽位删除。

### 1.6 InfoGather（Findings EMNLP 2025，主动获取隐含信息）
① 以**数据统计**开篇：> "Collaborative exchanges account for over half of the interactions in all three fields" / 「三领域协作式交互均过半」。② 缺口是信息不对称，并指出**现有澄清为何无用**：> "Because these questions are effectively a function of the current input and dialogue prefix alone, they resolve surface uncertainties but rarely change the trajectory toward a substantially better solution" / 「这些问题只是当前输入与前缀的函数，只解表层不确定性，很少把轨迹转向更好的解答」（例：问引用格式无助于决定简报内容）。③ 研究问题直写为"模型能否主动提出新想法 / 追问"。④ 障碍是"好问题"主观、难用标准奖励捕捉。⑤ 作答：新任务 proactive information gathering、> "rewards questions that elicit genuinely new, implicit user information ... that would otherwise remain unspoken" / 「奖励引出真正新颖、否则不会被说出的隐含用户信息的问题」、masking 造数据；Figure 2 把价值定义为引出"重塑解答的约束"（"eliciting constraints that reshape the target solution"）。**创新落在"新任务＋信息价值操作化奖励＋数据合成"**；形式化为 y\* = fθ(E, I) 而 ŷ = fθ(E)。

### 1.7 ATRBench（EMNLP 2026，ask-now-use-later）
① 现象：长寿命智能体价值在跨会话累积，失败被重新定性为 > "This is not a failure of task execution but of acquisition" / 「这不是执行失败而是获取失败」。② 缺口用**评测范式二分排除**：> "neither setting exposes acquisition for later use" / 「两种设定都未暴露'为日后使用而获取'」（既有评测或假设信息已可得，或只研究服务当前任务的提问）。③ 故选 > "explicit asking, a channel the agent directly controls that carries a real interaction cost and leaves a traceable answer" / 「显式提问：可控、有真实交互成本、留可追溯答案」。④ 定义 > "the agent decides whether to ask a question whose answer is not needed for the current task but can be reused in a later session with the same user" / 「智能体决定是否问一个当前不需要、可在后续会话复用的问题」，并指出 target 欠定与收益延迟**同时令直接评测不可能**。⑤ 把难点转成可测物：隐藏偏好作 ground truth、绑定未来任务，从而 > "Evaluation can then separate acquisition through earlier asking from correct application of the acquired information" / 「评测可把早期提问的获取与对信息的应用分离」；oracle 差距 62.1–76.6 点、prompting 仅补回 15.5%。**创新落在"定义新缺口 / 新任务＋获取-应用分离的评测设计"**，且 > "holds the substrate T fixed across agents" / 「跨智能体固定基底 T」。

## 2. 共有范式与"研究缺口"论证手法

**骨架（7 篇同构）**：`范式级现象 → 一个具体失败模式收窄痛点 → 指出现有形式化 / 评测"测不了、比不了、标不了" → 把痛点改写成可形式化 / 可标注 / 可评测对象 → 贡献列表（基准＋框架＋实验）`。**7 篇中 6 篇第一落点是"定义 / 形式化 / 评测"而非新机制**（各自命名新任务 / 指标 / 基准，详见 §1）；ProActor 以"点标签→时间窗"的可标注化开局。

**缺口证据类型**：ProActor／ProactiveEval／FAMER 靠引用先行失败模式与场景不匹配（"treat proactive timing as a single-answer problem"、标准不一、简化域缺具身性）；SAGE 靠 Figure 1 反例＋ Table 1 对照表；AskBeforePlan／ATRBench 靠编号清单与范式二分排除；InfoGather 靠统计图＋ policy brief 反例；ATRBench 另有 oracle 量化差距。

**最该借用的一点**：7 篇不靠"我们更好"开缺口，靠"**现有设定里这东西无法被测量**"（SAGE "lack principled criteria for determining which questions to ask and when to stop"、ATRBench "ATR is hard even to evaluate"、ProactiveEval "The lack of standardized formalizations and general benchmarks"）。转折点是"难评"→"已把它变成可评"。

## 3. 定位分析

### 3.1 逐篇重叠与差异

| 论文 | 重叠 | 决定性差异 |
|---|---|---|
| **AskBeforePlan** | 结构即 CEP 环：规划→检索前澄清→答复后重规划；都"行动前预测澄清需求、以两类历史定决策" | 对象是单一初始查询被删的槽位，答案恒为用户；工具 > "gathering necessary information for the Clarification agent" / 「为澄清智能体收集信息」，用户仍是唯一答案目标。IdeaAgent 对象是会末未决前提 |
| **InfoGather** | "决策相关澄清"≈其 "high-leverage / context-complementary questions"，价值都在重塑解答 | 其 I 恒为用户知识，靠 masking 制造、novelty 奖励引出；无分流 / 等待 / 重规划；单用户写作而非多方会议 |
| **SAGE** | 都要"少量、高价值、有停止判据"；"too many questions frustrate users, while too few lead to incorrect executions" ↔ ≤5 与等待上限 | 其两类不确定性**都靠问用户解决**，空间是工具参数；IdeaAgent 二分的是**答案持有者 / 获取通道**。SAGE 把 "Assumes default phone number" 列为失败，IdeaAgent 的默认值是带上限、显式声明、进追溯链的兜底 |
| **ATRBench** | 都视提问为有成本干预、都关心答复后续效应 | ATR 跨会话 use-later，答案当前不需要、收益延迟；IdeaAgent 单场内 use-now，答复立即进重规划。ATRBench 为隔离获取而 "holds the substrate T fixed"，**主动抽掉的正是 IdeaAgent 要评的应用 / 因果链一侧** |
| **FAMER** | 都显式建模沟通预算 | FAMER 靠记忆与心智推理**推断偏好从而少问**；IdeaAgent 把预算**刻意花在只有研究者能答的缺口**。其偏好是稳定特质，IdeaAgent 是被质疑过的实验决策前提 |
| **ProActor** | 都关心"何时介入"（readiness / termination）与整场视角 | 其时机**学出来**（GRPO、时间窗）、干预是"采取动作"；IdeaAgent 是规则门控，干预恰是"不动作地等待"，由缺口二分驱动；hindsight 用于离线标注 |
| **ProactiveEval** | 都需显式维度与受控环境 | 它评模型级跨领域能力（合成环境、模拟用户、judge 打分）；IdeaAgent 评轨迹级因果链（真实录音、逐项锚定触发发言、答复后约束 / 建议变化） |

### 3.2 已被占用、不可作主创新声明的点

1. **"规划 / 执行前主动澄清"作为新任务**：AskBeforePlan（2024）已命名；ProactiveEval 的 Ambiguous Instruction、SAGE / ClarifyBench、InfoGather 亦覆盖。
2. **"预测澄清需求／问什么／何时停"与"少量高价值问题"**：AskBeforePlan、SAGE＋EVPI、ATRBench、InfoGather 的 novelty / context-complementarity；≤5 个问题本身不新。
3. **"交互成本／沟通预算"**：FAMER、ATRBench 的 C(π)、SAGE 的 over-clarification。
4. **"主动时机"与"统一评测框架／benchmark"**：ProActor 占前者；ProactiveEval、ClarifyBench、Ask-before-Plan、ATRBench、HA-Desire 已各建后者。
5. **"ask-now / use-later 及获取-应用分离"、"结构化不确定性／spec vs model 分离"**：分别被 ATRBench、SAGE 占用，IdeaAgent **绝不可**用前者措辞，后者须换名切割。
6. **"从对话恢复隐含信息"**广义已覆盖（InfoGather、ATRBench）；多方会议是设定差异，非研究主张。

### 3.3 仍是空白、可作主创新落点的三点（严格论证）

**A. 会末未决前提的恢复与问题化。** 逐篇反证：AskBeforePlan 的含糊性由 "by discarding corresponding information from the original complete instruction" 构造、"0 to 3" 个细节、单一初始查询；InfoGather 是 "systematically masking critical information" 的单提示；SAGE 面向单条工具请求；FAMER 是跨会话显露的稳定价值；ProactiveEval 环境由 "hierarchical environment topic tree" 合成、输入为 U 与 F；ProActor 是 "identify proactive opportunities at each dialogue turn"；ATRBench 最说明问题——其隐藏规则是 > "a stable preference or constraint that the user does not volunteer" / 「用户不会主动说出的稳定偏好或约束」，且 > "Hidden rules are not in its prompt and are not volunteered by default" / 「隐藏规则不在提示中、默认不会被说出」，即**信息从未进入话语**。7 篇无一处理"已在话语中提出、被质疑、条件收敛、会末保留 / 待确认"的对象，也无一以多参与方说话人分离逐字稿为输入。**空白成立**。自律：QMSum P@5 只支撑"定位发言"这一上游能力，创新须落在"把未决前提改写为决策相关问题"。

**B. 按答案持有者分流（公开事实→检索；研究者意图→提问）。** 最近似先前工作：AskBeforePlan / CEP 已有工具 / 用户**角色分离**，SAGE 已有 "specification uncertainty / model uncertainty" **命名分离**。但均不等同：① SAGE 两类不确定性都靠问用户解决，替代项是 Figure 1 的 "inappropriate defaults" 而非检索，分离的是**不确定性来源**而非**答案持有者**。② AskBeforePlan 的工具在封闭 sandbox 收集环境观测、且 "gathering necessary information for the Clarification agent"，用户仍是唯一答案目标；其贡献是 CEP 与 trajectory tuning，**未把"该问还是该查"作为被评测的决策**。③ InfoGather 的 I 恒为用户知识；ATRBench 明言 "we focus on explicit asking"／「聚焦显式提问」，主动排除其他通道；FAMER 靠推断与记忆；ProactiveEval / ProActor 无澄清问题。**逐篇核对后，7 篇均无"依答案持有者分流、并据此不把可检索事实浪费在用户提问上"的规范决策**。**空白成立**，但 Introduction **必须**主动引二者并作上述切割，否则必被判重复。语义基础："逐帧标注是否为实验必要条件"是规范性前提，既非槽位、也非数据库可核查事实。

**C. 答复→重规划→约束 / 建议变化的逐项可追溯因果链评价。** 反证：ATRBench 固定基底（"holds the substrate T fixed"）、并 "Decomposing performance into asking, acquisition, and application"，其"应用"被绑定成 > "a directly checkable later outcome" / 「一个可直接核查的后续结果」，即单一二元判定而非链条；AskBeforePlan 虽 "conditioned on both user-agent conversation and agent-environment interaction history"，评测却是 TravelPlanner 计划成功率；ProactiveEval 是 1–10 holistic 打分；ProActor 的 alignment 对齐到动作观测而非触发发言；SAGE 比对最终工具调用；InfoGather 是人工偏好（42% / 28%）；FAMER 是任务成功率＋交互效率。**7 篇无一以"约束变化""建议变化"为被评测对象，无一要求逐项带引用锚定触发发言**。**空白成立**。自律：溯源本身不新，新意须表述为"**跨重规划、以触发发言为锚的因果链完整度**"这一可测变量。

**须降级**：暂停检索＋等待上限＋默认假设不宜作主创新（ProActor 占时机、ATRBench 占成本、SAGE 已视默认假设为失败）。

## 4. 建议：Introduction 推导链与 Research Questions

### 4.1 推导链（每步论据）

- **Step 0 现象**（用具体反例）：给会议节选——第 k 轮提出"要不要逐帧标注"，被质疑成本、条件收敛为"若时间允许则做"、会末记为"待确认"。论据：真实录音＋说话人分离、AMI 重放；对照 ATRBench "not volunteered by default" 划清"说出过但未决"。
- **Step 1 双失败模式**：现有 Agent 把信息不足当**单一来源**——全查或全问。错误一：向研究者问本可检索的公开事实，浪费预算（引 FAMER "increase user burden"、SAGE "over-clarification of low-impact details"）。错误二：把只有研究者能答的意图前提当可检索事实或静默假设，致方向错误（引 SAGE "inappropriate defaults"、ATRBench > "may carry out a request to the letter and still act in a way the user would not accept" / 「可能逐字完成请求却仍以用户不接受的方式行动」）。
- **Step 2 形式化（主创新）**：定义**会末未决前提**（有提出 / 质疑 / 条件收敛 / 会末状态的生命周期、多参与方、锚定触发发言）与**答案持有者分流**。此处**必须**引并切割 AskBeforePlan 的角色分离与 SAGE 的 spec / model 分离。
- **Step 3 可评测化（第二主创新）**：把"收益是否值得成本"改写为受控对象：固定模型 / 工具 / 上下文 / 预算，输出 `触发发言→缺口→问题→答复→查询→约束变化→建议变化` 带引用链；对照 ATRBench 固定 T、ProactiveEval holistic 打分，说明"领域评测恰抽掉了重规划这一侧"。
- **Step 4 贡献（3 条）**：① 新对象与新形式化（含标注规范、问题集）；② 新机制（整场规划→分流→ ≤5 澄清→等待上限 / 默认假设→重规划→带引用简报）；③ 新评测维度（方向错误率、建议可用性、链完整度、净收益）。QMSum P@5、AMI 重放、26 项检查仅作**支撑**。
- **禁令**：不以 "proactive agents are emerging" 开篇、不宣称 "first benchmark"／ask-now-use-later 措辞；必引必分：AskBeforePlan、SAGE、ATRBench、FAMER。

### 4.2 Research Questions（3 条，可检验、变量明确）

| RQ | 自变量 | 因变量 | 控制 |
|---|---|---|---|
| **RQ1 分流有效性**：分流是否减少"把可检索事实拿去问研究者"的错配、又不漏意图缺口？ | 缺口处理：无分流（全问）／全检索／来源分流 | misrouted-question rate、intent-gap recall、问题数（≤5） | 同模型 / 工具 / 上下文 / 预算；同一批标注的会末未决前提 |
| **RQ2 因果收益**：少量澄清＋等待＋重规划是否降低方向错误、提高建议可用性、净收益为正？ | 条件：无澄清／通用 Agent 自行提问／IdeaAgent；**消融**：仅分流、仅等待、仅重规划 | 方向错误率、建议可用性、净收益 = Δ可用性 − λ·成本（借鉴 ATRBench E[U] − C(π)，但 U 定义在**单场会议内**） | 同上；λ 与等待上限作敏感性分析 |
| **RQ3 链条可追溯性**：链是否成立、链完整度是否中介 RQ2 收益？ | 是否强制 provenance／链完整度分档 | item-level attribution accuracy、约束 / 建议变化与答复一致性、核验耗时、中介效应量 | 同 RQ2；固定答复与检索结果，避免重复计入 |

**方法学提醒**：初稿三条件把**分流、等待、重规划**捆在一个水平里，无法归因；须由 RQ1 抽分流、RQ2 补消融、RQ3 抽追溯，把主张落到 §3.3 空白点而非 §3.2 已占用点。**证据接口**：QMSum P@5（67.3% vs BM25 24.7%）作 RQ3 归因准确率的上游前提，AMI 作可运行性，26 项检查作可复现性。

## 5. 三条最重要结论

1. **范式**：7 篇中 6 篇创新落在"把模糊能力形式化为受控可测对象"，缺口句式是"这东西没法测"；IdeaAgent 转折点应放在形式化与可评测化，而非"效果更好"或"建基准"。
2. **定位**：规划前澄清、问什么 / 何时停、问题价值、交互成本、主动时机、ask-now-use-later、spec / model 分离**已全部被占用**；未被占用且可严格论证的只有**会末未决前提的恢复与问题化**、**按答案持有者的检索 / 提问分流**、**答复→重规划→约束与建议变化的逐项可追溯因果链评价**；最近似先前工作（AskBeforePlan 的工具 / 用户分离、SAGE 的 spec / model 分离）必须主动引用切割。
3. **写法**：定位为"单场会议内、use-now、以答案持有者为规范依据的选择性提问"，与 ATRBench"跨会话、收益延迟"正面区分；RQ 须拆开三因子做消融，否则无法把收益归因到任一空白创新点。
