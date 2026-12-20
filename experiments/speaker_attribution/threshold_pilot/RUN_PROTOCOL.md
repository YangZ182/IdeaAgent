# 全部现有样本声纹批处理：2026-11-27

## Material Passport

- Origin Skill: academic-research-suite / experiment-agent
- Origin Mode: run + descriptive validation
- 用户授权：所有当前样本保存声纹向量、完成统计与图表，并选择最终阈值。
- 错误偏好：优先避免认错人，允许显示未知。
- Status: RUNNING；最终结果以 artifacts/all-current-20261127/analysis/summary.json 为准。

## 本次实际数据范围

现有 data/datasets/ 下的全部 20 场 AMI m4a，官方标注对应 80 名唯一人物。
另加本机已有 ES2003b.wav、ES2003c.wav，只作补充跨会议检查，不下载新录音。
全部音轨做完整说话人分段与聚合声纹保存；另对每场互不重叠的前后半段独立推理，
中间留 10 秒间隔。完整音轨声纹只用于存档，不作为半段 probe 的参考。

这是依据“当前样本”执行的版本，与 PLAN.md 中未来补齐多组 a/b/c/d 会话的候选设计有区别：
主分析验证同一会议不同时间片段；仅 ES2003 组有现成后续会话。
不把同会话结果写成跨会议泛化验证。

## 真值、划分和防泄漏

- AMI annotations.zip 的全局人物 ID 与词级时间作为依据；说话人 A/B/C/D 不跨会议直接当人物 ID。
- evaluation_manifest.json 在新分数产生前冻结：开发 10 场/40 人，测试另 10 场/40 人。
- 每区预先选择 20 名 known，另 20 名 unknown；开发、测试人物无交集。
- 历史校准使用的 ES2003、ES2004、ES2007 均位于开发集。
- 每名 known 只选前半段的一个参考；参考要求主导人物词时间交叠占比 >=0.8，选有效语音量最多的簇。
- probe 不更新图库；不把完整音频、重编码副本、重叠片段当作独立的登记/测试。
- 原文件、16kHz单声道PCM和分片PCM各自保存哈希；确认每场前后半段无时间重叠。
- probe 有效簇按至少 2 秒官方词时间交叠映射到主导人物；纯度低于0.8者标为mixed，保留在统计并另列风险。
- 零向量、无标注重叠、漏人、拆分等另外报告覆盖率；不能把可评分簇的比例冒充全部真实人物召回率。

## 运行方式

本机 Windows，项目 `.venv` 的 Python3.11、torch2.8.0+cpu、WhisperX3.8.6、pyannote.audio4.0.0。
直接解码现有音频送入安装版 DiarizationPipeline，不重复跑 ASR 或 DeepSeek。
与生产 transcribe() 的额外AAC转码有所不同；模型/聚类版本和执行批大小写入manifest。

工作目录 D:\projects\IdeaAgent：

```powershell
.\.venv\Scripts\python.exe .\experiments\speaker-threshold-pilot\extract_all.py
.\.venv\Scripts\python.exe .\experiments\speaker-threshold-pilot\analyze_all.py
.\.venv\Scripts\python.exe -m unittest discover -s experiments/speaker-threshold-pilot -p test_analysis.py
```

实际正式提取的批大小参数以 manifest 和 extract.log 记录为准；
首轮默认batch1的性能试跑由本任务主动结束，保存在timing-baseline，不冒充已完成样本。
提取器可以显式 --resume 复用来源匹配的已完成产物，失败不会悄悄无限重跑。

## 统计选择规则（先于测试结果冻结）

t=-1..1，步长0.005；m=0..2，步长0.01。
开发集要求 unknown FPIR<=1%、known错身份率<=1%；最大化正确自动关联数。
并列时先取更少known错身份，再取更高t、更高m。
没有任何正确自动关联的“全部拒绝”不算可行解。
若无实用可行解，输出人工确认策略与失败证据，不编造已验证的阈值。

阈值选择使用同场冲突处理前的保守误识率；额外报告当前应用的冲突规则（多个簇竞争同一人物时全部拒绝）后的表现。
模型算法不因测试结果修改。analysis/frozen_threshold.json 保存候选；后续若选择变化会报错，避免看测试后重调。

主指标：图库 unknown FPIR、known错身份率、known正确自动关联率、拒绝率和覆盖率。
辅助指标：相关配对的余弦分布与ROC；配对数不当独立人物数。
按会议簇2,000次bootstrap；只有10会议簇/分区，尤其零错误区间不证明零风险。
最终阈值只作为当前数据域的候选/推荐；不能声称已证明1%跨会议/目标麦克风误识保证。

## 输出与隔离

- extractions/<code>/{full,enroll,probe}.json：实际声纹与分段；不覆盖旧逐字稿。
- manifest.json、evaluation_manifest.json、extraction-progress.json、extract.log：来源、冻结划分、进度及失败。
- analysis/{scores/pairs/probes/coverage/gallery等CSV、summary.json、threshold_results.png/svg}：统计结果。
- 原人物库、当前服务及原生产阈值保持独立；不将实验人物混进个人联系人库。
- 人类校对如需补充，保存到 human-review/，与模型结果分离。

批处理和分析均完成后另写结果报告，明确实际完成量、失败量、参数、推荐阈值与适用范围。
