<!-- ppt-master-schema: design-spec/v1 -->
# IdeaAgent Academic Report - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | ideaagent_academic_20261130 |
| Canvas Format | PPT 16:9 1280×720 |
| Page Count | 20 |
| Primary Language | zh-CN |
| Target Audience | 导师与科研同伴 |
| Communication Intent | 说明科研问题与创新边界 解释工程演进 展示可复核证据 |
| Desired Audience Outcome | 理解当前原型 能力证据边界与下一轮实验 |
| Core Message / Ask / Action | 决策相关澄清能否改善会后调研仍需同资源实验 |
| Delivery Context | 现场专业学术汇报 |
| Artifact Afterlife | 本地可编辑 PowerPoint 以及可复核数据与程序 |
| Reading Mode | balanced |
| Content Strategy | 保留已确认二十页顺序 补文献与实际程序结果 不填造人类研究结果 |
| Design Style | custom |
| AI Image Acquisition Path | not applicable |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — workflow default |
| Custom Animations | disabled — professional academic static delivery |
| Narration Audio | disabled — workflow default |
| Created Date | 2026-11-30 |

User delegation: 用户要求做成专业学术 PPT 并给予所有权限。设计与制作决策自行执行，预览与实际 PowerPoint 校验保留，不另造用户确认回执。沿用已确认二十页大纲。校徽素材未提供，此研究汇报不附机构身份标识，不仿制校徽。

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | PPT 16:9 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | 48 px |
| Content Area | x48–1232 y126–626 |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode Behavior**: 问题与机制先行 阶段演进以证据回答问题 结尾保留待验证命题
- **Visual style**: custom
- **Theme**: 专业学术汇报 白底蓝金 证据与边界清晰
- **Visual Style Behavior**: 克制白底学术图表 章节标题蓝底白字 主标题蓝色 金色仅强调研究机会与关键数字 字体和对齐一致

| Role | HEX | Semantic use |
| --- | --- | --- |
| Background | #FFFFFF | 画布 |
| Secondary background | #F1F4F8 | 语义分区 |
| Primary | #042F68 | 标题与已实现机制 |
| Accent | #987B3C | 研究重点与未来机制 |
| Body text | #263747 | 正文 |
| Secondary text | #5F6F7E | 方法与来源 |
| Divider | #D7DEE6 | 分隔与连接 |

### Chart Color System

所有程序图采用浅色低饱和「雾蓝鼠尾草」语义映射，坐标和数据标签固定深灰蓝，避免不同图表按绘图库默认颜色漂移。

| Chart role | HEX | Semantic use |
| --- | --- | --- |
| IdeaAgent / primary series | #7895B2 | 当前系统与主要结果 |
| Baseline / reference | #C8D0D8 | 基线、历史上限与报告层 |
| Auxiliary series | #8FAEAA | 检索、同人或第二辅助过程 |
| Pending / synthesis | #CDB98F | 综合阶段与待验证信息 |
| Risk / failure | #C89A92 | 错误、404 与异人 |
| Grid / light field | #E8EDF1 | 热力图低值、网格与浅背景 |
| Chart text | #314250 | 坐标、标签和数值 |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | academic sans | Microsoft YaHei | Arial | sans-serif |
| Body | readable sans | Microsoft YaHei | Arial | sans-serif |
| Data | tabular display numerals | Arial | Arial | sans-serif |

- **Title stack**: Microsoft YaHei, Arial
- **Body stack**: Microsoft YaHei, Arial
- **Data stack**: Arial

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 24 |
| Title | 32 |
| Subtitle | 24 |
| Annotation | 16 |
| Data | 64 |
| Section | 26 |
| Source | 13 |
| Caption | 18 |

## V. Layout Principles

- **Hierarchy direction**: 主标题 结论 主视觉 方法边界 来源
- **Composition tendency**: 流程与分流图使用几何关系 数据页优先宽图和少量关键数
- **Cross-page continuity**: 统一章节题头 原话到计划到建议的机制在相关页保持语义颜色
- **Spacing posture**: 数据页紧凑 概念页留白
- **Spacing anchors**: 48, 24, 36, 0, 34

