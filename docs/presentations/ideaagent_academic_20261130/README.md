# ideaagent_academic_20261130

- Canvas format: ppt169
- Created: 20261130

## Directories

- `svg_output/`: raw SVG output
- `svg_final/`: self-contained SVG visual preview; may be inserted manually as an SVG image, but PowerPoint Convert to Shape is unsupported
- `images/`: runtime image pool; converter assets keep their original short filenames when possible
- `icons/`: project icon set — selected library icons copied in (via icon_sync.py) plus any custom icons you add; embedded from here at export
- `notes/`: speaker notes
- `templates/`: project templates
- `live_preview/`: browser preview runtime files and history (lock.json, server.log, edits.jsonl, annotations.jsonl)
- `sources/`: source materials and normalized markdown
- `analysis/`: machine-extracted intermediate analysis (PPTX intake, image_analysis.csv) — the pipeline's canonical must-read source/asset facts
- `validation/`: cold workflow audit log, SVG quality reports, and PPTX postflight audit reports
- `exports/`: final native DrawingML pptx deliverables only (timestamped); `_native_charts_tables.pptx` name with `--native-charts-and-tables`, `_narrated.pptx` name when narration audio is embedded
- `backup/<timestamp>/`: svg_output/ archive (always written in default-flow mode; safe to delete old timestamps)

## 本次学术汇报的可复核产物

本项目生成 20 页 16:9 可编辑 PowerPoint。背景文献表位于 `sources/ideaagent_background_research.md`，每条补充事实的来源、版本和证据边界位于 `sources/ideaagent_background_research.facts.json`。六张结果图由 `draw_evidence.py` 读取保存结果或本次程序输出后绘制；图表没有人工补点或主观评分。

### 用户真实运行环境

- 项目 Python：`D:\projects\IdeaAgent\.venv\Scripts\python.exe`
- 操作系统：Windows
- PowerPoint 验收：Microsoft PowerPoint 16.0
- 项目入口：`idea_agent:app`，端口 4344

### 重新运行客观评测

在 `D:\projects\IdeaAgent` 下执行：

```powershell
.\.venv\Scripts\python.exe projects\ideaagent_academic_20261130\run_objective_eval.py har controls qmsum
.\.venv\Scripts\python.exe projects\ideaagent_academic_20261130\replay_public_pipeline.py
.\.venv\Scripts\python.exe projects\ideaagent_academic_20261130\draw_evidence.py
```

第一条命令完成三项相互独立的评测：运行 26 项限定工程检查；对官方 UCI HAR 测试集 body acceleration 窗口执行现有 TFLite 模型推理；对五场 QMSum 会议的 30 个官方特定问题分别运行 DeepSeek 定位与固定 BM25 基线。第二条命令用已保存的公开 AMI 转写执行一次真实规划、检索、综合和报告生成。第三条命令只读取结果文件并绘图。

运行 DeepSeek 与公开搜索需要项目原有 API 配置。脚本不在输出中写入密钥。QMSum 来源为 [Zhong et al., NAACL 2021](https://aclanthology.org/2021.naacl-main.472/)；HAR 数据来源为 [UCI Human Activity Recognition Using Smartphones](https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones)。

### 指标定义

- QMSum P@5：每题返回 5 条发言，与官方 `relevant_text_span` 的交集数除以 5，再对 30 题取宏平均。Hit@5 表示前 5 条中至少命中一条官方相关发言。Gold span 不提交给模型。
- HAR Accuracy：混淆矩阵对角线计数除以 2,947 个测试窗口。类别 Recall：对应行的对角线计数除以该行总数。
- 阶段计时：从已保存转写加载后开始，分别记录规划、检索、综合和渲染；不含 ASR、真人等待或质量评分。
- URL 健康：历史 15 场材料中的完整 URL 字符串做全局精确去重，再按保存的 HTTP 结果分为 2xx、404/410 和无法判定。它不代表正文支持度。
- 声纹上界：严格留出中 3 次异人均未误认时，零失败二项分布单侧 95% 上界为 `1 - 0.05^(1/3) = 63.16%`。

### 结果边界

历史任务交付、当前 QMSum 定位、公开 HAR 推理、URL 健康和工程检查来自不同数据批次与分析单位，不能合成一个总体准确率。QMSum 只评价给定问题定位；HAR 只评价官方窗口分类；程序/API 结果不能替代真实科研团队对建议有效性、打扰成本和决策收益的评价。第 19 页因此保留真实研究结果区域，等待按预注册口径采集。
