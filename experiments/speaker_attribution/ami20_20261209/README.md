# AMI 20 场说话人评估

## 汇总统计柱状图

`meeting-figures/person_detection_stats.png/.svg/.pdf` 在一张图展示人物区分覆盖率 79/80 = 98.75%（理想 baseline 100%）及额外说话人簇占输出比例 3/82 = 3.66%（理想 baseline 0%）。两项分母在横轴各自列明；baseline 为理想目标，不是另一个实测模型。

复现绘图：`.\.venv\Scripts\python.exe -X utf8 experiments\speaker-evaluation-ami20-20261209\plot_person_stats.py`。只读取现有统计 JSON，无模型推理。

## 当前逐人配对图

最新图为 `meeting-figures/person_pairs.png/.svg/.pdf`，`overview.png` 同步展示此图。每个绿点是一位官方人物，每个蓝点是系统分出的一个说话人簇。每场独立排布，纵向位置仅区分人物，没有数值、百分比或距离含义。灰线来自已有词时间与官方标注的主导人物对应关系；一个绿点连两个蓝点表示系统拆分，无蓝点连接的绿点表示该真人没有对应主导簇。

图保留全部 20 场：80 个官方人物点、82 个系统说话人点。ES2004a 虽缺声纹，仍能依靠已有词级标签和官方时间标注建立连线。此图不使用声纹相似度决定对应，也不表达发言纯度。此前每场两个统计值的点图不作为当前配对图。

## 当前轻量方案与结果

已完成 [PLAN.md](PLAN.md) 的会后人物对应核对。仅读取原有 20 份整场 JSON、现有带身份声纹及官方标注，未运行模型推理。核心汇总约 0.54 秒。

| 统计口径 | 结果 |
|---|---:|
| 有完整声纹的会议 | 19 / 20 |
| 可评分簇的声纹身份选对 | 77 / 77 = 100% |
| 上述簇按真实人物去重 | 75 / 76 = 98.68% |
| 加上预定 80% 主导占比条件的明确对回 | 53 / 76 = 69.74% |
| 全 80 人分母：身份对应 / 明确对回 | 75 / 80 = 93.75% / 53 / 80 = 66.25% |

ES2004a 缺整场声纹，4 人保留在总分母并标记缺失。ES2011a 分出 3 个簇，未覆盖真实人物 FEE042。已对回身份的 75 人中，有 22 人仅由混人簇覆盖，未达到明确对回门槛；不将其说成声纹选错人。两个被拆分的人物各有两个匹配正确簇，人物统计均只计一次。原词级输出有 63 个正时长词缺说话人标签，保留未分配状态，没有用句子标签补齐。

参考声纹与整场查询来自同批录音，存在音频重叠，结果为样本内功能核对；不作为独立录音或跨会议识别的泛化成绩。

## 当前本机命令

PowerShell 工作目录为 `D:\projects\IdeaAgent`，使用现有 `.venv`，无需安装依赖：

```powershell
.\.venv\Scripts\python.exe -X utf8 experiments\speaker-evaluation-ami20-20261209\score_meeting.py
.\.venv\Scripts\python.exe -X utf8 experiments\speaker-evaluation-ami20-20261209\plot_person_pairs.py
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s experiments\speaker-evaluation-ami20-20261209 -p test_score_meeting.py
```

结果在 `meeting-results/`，当前逐人配对图在 `meeting-figures/person_pairs.*`。图提供 PNG、可编辑文本的 SVG、PDF；图内无标题或解释段落，纵轴无数值刻度。原统计表仍保留声纹身份对回与主导占比门槛的不同口径。

逐簇明细见 `meeting_mapping.csv`，逐真人去重见 `people.csv`，逐场汇总见 `meetings.csv`，原始余弦分数和人物交叠矩阵分别单独保存。输入哈希和评分方法在 `manifest.json`、`summary.json` 中。6 项针对性测试验证参考聚合、真值与匹配独立、混人处理、人物去重、缺失声纹和未分配词。

## 已停止方案的历史记录

> 下述逐时段 DER / 独立前后半场方案已按用户要求停止，额外提取与自动评分进程均已退出。不要运行下文的旧提取或续跑命令。已完成的旧实验文件保留作记录。

本实验生成四张图：逐场 DER 分解、真实与预测时间轴、同人/异人声纹分布、FAR–同人召回率曲线。图中不放标题或解释段落，仅保留坐标轴、刻度和必要图例。四图使用一致的蓝、绿、黄褐和灰色系。

## 数据与运行环境

- 工作目录：`D:\projects\IdeaAgent`。
- 使用现有 `.venv\Scripts\python.exe`，Windows、Python 3.11、torch 2.8.0 CPU、WhisperX 3.8.6、pyannote.audio 4.0.0、pyannote.metrics 4.2.0、matplotlib 3.11.2。
- 录音：`artifacts/transcripts/local/ami20-local-20261208-152422/manifest.json` 中的 20 场原始 m4a；提取前逐个校验 SHA256。
- 模型：本地已缓存的 `pyannote/speaker-diarization-community-1`，实际快照和版本写入 `artifacts/progress.json` 与每份提取文件。
- 原批次没有保存原始 diarization 时间轴。本实验使用同一安装版模型补跑自动分离；结果不能冒充 12 月 8 日原推理保存的时间轴。原转写文件保持原样，另输出与原词级标签的一致性诊断。
- 现有 20 场包含 80 个不同人物，没有跨场重复人物。本实验的声纹验证为同场独立前后半段验证，不能据此声称跨会议同人识别性能。

