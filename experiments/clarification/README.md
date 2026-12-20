# 澄清评测图实施计划

## 24 题先导实验

### 提示词修订 v4

根据先导轨迹中漏问、重复确认及过细提问的现象，添加共享规则 `ideaagent/clarification.py`，供会议规划器和问答任务适配器使用。规则要求检查不同合理解释是否改变结论，询问关键的实例事实，优先处理影响后续选择的问题，合并相关缺口并优先控制在每批三个必要问题内，遵守原始输出要求，收到答复后检查剩余缺口。通用规则中不包含题目 ID、参考答案或隐藏 checklist。

修订版使用相同 24 道题、相同基础模型和官方循环。普通 LLM 的 v2 记录按字节复用，全部 IdeaAgent 重新运行。v3 有一题返回了非空 tasks 与空 stage，原配置重试一次仍未通过生产计划校验。v4 在共享提示词中增加“有任务时 stage 必须非空”的契约要求，全部 24 条 IdeaAgent 用 v4 统一重跑。v3 调试记录含失败重试，保存在独立的 pilot-20261202-v3 目录。

最终源代码和完整提示词快照位于 `artifacts/evaluation/clarification-benchmark/pilot-20261202-v4/source/` 和 manifest.json。运行与汇总脚本当前指向 v4 目录，v2 原始结果保留在原位置。本批样本已经用于指导提示词修改，修订版对比属于开发集上的探索结果，后续泛化验证应使用未参与调整的样本。

本轮使用当前 IdeaAgent 的 `deepseek-flash`，thinking disabled，max_tokens 4096。`run_pilot.py` 从当前 `src/ideaagent/app.py` 的 AST 读取模型配置与 API 地址，抽出原 `plan_research` 函数和校验逻辑执行，复用 `ResearchPlan` 模型。任务适配提示词保存在代码的 `PLAN_PROMPT` 中，并随运行写入 manifest。普通 LLM 使用基础交互提示词，IdeaAgent 通过结构化计划决定提问，信息充分或达到轮次上限后使用相同求解提示词。两组均使用 3 轮上限、temperature 0。本轮 AskBench 通过用户回复提供信息。模型、模拟用户和裁判均为同一个配置，裁判与模拟用户使用官方提示词。

官方代码固定于 `f35da92feda34504f10413313554438e7abaeb08`，保存在本目录被忽略的 `upstream/ask_eval/`。种子为 `20261202`，从合并 AskMind 数据中按四个 `source_task` 各抽 6 题，总计 24 题、48 条轨迹。两组按相同题 ID 配对。凭据从项目 `.env` 的 `DEEPSEEK_API_KEY` 读取。每题 API 调用原文及 usage、规划结果、官方裁判原文和对话轨迹保存在运行目录。

首轮的适配提示词未明确 assumptions 数组类型，部分规划未通过 schema 校验。修正为明确 JSON 结构后，全部 IdeaAgent 轨迹在 `pilot-20261202-v2` 重跑。该目录普通 LLM 的 24 条记录原样复用首轮 `pilot-20261202/llm`，普通 LLM 的提示词与配置在两版间一致。首轮目录保留用于追溯。

```powershell
.\.venv\Scripts\python.exe .\experiments\clarification\run_pilot.py
.\.venv\Scripts\python.exe .\experiments\clarification\summarize_pilot.py
```

运行器跳过已有官方轨迹文件，每个方法和题 ID 有独立目录。调用失败产生 `error.json`，应先检查错误。成功重跑前应将失败目录移至单独的诊断目录，以免累计调用日志混入成功运行的成本。汇总脚本要求两组全部 24 条轨迹存在，报告分子、分母、跳过数、每种角色的 token 量，以及按题配对的 10,000 次 bootstrap 差值区间。图中两个 DiscoBench 面板在本轮保持待测。

本轮为单次小样本先导，额外规划调用计入 IdeaAgent 的成本。相同模型担任模拟用户与裁判，其判断误差和潜在偏好需要结合轨迹抽查。