## VI. Icon Usage Specification

- **Primary bundled library**: none

| Icon Path | Suitable Scenarios |
| --- | --- |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fixed_query_counts.png | 2738x758 | 3.61 | 来源数量配对计数 | Evidence figure | 通栏保留三组独立单位 | no-crop | user | Existing | 程序重绘历史保存计数 不是质量评分 | native | local |
| current_stage_time.png | 2450x630 | 3.89 | 当前公开逐字稿重放计时 | Evidence figure | 通栏堆叠时间条 | no-crop | user | Existing | 项目 .venv 实测 不含 ASR 与用户等待 | native | local |
| qmsum_meeting_p5.png | 2270x830 | 2.73 | 当前自动定位评价 | Evidence figure | 独立图文区显示逐会议对照 | no-crop | user | Existing | 30次真实API与BM25 官方区间自动评分 | native | local |
| url_scope_health.png | 2414x828 | 2.92 | URL 访问与统计范围 | Evidence figure | 通栏图 下方方法 | no-crop | user | Existing | 历史HTTP结果与全局URL计数 | native | local |
| speaker_audit.png | 2486x830 | 3.00 | 极小声纹样本审计 | Evidence figure | 通栏两面板 | no-crop | user | Existing | 保存CSV分数重绘 不重启暂停实验 | native | local |
| har_confusion.png | 1451x1172 | 1.24 | 当前HAR混淆矩阵 | Evidence figure | 左侧大图 右侧指标和边界 | no-crop | user | Existing | 2947窗真实推理 | native | local |

## IX. Content Outline

### Part 1: 研究背景与创新

#### Slide 01 - IdeaAgent 项目研究与工程进展
- **Audience move**: 从项目名称到科研问题与原型范围
- **Relationships**: order 讨论 规划 澄清 检索 简报
- **Title**: IdeaAgent 项目研究与工程进展
- **Core message**: 从科研讨论发现关键前提并形成可追溯会后调研
- **Content**: 研究主问题 原型范围 三个证据入口 真实收益待验证

#### Slide 02 - 科研讨论后仍需重建研究问题
- **Audience move**: 从录音可用到理解会末状态的工作
- **Relationships**: order 提出 质疑 条件收敛 待确认 link 前提与调研方向
- **Title**: 科研讨论后仍需重建研究问题
- **Core message**: 想法状态与关键前提决定会后问题范围
- **Content**: 四类状态 逐帧标签贯穿示例 跨会议回顾与前瞻
- **Fact IDs**: F009
- **Hyperlinks**: Vanukuru et al., 2025 https://www.microsoft.com/en-us/research/publication/designing-interfaces-that-support-temporal-work-across-meetings-with-generative-ai/

#### Slide 03 - 已有研究覆盖主动检索与科研建议
- **Audience move**: 从单个竞品到三个相关研究脉络
- **Relationships**: membership 会议信息 科研构思 人机控制
- **Title**: 已有研究覆盖主动检索与科研建议
- **Core message**: 九篇代表文献分属三个已有能力脉络
- **Content**: InsightToast CoLabScience Are We On Track Omakase Scideator Temporal Work CLAM Active Task Disambiguation Mixed Initiative
- **Fact IDs**: F001,F002,F003,F004,F009,F010,F011,F012,F013

#### Slide 04 - 让关键前提进入调研计划
- **Audience move**: 从已有能力到具体研究增量
- **Relationships**: contrast 公开事实与研究者意图 link 答复到计划 order 当前到拟扩展
- **Title**: 让关键前提进入调研计划
- **Core message**: 关注少量询问对后续研究动作的作用
- **Content**: 两类缺口 三种来源标签 已有检索前澄清 未来证据触发追问
- **Fact IDs**: F001,F002,F003
- **Hyperlinks**: Kuhn et al., 2023 https://arxiv.org/html/2212.07769v2 ; Kobalczyk et al., 2025 https://arxiv.org/html/2502.04485

