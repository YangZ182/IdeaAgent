# 六组 AMI 会议数据核查

开发集为 ES2008、ES2003。测试集为 ES2014、TS3010、IS1007、ES2007。名单沿用已确定的 seed=42 抽样。

官方原始人工稿压缩包为 `D:\projects\IdeaAgent\.idea-agent\ami_manual_1.6.1.tar.gz`。下表逐字稿为从该包解析的本地 JSON，保留词级时间戳和说话人。

| 会议 | 划分 | 逐字稿路径 | 卡片路径 | 卡片数 | 缺失项及说明 |
|---|---|---|---|---:|---|
| ES2008a | dev | [ES2008a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2008a.json>) | [b758464c-46ab-4f0a-8b8f-dec7944ee8be.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/b758464c-46ab-4f0a-8b8f-dec7944ee8be.json>) | 7 | 无；复用冻结ASR抽取字段；证据来自input.json |
| ES2008b | dev | [ES2008b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2008b.json>) | [ES2008b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2008b.json>) | 3 | 无；官方人工稿制卡 |
| ES2008c | dev | [ES2008c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2008c.json>) | [ES2008c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2008c.json>) | 5 | 无；官方人工稿制卡 |
| ES2008d | dev | [ES2008d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2008d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |
| ES2003a | dev | [ES2003a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2003a.json>) | [f53f1f74-6018-43a4-a417-0b57e1488336.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/f53f1f74-6018-43a4-a417-0b57e1488336.json>) | 5 | 无；复用冻结ASR抽取字段；证据来自input.json |
| ES2003b | dev | [ES2003b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2003b.json>) | [ES2003b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2003b.json>) | 4 | 无；官方人工稿制卡 |
| ES2003c | dev | [ES2003c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2003c.json>) | [ES2003c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2003c.json>) | 9 | 无；官方人工稿制卡 |
| ES2003d | dev | [ES2003d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2003d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |
| ES2014a | test | [ES2014a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2014a.json>) | [aed57fe4-54f2-449b-bb70-d87bd65581d8.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/aed57fe4-54f2-449b-bb70-d87bd65581d8.json>) | 3 | 无；复用冻结ASR抽取字段；证据来自input.json |
| ES2014b | test | [ES2014b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2014b.json>) | [ES2014b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2014b.json>) | 4 | 无；官方人工稿制卡 |
| ES2014c | test | [ES2014c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2014c.json>) | [ES2014c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2014c.json>) | 5 | 无；官方人工稿制卡 |
| ES2014d | test | [ES2014d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2014d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |
| TS3010a | test | [TS3010a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/TS3010a.json>) | [b84b2f4a-1d63-45c7-87b0-82b0e5c66617.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/b84b2f4a-1d63-45c7-87b0-82b0e5c66617.json>) | 3 | 无；复用冻结ASR抽取字段；证据来自input.json |
| TS3010b | test | [TS3010b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/TS3010b.json>) | [TS3010b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/TS3010b.json>) | 6 | 无；官方人工稿制卡 |
| TS3010c | test | [TS3010c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/TS3010c.json>) | [TS3010c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/TS3010c.json>) | 5 | 无；官方人工稿制卡 |
| TS3010d | test | [TS3010d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/TS3010d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |
| IS1007a | test | [IS1007a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/IS1007a.json>) | [6952030c-a0cf-4e68-a869-715bcc8685d3.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/6952030c-a0cf-4e68-a869-715bcc8685d3.json>) | 4 | 无；复用冻结ASR抽取字段；证据来自input.json |
| IS1007b | test | [IS1007b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/IS1007b.json>) | [IS1007b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/IS1007b.json>) | 5 | 无；官方人工稿制卡 |
| IS1007c | test | [IS1007c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/IS1007c.json>) | [IS1007c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/IS1007c.json>) | 10 | 无；官方人工稿制卡 |
| IS1007d | test | [IS1007d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/IS1007d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |
| ES2007a | test | [ES2007a.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2007a.json>) | [ee6d51df-6caf-4bf0-b3d4-69b37af5fa86.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/figures/ami20-multi-idea-20261216/snapshot/files/.idea-agent/runtime/idea_cards/ee6d51df-6caf-4bf0-b3d4-69b37af5fa86.json>) | 3 | 无；复用冻结ASR抽取字段；证据来自input.json |
| ES2007b | test | [ES2007b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2007b.json>) | [ES2007b.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2007b.json>) | 7 | 无；官方人工稿制卡 |
| ES2007c | test | [ES2007c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2007c.json>) | [ES2007c.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/cards/ES2007c.json>) | 1 | 无；官方人工稿制卡 |
| ES2007d | test | [ES2007d.json](<D:/OneDrive - HKUST (Guangzhou)/桌面/IdeaAgent/artifacts/runs/rq3/prepared/transcripts/ES2007d.json>) | 无需生成 | 0 | 无；d场仅生成查询，按方案无需制卡 |

开发集已有73个90秒查询窗口及801个模型相关性评分，四种方法的完整排名均已生成。
开发集主要指标纳入64个有相关卡片且候选数大于3的查询，先在团队内平均，再对两个团队宏平均。
模型评分由Codex在当前对话上下文中完成，未经过人工验证。测试集卡片已生成，测试集标注和检索仍未运行。
20%复评和最终论文图表仍待完成。开发阶段共同提及提示词已调整，制卡校验修复重试有单独变更记录。
