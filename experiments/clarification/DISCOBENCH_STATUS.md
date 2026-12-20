# DiscoBench 资源核查

核查日期为 2026-12-02。目标为 Tao 等人的 *When Search Agents Should Ask: DiscoBench for Clarification-Aware Deep Search*（arXiv:2606.27669），比较普通 LLM 与 IdeaAgent，沿用当前项目 deepseek-flash。计划先抽取约 24 条完整任务，并保留其全部检查点，得到两组交互轨迹后再计算 CE-A、CE-B。

## 当前获取情况

- [论文 v2](https://arxiv.org/html/2606.27669v2) 的引言脚注仍写有 “Our code and data will be publicly released soon.”。
- [作者关联的 Hugging Face 论文页](https://huggingface.co/papers/2606.27669) 未提供代码或数据链接。论文 API 中 linkedDatasets、linkedModels、linkedSpaces 均为空。
- GitHub 仓库检索 `discobench` 返回的 `discotrashtrex/discobench` 创建于 2025 年，仅有名称 README。检索论文两个标题无对应仓库。作者关联用户名 zzh068 的公开仓库没有该 benchmark。
- Hugging Face 数据集检索返回的 `DISCO-Design/DISCO_benchmark_data` 是蛋白质序列与结构设计数据。检索 clarification 未找到该论文的数据集。
- OpenReview 论文入口 `teacqWRTQ7` 和 API 返回验证挑战，当前未读到附件目录。
- 已完整下载并逐项检查 arXiv 源码包（13,486,171 字节，共 26 个文件）。内容为论文 TeX、参考文献、图表、排版文件及提交元数据 00README.json。没有任务数据集、运行器或代码仓库链接。main.tex 仍使用“代码和数据将公开”的脚注。源码清单存于 `artifacts/evaluation/clarification-benchmark/discobench-arxiv-source-inventory.json`，其余 API 核查结果存于 `artifacts/evaluation/clarification-benchmark/discobench-resource-check-20261202.json`。

这些结果说明当前尚未取得可验证的官方任务文件和可运行评测器。公开检索结果无法证明资源从未发布。需要官方仓库、数据包或补充材料的可访问入口来完成接入。

## 接入时要核对的内容

需要完整任务 ID、逐步公开的检查点问题、检查点参考答案、歧义标签与区分线索，以及官方模拟用户、裁判和动作预算。候选策略仅接收当前公开问题及真实交互记录，隐藏字段由环境和裁判使用。两组采用相同检索后端。官方实验使用 Tavily，若使用项目现有搜索服务，应在配置和报告中记下后端差异。

按官方附录 B，CE-A 为正确针对歧义提问的检查点数除以发生 Ask 的检查点数。CE-B 为正确提问且成功推进的检查点数除以发生 Ask 的检查点数。需要继续执行取得答复后的求解过程，保留检查点到达数和漏问情况，核对官方跨任务聚合及无 Ask 时的处理规则。

CE-A、CE-B 的图表数值待真实任务轨迹产生后写入。已完成的 AskBench 结果在 `artifacts/evaluation/clarification-benchmark/pilot-20261202-v2/`。