## 固定评估规则

### A：自动说话人分离

整场自动推理，不提供真实说话人数、语音边界或人物身份。使用 AMI `annotations.zip` 的 `words/<meeting>.<agent>.words.xml`，仅将正时长 `w` 元素计为真实语音，合并同人相邻/重叠区间，不跨静音合并，排除非词语声事件，并裁剪到实际音频时长。

此规则依据 [AMI diarization setup](https://github.com/pyannote/AMI-diarization-setup) 的 only_words 口径；DER 由本机已安装的 pyannote.metrics 计算，一对一最优标签匹配、`collar=0`、计入重叠发言，评分范围为音频全长。两人同时说 1 秒，参考说话人时长计 2 秒。

`DER = (漏检时长 + 误检时长 + 混淆时长) / 真实说话人发言总时长`。

图 A 每场一柱，纵轴各分项均除以该场真实发言总时长。总体 DER 使用全部会议的时长求和后相除，不将逐场百分比直接作为总体值。当前 20 个录音片段不等同于 AMI 官方完整测试集，且模型可能训练于 AMI，结果仅描述本批输入。

### B：时间轴

根据整场 DER 确定一场中位数附近会议和一场最高 DER 会议，选择规则与 120 秒窗口写入 `results/timeline.json`。预测标签沿用整场最优映射，同人同色，未匹配预测簇保留。图 B 展示真实与预测的发言区间，不新增准确率指标。

### C / D：独立前后半段声纹

音频中点前后各舍弃 5 秒。前半段登记、后半段测试，分别独立运行完整自动分离和声纹提取；整场提取结果不充当声纹参考。提取过程不读取人工语音边界来切音频。

仅在评分时，按与官方词级语音的重叠时长为自动簇标记主导真实人物；该主导人物的参考词语音重叠至少需 2 秒。主导纯度低于 0.8 的 mixed 簇保留在配对评分中，并单独计数。纯度的分母为所有真实人物的参考词语音重叠总量，不代表整个预测簇的干净程度。无效声纹、无法对应真值的簇和未覆盖人物单独报告。

同一会议内，所有可评分前半场簇与所有可评分后半场簇配对，计算余弦相似度；全局人物 ID 相同即为同人配对。不得使用任意 `SPEAKER_00` 编号判断跨片段身份。

复用已冻结的 10 场开发集 / 10 场测试集划分（`speaker-threshold-pilot/artifacts/all-current-20261127/evaluation_manifest.json`），两个分区人物不重合。阈值只在开发集选择：FAR 不超过 1% 时最大化同人召回率，并列时取较高阈值；在测试集固定使用。

- 同人召回率 = 被判为同人的真实同人配对数 / 真实同人配对总数。
- FAR = 被判为同人的真实异人配对数 / 真实异人配对总数。
- Top-1 = 声纹最高相似度匹配身份正确的测试簇数 / 可评分测试簇数；缺失及覆盖率另列。同一人物拆成多个预测簇时会贡献多次判断，不能将此指标称为人物准确率。
- 图 C 只画测试集。使用相同分箱，每类单独归一化，全部柱子的比例分别合计 100%；纵轴为每类配对百分比，不是概率密度。
- 图 D 扫描测试配对的阈值绘制 ROC，横轴 FAR、纵轴同人召回率；标记开发集确定的固定阈值工作点。曲线上其他阈值只用于描述，不用于回调实际阈值。
- 置信区间按会议整体 bootstrap，固定阈值，2,000 次；配对共享人物，不能将其当作同样数量的独立受试者。有限样本下的零错误或退化 bootstrap 区间不能证明零风险。

原有 `speaker-attribution-step1` 的人工标注辅助结果单独保留，不混入本次自动流程评分。

## 本机运行命令

在 PowerShell 中进入 `D:\projects\IdeaAgent`。首次提取：

```powershell
.\.venv\Scripts\python.exe -u -X utf8 experiments\speaker-evaluation-ami20-20261209\extract.py
```

若已启动，不要重复运行。进程停止后可先检查 `artifacts/progress.json`、已保存文件和实际进程，再复用来源匹配的完成项继续：

```powershell
.\.venv\Scripts\python.exe -u -X utf8 experiments\speaker-evaluation-ami20-20261209\extract.py --resume
```

全部提取完成后评分、绘图和运行针对性检查：

```powershell
.\.venv\Scripts\python.exe -X utf8 experiments\speaker-evaluation-ami20-20261209\score.py
.\.venv\Scripts\python.exe -X utf8 experiments\speaker-evaluation-ami20-20261209\plot.py
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s experiments\speaker-evaluation-ami20-20261209 -p test_score.py
```

## 输出分离

- `artifacts/protocol.json`：提取前冻结的规则及输入来源哈希。
- `artifacts/extractions/<meeting>/{full,enroll,probe}.json`：模型时间轴与声纹。
- `results/`：参考派生时间轴、逐场分项、配对、阈值、ROC 和汇总统计。
- `figures/`：四张图的 PNG、SVG、PDF，另附实际渲染验收记录。
- 官方原标注与原转写只读；任何后续人工反馈应另存 `human-review/`，不得覆盖模型输出或充当原始真值。