## 后续全量步骤

比较普通 LLM 与 IdeaAgent 的任务适配版。主图按 2×2 排列，展示 AskBench（AskMind）的 Accuracy、Coverage 和 DiscoBench 的 CE-A、CE-B。每个子图只有两组，纵轴统一为 0–100%。

1. **锁定比较条件。** 普通 LLM 用同一基础模型自行决定何时提问及问什么。IdeaAgent 复用结构化任务、信息来源分流和答复后重规划。匹配模型版本、可见输入、工具、模拟用户、裁判及交互与资源预算。按题配对，记录两组各自实际的提问、答复、检索、最终答案、裁判输出和调用成本。检查同一题的两组使用相同环境，隐藏答案和标签仅在模拟用户和裁判侧可见。
2. **产生 AskBench 两列。** 固定官方代码提交和 AskMind 样本版本，让官方标准多轮循环调用普通 LLM 或 IdeaAgent 适配器。适配器把公开题面及实际对话转换为规划器输入，把规划器发出的问题或求解器的最终答案原样交回评测器。将会议领域指令调整为通用任务要求，记录差异。先对照逐轮轨迹检查模型提问、模拟用户回复和最终裁决，再在预定样本集配对运行。Accuracy 使用官方裁判汇总。当前官方实现的 Coverage 使用 `cov_rate`，即提交最终答案的样本中，作答前已覆盖全部 `required_points` 的比例。记录两个指标各自的有效分母和跳过原因。参见 [AskBench 官方评测器](https://github.com/jialeuuz/askbench/blob/main/ask_eval/ask_eval/evaluators/ask.py)。
3. **产生 DiscoBench 两列。** 取得官方数据和运行器后固定其版本。两组通过同一协议执行 `Search`、`Ask`、`Answer`，保持当前 IdeaAgent 在每次规划时前置澄清的行为，记录检索后产生的缺口是否被遗漏。CE-A 的分子为正确提问的 checkpoint 数，CE-B 的分子为正确提问且成功推进的 checkpoint 数，二者分母均为发生 `Ask` 的 checkpoint 数。验收时从同一题的轨迹逐项核对这三个计数，另记录到达和漏问的 checkpoint。分母为零时报告 N/A。本次尚未核实到官方数据与可运行评测器，正式结果待资源确认。参见 [DiscoBench 附录 B](https://arxiv.org/html/2606.27669v2#A2)。
4. **汇总与出图。** 按题（DiscoBench 以整条任务为单位）做配对 bootstrap，重采样后重算各指标原定义的分子与分母，给出 95% 区间。主图画两组的点估计和区间，记录样本数、CE 分母和漏问情况。用下方命令生成 PNG 和 SVG，核对两组 × 四个指标、0–100% 标尺、数值和误差线。绘图模板和本地检查先完成，正式柱值由相应配对实验生成。

## 出图命令

从项目根目录使用项目虚拟环境运行。

```powershell
.\.venv\Scripts\python.exe .\experiments\clarification\plot.py --output-dir .\artifacts\evaluation\clarification-benchmark
```

默认生成待测版式。保存评测汇总为 JSON 后，通过 `--results` 指向该文件。顶层方法键为 `llm`、`ideaagent`，每组可含 `ask_accuracy`、`ask_coverage`、`disco_ce_a`、`disco_ce_b`。

- 已测值写为 `{"estimate": 0.0, "ci95": [0.0, 0.0]}`，字段使用 0–1 比例。此处的零只用于说明结构，实际填入汇总结果。没有区间时省略 `ci95`。
- 指标尚未获得结果时省略该键，图中显示“待测”。已运行但指标无定义时填 `null`，图中显示“N/A”。

```powershell
.\.venv\Scripts\python.exe .\experiments\clarification\plot.py --results .\artifacts\evaluation\clarification-benchmark\summary.json --output-dir .\artifacts\evaluation\clarification-benchmark
```
