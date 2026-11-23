# IdeaAgent-insighttoast 快速版实现计划

状态（2026-11-17）：本机快速版已实现并完成 Windows 端到端验收。跨设备访问仍需先确定 HTTPS 部署方式。

## 产品范围

组织者在会后上传 WAV、MP3 或 M4A，查看处理状态。系统生成带出处的会后简报，包含讨论重点、待核实的问题、检索发现和下一步建议。组织者检查报告后，按场邀请参会者，也可以撤回访问权限。参会者打开本场报告即可看到完整内容，不需要跟随播放进度。

首版假设参会者权限指**只读查看和下载本场报告**。原始录音、逐字稿、声纹和名单管理由组织者访问。参会者报告可保留时间戳、经组织者确认可分享的引文和公开来源。产品范围为上传后批处理，两种角色分别为组织者和参会者。

## 复用和文件布局

| 层 | 快速版做法 |
| --- | --- |
| 音频 | `app.py` 调用根目录 `idea_agent.py` 的 WhisperX 转写及字段转换，沿用 FFmpeg 和当前 Windows 环境。结果写入 `private/meetings/<meeting-id>/`。 |
| 会后调研 | 沿用现有整场规划、DeepSeek Search 和报告综合逻辑。展示方式参考 InsightToast 的话题分组、证据卡和来源引用。会议没有待查问题时，保留讨论摘要和待办。 |
| 页面 | `frontend/` 沿用 React/Vite；文本卡片、引用解析和原话定位由 InsightToast 组件精简适配，许可见 `INSIGHTTOAST_LICENSE`。组织者可回听和定位，参会者页只展示发布快照。 |
| 服务 | `app.py` 是独立 FastAPI 入口，负责上传、处理、发布、导出和逐场权限。它只调用父项目的 `transcribe()`、`plan_research()` 和 `generate_result()`，不调用父项目的全局结果指针。 |
| 存储 | 录音、完整转写、草稿和发布版存入忽略的 `private/`。SQLite 保存会议、发布状态和访问授权；访问码只保存 SHA-256 摘要。前端只挂载 `dist/assets`，私有目录没有静态路由。 |

InsightToast 的 LangGraph 可用来参考「判断信息缺口 → 检索 → 带来源地呈现」，原图逐块处理实时转写，检索还与 Qdrant 等依赖相连。快速版沿用已经适配整场录音的查询链路，图表生成、实时字幕、通话和消息推送留到独立需求。复用上游代码时保留 MIT 许可和署名。

## 权限设计

- 组织者通过服务端鉴权后上传、查看音频和逐字稿、审核发布以及发放或撤销授权。现有本地人员名单和声纹候选可帮助核对参会人，授权由组织者单独确认。
- 每场会议按参会者签发独立的随机访问码。通过表单提交访问码换取短期会话，服务端保存访问码摘要并支持到期、撤销。每次请求报告正文或 Markdown 都检查会话、报告是否已发布，以及该参会者在本场的授权。
- 参会者可读同一份经组织者确认发布的报告。发布时生成不含完整逐字稿的 `published/report.json`，只保留卡片所需的可分享引文。草稿和内部文件只走组织者接口。组织者撤权后，下次访问即被拒绝。已下载的文件由持有人保管，服务端无法收回。
- 第一轮在本机验证双角色访问。跨设备验收需要可达的 HTTPS 地址；部署方式留待确定。音频和声纹留在本地处理，整场逐字稿会发给 DeepSeek 规划，检索服务接收整理后的查询词。首轮联调用公开样本。

## 实施顺序和验收

- [x] **跑通批处理。** 从独立浏览器入口上传 InsightToast 公共录像的 45 秒音频片段，真实调用 WhisperX、pyannote、整场 DeepSeek 规划和报告生成；草稿约 2 分 20 秒完成。录音、转写和报告只写入快速版私有目录。
- [x] **完成会后简报。** 组织者可回听、定位原话、预览和发布；参会者可阅读完整 Markdown 报告。公开片段走通了“无调研任务”分支；明确标注的固定响应夹具验证了文本卡片、引用编号和原话定位。没有把固定响应当成真实检索结果。
- [x] **接入按场授权。** HTTP 回归使用两场会议、两个参会授权，覆盖未登录、跨会议、未发布、参会者请求音频/转写、无会话直链下载和撤权后旧会话；页面验收覆盖发码、查看、下载和撤权后刷新。
- [x] **在真实 Windows 环境走通页面。** 本机 Edge 实际完成上传、进度查看、回放、发布、参会者打开、Markdown 下载与撤权；桌面截图已检查。401 和 403 是登录探测与撤权拦截的预期响应，未发现其他浏览器运行错误。
- [ ] **跨设备 HTTPS 验收。** 确定部署方式后设置 `INSIGHTTOAST_COOKIE_SECURE=1`，再检查跨设备登录、下载和撤权。

## 开发环境

从父项目 `D:\projects\IdeaAgent` 开发。快速版复用根目录 `.venv` 的 Python 3.11.16、FFmpeg、WhisperX 3.8.6 和父项目 `.env` 中的 `HF_TOKEN`、`DEEPSEEK_API_KEY`。它没有新增 Python 依赖。

首次启动前，在快速版目录创建本地配置并填写强密码和随机会话密钥：

```powershell
Set-Location D:\projects\IdeaAgent\IdeaAgent-insighttoast
Copy-Item .env.example .env
notepad .env
Set-Location .\frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run build
Set-Location ..
.\Start-InsightToast.cmd
```

浏览器打开 [http://127.0.0.1:4355/](http://127.0.0.1:4355/)。本机 HTTP 保持 `INSIGHTTOAST_COOKIE_SECURE=0`；只有部署到 HTTPS 后才改为 `1`。访问码只在创建后显示一次，请由组织者自行安全传给对应参会者。

本机回归命令：

```powershell
Set-Location D:\projects\IdeaAgent\IdeaAgent-insighttoast
..\.venv\Scripts\python.exe -m unittest -v test_app
Set-Location .\frontend
npm.cmd run lint
npm.cmd run build
Set-Location D:\projects\IdeaAgent
.\.venv\Scripts\python.exe -m unittest -v test_idea_agent
```

当前验证结果：快速版 2 项 HTTP/批处理回归、父项目 12 项回归、前端 lint 和生产构建均通过。跨设备访问与 HTTPS 尚未验证。