#### Slide 05 - 问得必要 答复用对 时机合适
- **Audience move**: 从机会到可评价研究挑战
- **Relationships**: membership 状态 问题价值 交互成本 追溯
- **Title**: 问得必要 答复用对 时机合适
- **Core message**: 活动识别和记忆先例无法直接替代科研澄清收益
- **Content**: 会末状态 可检索事实和私有前提 答复约束传播 何时问 三条边界
- **Fact IDs**: F005,F006,F007,F008
- **Hyperlinks**: Iqbal and Bailey, 2008 https://interruptions.net/literature/Iqbal-CHI08.pdf ; Obuchi et al., 2016 https://keio.elsevierpure.com/en/publications/investigating-interruptibility-at-activity-breakpoints-using-smar/ ; Zulfikar et al., 2024 https://www.samanthachan.net/publication/zulfikar-memoro-2024.pdf ; Park et al., 2023 https://arxiv.org/html/2304.03442v2

#### Slide 06 - 核心机制是决策相关澄清
- **Audience move**: 从泛化提问到答复驱动计划变化
- **Relationships**: order 讨论 缺口 来源选择 答复 重规划 link 问题与研究决定
- **Title**: 核心机制是决策相关澄清
- **Core message**: 同资源下检验少量关键澄清能否减少方向错误
- **Content**: 发现未显式提问的前提 按答案掌握者分流 全局等待 原始答复 重规划

#### Slide 07 - 贡献边界与复用关系
- **Audience move**: 从功能清单到研究贡献候选
- **Relationships**: contrast 已实现 待验证 拟扩展 membership 支撑模块
- **Title**: 贡献边界与复用关系
- **Core message**: 工作流已可检查 研究收益仍待同资源实验
- **Content**: 自写编排与状态控制 复用WhisperX模型和HAR 参考Omakase与InsightToast 未来草稿修订与腕上入口

### Part 2: 工程问题与阶段演进

#### Slide 08 - 学习与兼容成本 常规缺陷
- **Audience move**: 从排障清单到问题性质
- **Relationships**: contrast 学习适配与实现缺陷
- **Title**: 学习与兼容成本 常规缺陷
- **Core message**: 返回更多链接没有证明更高内容质量
- **Content**: Windows依赖 SDK版本 参数和轮询 固定三条修复 五个固定查询15到50
- **Images**: fixed_query_counts.png

#### Slide 09 - 持续工作流的一致性与恢复
- **Audience move**: 从常规缺陷到跨阶段约束
- **Relationships**: link 会议到批次到答复到计划 order 等待 恢复 过期
- **Title**: 持续工作流的一致性与恢复
- **Core message**: 当前26项限定检查通过 不评价研究语义和后台可用性
- **Content**: 会议批次处理令牌 人类等待幂等 纠正失效 一跳依赖 全局暂停取舍

#### Slide 10 - 阶段一 跑通录音到可追溯简报
- **Audience move**: 从目标到初始端到端能力
- **Relationships**: order 上传 转写 卡片 搜索 简报
- **Title**: 阶段一 跑通录音到可追溯简报
- **Core message**: 单次两分钟片段约225秒完成
- **Content**: 13转写段 2标签 4卡片 12不同来源 1.88倍录音时长 历史单样本

#### Slide 11 - 阶段二 整场规划与构思综述
- **Audience move**: 从逐卡搜索到整场规划与综合成本
- **Relationships**: order 逐卡到整场 link 完整上下文与会末路线
- **Title**: 阶段二 整场规划与构思综述
- **Core message**: 当前公开会议重放5项任务均交付 27.8秒不含ASR与等待
- **Content**: 232段已保存转写 默认假设分支 6.51秒规划 3.70秒检索 17.60秒综合
- **Images**: current_stage_time.png

#### Slide 12 - 阶段三 分开评价交付与定位
- **Audience move**: 从输出存在到指标范围
- **Relationships**: contrast 历史交付与当前定位
- **Title**: 阶段三 分开评价交付与定位
- **Core message**: 61/64交付与67.3%定位回答不同问题
- **Content**: 历史15场任务交付 当前5场30题API对BM25 27/30至少命中 一次重放无显著性推断
- **Images**: qmsum_meeting_p5.png

#### Slide 13 - 阶段四 澄清 人物与历史
- **Audience move**: 从单场输出到可保存纠正工作流
- **Relationships**: order 问题 原始答复 重规划 membership 人物 历史 过期
- **Title**: 阶段四 澄清 人物与历史
- **Core message**: 澄清调度接通 语义与记忆收益尚未建立
- **Content**: 历史3问题1答复2默认 4项调研 原始答复保留 人物纠正 历史筛选 历史发布权限后取消

#### Slide 14 - 阶段五 手机活动触发探索
- **Audience move**: 从触发逻辑到真机持续运行限制
- **Relationships**: order 手机采集 电脑推理 状态判断 通知 答复
- **Title**: 阶段五 手机活动触发探索
- **Core message**: 前台链路成立 后台稳定性尚未通过
- **Content**: Mate60 50Hz128点 3步行5静止重叠窗口 一次125秒6876样本 后续约4秒冻结

#### Slide 15 - 阶段六 统一架构与个人使用
- **Audience move**: 从分散应用到统一入口及剩余可靠性工作
- **Relationships**: membership 单服务 前端 运行存储 link 手机 外部API
- **Title**: 阶段六 统一架构与个人使用
- **Core message**: 架构和入口统一 不等于真实全链路验收
- **Content**: idea_agent:app 4344 frontend runtime 57历史路由7手机 原始录音本地逐字稿外发 无自动持久备份

### Part 3: 证据与研究计划

#### Slide 16 - 检索数量与证据支持度
- **Audience move**: 从来源数量到可访问和内容支持区别
- **Relationships**: contrast 检索 报告收录 建议引用
- **Title**: 检索数量与证据支持度
- **Core message**: 580全局URL中347返回2xx 不证明正文支持
- **Content**: 347/580 16/580 217/580 184实际引用 历史论文小测不足 全文核验待补
- **Images**: url_scope_health.png

#### Slide 17 - 声纹小样本无法选择最优阈值
- **Audience move**: 从零错误到样本不确定性
- **Relationships**: contrast 有效分数与有限留出
- **Title**: 声纹小样本无法选择最优阈值
- **Core message**: 0/3错认的独立二项单侧95%上界为63.2%
- **Content**: 留出1同人3异人 零错误区间约0.121到0.893 临时阈值0.5与分差0.1 扩样保持暂停
- **Images**: speaker_audit.png

#### Slide 18 - HAR公开测试与交互边界
- **Audience move**: 从公开分类结果到目标设备差距
- **Relationships**: contrast 窗口分类 活动事件 可打扰性
- **Title**: HAR公开测试与交互边界
- **Core message**: 当前2947窗口复跑准确率84.53%
- **Content**: 2491正确 坐姿65.38%站姿74.62%召回 复用模型 无手机携带和腕部效果
- **Images**: har_confusion.png

#### Slide 19 - 同资源实验验证澄清收益
- **Audience move**: 从原型证据到可证伪实验
- **Relationships**: contrast 无澄清 强通用Agent 专门机制
- **Title**: 同资源实验验证澄清收益
- **Core message**: 研究收益与净交互成本待真实会议研究
- **Content**: 相同模型工具预算回答渠道 会议项目级配对 约束违反有效建议与等待 人类标注与模拟输出分离 20到30场拟议pilot

#### Slide 20 - 当前结论与后续验收
- **Audience move**: 从各类证据到下一步优先级
- **Relationships**: order 稳定输入 澄清机制 正文核验 证据追问 移动入口
- **Title**: 当前结论与后续验收
- **Core message**: 已有会后调研原型 关键澄清是否改善研究仍待对照
- **Content**: 26项控制检查 30题定位 2947窗HAR 各自边界 先稳定再补研究证据

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under notes
- **Content**: 解释每页关系 数字计算 分母 历史与当前批次 实验条件 参考文献完整题名与URL 不把模型输出当人类验证
- **Total duration**: 约25分钟
- **Notes style**: formal academic
- **Presentation purpose**: 说明科研问题与创新边界 解释工程演进 展示可复核证据
