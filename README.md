# IdeaAgent

IdeaAgent 通过一个本地服务处理会议录音、主动澄清、调研、跨会议记忆和报告存储。当前用于个人使用，打开网页即可管理会议、人物和查看报告，无需登录、会话密钥或访问码。原始录音留在本机。DeepSeek 读取整场逐字稿来制定计划，检索服务只接收整理后的公开查询。

## 当前实现与模块来源

| 功能 | 已实现的行为 | 复用与自写部分 |
| --- | --- | --- |
| 本地转写 | 接收 WAV、MP3、M4A。生成逐字稿、起止时间和 `SPEAKER_00` 等说话人标签，保留原始 `audio.json`。 | 直接调用 **WhisperX 3.8.6 CLI**，转写、时间对齐和 pyannote 说话人区分由 WhisperX 完成。**FFmpeg** 转换音频。IdeaAgent 负责 Windows 运行适配和 JSON 字段转换。 |
| 跨会议人物与记忆 | 在本机比较 WhisperX 声纹，由用户确认、撤销或重新匹配人物。相关历史会议作为带来源的规划上下文，未决问题保留原始依据。 | SQLite 和会议文件保存在 `.idea-agent\runtime`，重启服务后仍可读取。 |
| 网页交互 | 使用音频播放器回听录音，查看时间线和字幕、展开卡片、定位主依据发言、点开网页来源。支持上传录音、运行本地会议样本、查看状态和下载 Markdown。 | IdeaAgent 独立实现 React 前端。早期交互设计参考过 InsightToast 的卡片、引用和逐字稿呈现方式，相关来源记录保存在 `frontend/THIRD_PARTY_NOTICES.md`；运行时不依赖其代码或服务。 |
| 制定调研计划 | 从全文提取多个 Idea，逐 Idea 调用 DeepSeek 组织想法并初步确认可行性，每个 Idea 最多保留十项会改变路线判断的高层问题。排除模型版本、API、硬件参数和工程步骤等实现细节。 | 提示词参照 [Omakase 附录 C.4–C.5](https://arxiv.org/html/2604.08898v1)。 |
| 执行检索 | 所有公开调研任务统一用 **DeepSeek Search**，包括论文相关问题和跨论文比较。每项保存来源、证据和执行状态。 | IdeaAgent 负责调用、字段转换和网页引用展示。 |
| 生成和保存报告 | 有证据时，用一次 DeepSeek 调用把检索结果整理成发现、路线影响、证据缺口和下一步验证。报告生成后自动保存在本机，可直接回看和下载，无需发布。 | 建议生成参照 Omakase 附录 C.6。FastAPI 提供上传、后台任务、状态和文件导出。 |

## 现场同步转写

在当前 Windows 电脑用 Chrome 或 Edge 打开 http://127.0.0.1:4344/，选择“现场录音”，填写可选标题后点击“开始录音”并允许麦克风。录音期间按短段更新中文为主的转写初稿，夹杂的英语术语保留；人物区分在会后执行。第一次使用会准备本机缓存的 small 转写模型。

点击“结束录音”后等待保存完成。此时可回放音频和阅读初稿；点击“开始会后分析”才执行完整 WhisperX 校正、人物区分、声纹匹配和现有澄清、调研流程。音频上传和样本入口仍按原流程自动处理。

首次准备同步转写模型，在项目根目录运行（需要联网下载一次，已有缓存会复用）：

```powershell
.\.venv\Scripts\python.exe -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='.idea-agent/hf-cache/hub')"
```

同步转写使用本地 faster-whisper，不需要 DeepSeek 凭据；会后分析仍需要原有模型与服务凭据。初稿独立保存在 `live_transcript.json`，不会作为正式人物或调研依据。 本地转写按音频顺序处理，PCM缓冲最多40秒；持续落后超过30秒时暂停字幕并提示，完整录音仍可在结束后保存。字幕连接失败时录音继续，结束后仍可保存完整录音；保存成功前不要刷新或关闭网页，保存失败时使用重试或下载录音。 如果强制关闭录音网页而没有完成保存，当前录音预约会保留；重启 Start-IdeaAgent.cmd 后可恢复其他操作，中断音频会明确标记，不能当作完整录音。

## 代码边界

- `idea_agent.py` 是根目录兼容入口，实际服务组装位于 `src/ideaagent/app.py`。
- `src/ideaagent/` 按 API、转写、调研、会议、交互和埋点模块组织。会议编排位于 `meetings/`；个人使用无需网页登录鉴权。
- `src/ideaagent/meetings/store.py` 与 `src/ideaagent/meetings/memory.py` 分别负责会议状态和跨会议人物记忆，数据统一写入 `.idea-agent\runtime`。
- `frontend/` 是唯一在运行时提供的网页，生产构建由根服务直接挂载。
- 两个旧应用目录已归档到 `D:\projects\IdeaAgent-archive-20261126\legacy-apps`，不再参与主项目运行。旧数据如需导入，可向迁移工具显式提供归档路径。

## 项目结构

```text
src/ideaagent/       服务包：api、transcription、research、meetings、interaction、observability
tests/unit/         单元测试
tests/integration/  集成测试
data/               datasets、annotations、feedback、literature
experiments/        clarification、transcription、speaker_attribution
artifacts/          transcripts、runs、baselines、training、statistics、figures、presentations、manuscripts
tools/              data、evaluation、maintenance、presentations
docs/               研究文档与演示源文件
frontend/           React 网页
mobile/             Android 与 HarmonyOS 客户端
models/             模型权重和许可证
vendor/WhisperX/    固定版本的第三方源码
.idea-agent/        本机运行数据和缓存
```

数据集、人工标注和反馈按类别分开放在 `data/`。转写、每次运行、固定基线、统计、图表和交付文件分别放在 `artifacts/` 下；`.idea-agent/runtime` 继续保存用户会议与人物记忆。

## Windows 启动

工作目录为 `D:\projects\IdeaAgent`。前端基于 InsightToast 提交 `d394ef86da8c20d569a4923fec08b56703488ee0`，其旧参考代码已归档；WhisperX 源码固定到标签 `v3.8.6`，位于 `vendor/WhisperX`。

首次安装依赖，在项目根目录执行：

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path (Get-Location) '.uv-python'
uv python install 3.11
uv venv --python 3.11
uv pip install --python .\.venv\Scripts\python.exe 'torch==2.8.0' 'torchaudio==2.8.0' 'torchvision==0.23.0' 'whisperx==3.8.6' 'faster-whisper==1.2.1' 'pyannote-audio==4.0.0' 'torchcodec==0.7.0' 'fastapi==0.116.1' 'uvicorn==0.35.0' 'websockets==15.0.1' 'python-multipart' 'python-dotenv' 'requests' 'networkx==3.6.1' 'scipy==1.17.1' 'ai-edge-litert==2.3.0'
.\.venv\Scripts\python.exe -m nltk.downloader -d .\.idea-agent\nltk-data punkt_tab
```

本机安装时从公开镜像下载了 PyTorch wheel，并与 PyPI 发布的 SHA-256 比对。若重建此环境并使用现有缓存，将安装命令中的 `'torch==2.8.0'` 替换为 `'.\.tools\wheels\torch-2.8.0-cp311-cp311-win_amd64.whl'`，并在 `uv pip install` 后加 `--offline`。

下载 FFmpeg 7.1.1 shared 版，将其解压到 `.tools`。在 Hugging Face 登录并接受 pyannote 模型的使用条款，把 `.env.example` 复制为根目录 `.env`，填写有读取权限的 `HF_TOKEN`、官方 `DEEPSEEK_API_KEY` 和手机使用的 `PHYSIO_TOKEN`。PowerShell 中已有的同名环境变量优先。修改凭据后重启处理服务。 [FFmpeg 下载](https://github.com/Gyan/codexffmpeg/releases/tag/7.1.1) · [pyannote 模型](https://huggingface.co/pyannote/speaker-diarization-community-1) · [DeepSeek API](https://platform.deepseek.com/)

日常使用时，双击 `Start-IdeaAgent.cmd`，或在项目根目录执行下面的命令。启动后打开 [IdeaAgent](http://127.0.0.1:4344/)，保留启动窗口。

```powershell
Set-Location D:\projects\IdeaAgent
.\Start-IdeaAgent.cmd
```

运行单元测试（从项目根目录执行）：

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
.\.venv\Scripts\python.exe -m unittest discover -s tests\unit -t .
```

本地回放评估脚本位于 `tools/evaluation/replay_idea_agent.py`；实验脚本和输出位置见各实验目录的 README。

首次构建或修改前端后，运行下面的命令更新网页文件：

```powershell
Set-Location D:\projects\IdeaAgent\frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run build
```

打开首页即可选择会议样本预听并运行，也可以上传自己的 WAV、MP3 或 M4A。处理完成后可回听原话、检查人物与历史、查看并下载报告。旧 `/participant` 地址会跳回首页。运行数据自动保存在 `.idea-agent\runtime`，其中 `ideaagent.sqlite3` 保存会议索引与人物记忆，`meetings\<会议ID>` 保存录音、逐字稿和报告。关闭网页或重启服务不会清除这些数据。

旧的根项目结果和已归档子项目数据可先预览再导入。预览不会写文件；确认清单后显式加 `--apply`。旧数据源保持原样。当前重构未执行这项迁移。

```powershell
Set-Location D:\projects\IdeaAgent
.\.venv\Scripts\python.exe .\tools\data\migrate_ideaagent.py
.\.venv\Scripts\python.exe .\tools\data\migrate_ideaagent.py `
  --subapp-source D:\projects\IdeaAgent-archive-20261126\legacy-apps\IdeaAgent-insighttoast\private
# 人工确认预览清单后才可在同一命令末尾增加 --apply
```

规划发现会改变检索方向的问题时，网页会暂停检索并显示「继续确认」。回答后重新规划；也可选「稍后回答」，同一问题第三次仍未回答时按常见情形继续。每场最多询问五个问题。当前问题状态写入 `draft_plan.json`，用户原始答复单独写入 `user_answers.json`。

## 手机运动触发待确认问题

### Android 原生采集端

工程位于 `mobile\android`。Mate 60 的 HarmonyOS 4.2 兼容环境报告 Android 12（API 31）。Android App 在用户点击「连接并自动监听」后启动前台服务，保持一条可手动停止的常驻通知。服务等待待确认问题，出现问题后以 20 ms 的请求间隔采集三轴加速度，约每 500 ms 上传一批。Windows 沿用同一套手机接口和 TinyML-HAR。走停触发后服务停止采样并发布「待确认问题」通知。点击通知可以回答或稍后处理，操作完成后服务继续等待。连接配置保存在 App 私有目录。监听没有应用层时长上限，监听期间使用部分唤醒锁以支持熄屏后的轮询和采集，停止监听时释放。

本机用 PowerShell 7 和 DevEco 自带的 OpenJDK 8、AAPT2、D8、zipalign、apksigner 构建。首次构建会在 `build` 生成调试签名，保留该目录即可继续覆盖安装。

```powershell
Set-Location D:\projects\IdeaAgent
$apk = & .\mobile\android\Build-Android.ps1
$adb = '.\.tools\android-platform-tools-usb\scrcpy-win64-v3.3.4\adb.exe'
& $adb devices -l
& $adb install --no-incremental -r $apk
& $adb shell am start -W -n com.zheyang.ideaagent.android/.MainActivity
```

在 Mate 60 上解锁并确认安装。局域网使用时，手机填写 `http://电脑局域网IPv4:4344` 和电脑 `.env` 中的 `PHYSIO_TOKEN`。USB 联调时，可以运行 `& $adb reverse tcp:4344 tcp:4344`，然后填 `http://127.0.0.1:4344`。重插 USB 后需重新添加反向端口映射。运行 `& $adb logcat -s IdeaAgentImu` 可查看上传序号、服务端确认序号、样本数及相邻样本最大间隔。

2026-11-24 在 Mate 60 上完成构建、安装、启动和前台推理验证。使用 USB 反向端口连接 AMI ES2014a 的独立测试副本时，退到桌面 125 秒内连续确认 230 批、6,876 个样本，服务端序号从 415 增到 645，相邻样本最大间隔 30 ms，实际采样约 55 Hz。

### HarmonyOS API 8 采集端

2026-11-24 真机状态：Mate 60 / HarmonyOS 4.2 的前台采样、推理和回答已验证。当前 API 8 采集端退到后台后仍会发生挂起，后台走停与锁屏持续采集尚未通过验收；开启允许后台活动、关闭电池优化后仍复现。以下描述为当前代码流程。

在 HarmonyOS API 8 手机端配置连接并启用自动监听后，后台服务每两秒检查会议状态。会议产生尚未打开的待确认问题时，手机自动开始采集 IMU；没有问题时保持等待。手机以 50 Hz 采集三轴加速度，可选择同时采集陀螺仪；数据每 500 ms 通过局域网上传，Windows 使用 LiteRT 2.3.0 运行 TinyML-HAR。连续三个高置信步行窗口后再出现五个高置信静止窗口时，手机发布一次待确认通知。提醒使用支持横幅、声音和振动的通知类别。页面退到后台后停止打开问题，点通知返回 App 后走现有问题次数、提交和「稍后回答」流程。

在 `.env` 增加一个仅用于手机接口的随机令牌并重启服务：

```dotenv
PHYSIO_TOKEN=替换为足够长的随机字符串
```

手机工程位于 `mobile\harmony-api8`。在这台电脑上可用以下命令构建 API 8 HAP：

```powershell
Set-Location D:\projects\IdeaAgent\mobile\harmony-api8
$env:NODE_HOME = 'D:\LeStoreDownload\DevEco Studio\tools\node'
$env:JAVA_HOME = 'D:\LeStoreDownload\DevEco Studio\jbr'
$env:PATH = "$env:NODE_HOME;$env:JAVA_HOME\bin;$env:PATH"
.\hvigorw.bat assembleHap --mode module -p product=default -p module=entry@default -p buildMode=debug
```

连接已开启调试的设备后，检查目标并安装签名 HAP：

```powershell
$hdc = 'C:\Users\win11\AppData\Local\Huawei\Sdk\hmscore\3.0.0_8\toolchains\hdc.exe'
& $hdc list targets
& $hdc app install -r .\entry\build\default\outputs\default\entry-default-signed.hap
```

本机 API 8 HDC 可识别 Mate 60（HarmonyOS 4.2）。也可使用项目内已有的 ADB 安装：

```powershell
$adb = 'D:\projects\IdeaAgent\.tools\android-platform-tools-usb\scrcpy-win64-v3.3.4\adb.exe'
& $adb devices -l
& $adb push .\entry\build\default\outputs\default\entry-default-signed.hap /sdcard/Download/ideaagent-bg8-fix.hap
& $adb shell bm install -p /sdcard/Download/ideaagent-bg8-fix.hap -r
```

在系统设置中开启此 App 的通知总开关。该机的 `requestEnableNotification` 不支持弹窗授权，需要手动开启。手机页面收到首批样本上传确认后才显示「正在采集」。持续任务使用 API 8 的 `@ohos.backgroundTaskManager`。

先启动电脑服务，在手机填写电脑的 `http://局域网IPv4:4344` 和同一个 `PHYSIO_TOKEN`，点一次「连接并自动监听」。连接配置保存在 App 私有目录，后台服务读取配置并自动建立监听会话。重复连接会接回已有会话。监听无时长上限，可点「停止监听」结束；问题处理完后回到等待状态，有新问题时再次自动采集。采样间隔超过 100 ms、上传中断超过 5 秒或待确认任务变化都会清空本次步行/静止证据。手机只保留最多 128 个尚未上传的样本，服务端只在内存保留当前窗口和推理统计。

模型权重及 MIT 许可证在 `models\tinyml-har`，固定到上游提交 `dd65c1478a038fbdde09c00d81aed5cdf1e300c5`。模型只使用三轴加速度推理，六通道模式中的陀螺仪按独立时间戳上传并保留给调试。上游模型依赖 UCI-HAR 的腰部手机采集分布，手持或口袋中的真实准确率仍需用目标手机验收。

新录音处理完成后，可直接回听原话，确认或撤销说话人与本地人物的关联，并读取本机保存的报告。

本机验收时已提前缓存 WhisperX 和 pyannote 权重，并在启动处理服务前设置 `$env:HF_HUB_OFFLINE = '1'`。这个设置只影响 Hugging Face 的模型加载，DeepSeek 调研仍联网。初次下载模型时使用默认的在线模式。

已有 WhisperX 文件可用 `idea_agent.load_transcript(Path("已有目录/audio.json"))` 直接读入，再交给 `plan_research()` 检查计划。规划会调用真实 DeepSeek。加拿大样本是政策讨论，可用于检查无科研构思时的报告和录音回看。

## 加拿大会议样本

上游 Demo 附带一份加拿大会议录像。本机历史会议记录中保留了该场完整录音和处理结果；当前 `data/datasets` 样本目录存放 20 段 AMI 音频，不含加拿大音轨或下列切片。下表记录的是上游录像的议题范围，方便查阅来源。 [InsightToast 原始录像](https://github.com/ubixgroup/InsightToast/blob/d394ef86da8c20d569a4923fec08b56703488ee0/frontend/public/video.mp4)

| 文件 | 原录像范围 | 长度 |
| --- | --- | --- |
| 00 加拿大会议 - 完整录音.m4a | 完整音轨 | 5:07 |
| 01 加拿大会议 - 减排目标与工业碳定价.wav | 00:00–02:00 | 2:00 |
| 02 加拿大会议 - 联邦碳定价与魁北克.wav | 01:58–03:35 | 1:37 |
| 03 加拿大会议 - 加拿大与欧盟碳市场.wav | 03:39–05:06 | 1:27 |

## AMI 长会议样本

`data/datasets` 另有 20 段 AMI 英语会议录音，可在 IdeaAgent 的「会议样本」下拉菜单中选择 `AMI` 开头的文件。原音频由 AMI Consortium 发布，来源为爱丁堡大学的 [AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/)，许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。样本由原始混合耳麦音轨转为单声道 M4A，超过 20 分钟的场次取开头 20 分钟。

| 文件 | 时长 | 内容 | 原始音频 |
| --- | ---: | --- | --- |
| AMI ES2003a.m4a | 19:00 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2003a.Mix-Headset.wav) |
| AMI ES2004a.m4a | 17:29 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2004a.Mix-Headset.wav) |
| AMI ES2007a.m4a | 20:00 | 产品设计场景，截取前 20 分钟 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2007a.Mix-Headset.wav) |
| AMI ES2008a.m4a | 17:23 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2008a.Mix-Headset.wav) |
| AMI ES2010a.m4a | 10:44 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2010a.Mix-Headset.wav) |
| AMI ES2011a.m4a | 18:34 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2011a.Mix-Headset.wav) |
| AMI ES2012a.m4a | 18:25 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2012a.Mix-Headset.wav) |
| AMI ES2013a.m4a | 13:45 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2013a.Mix-Headset.wav) |
| AMI ES2014a.m4a | 19:09 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2014a.Mix-Headset.wav) |
| AMI ES2015a.m4a | 19:07 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/ES2015a.Mix-Headset.wav) |
| AMI IN1009.m4a | 20:00 | 非场景会议，截取前 20 分钟 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IN1009.Mix-Headset.wav) |
| AMI IS1001a.m4a | 15:09 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1001a.Mix-Headset.wav) |
| AMI IS1003a.m4a | 15:13 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1003a.Mix-Headset.wav) |
| AMI IS1004a.m4a | 13:17 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1004a.Mix-Headset.wav) |
| AMI IS1005a.m4a | 17:05 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1005a.Mix-Headset.wav) |
| AMI IS1006a.m4a | 14:11 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1006a.Mix-Headset.wav) |
| AMI IS1007a.m4a | 16:06 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1007a.Mix-Headset.wav) |
| AMI IS1008a.m4a | 15:44 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1008a.Mix-Headset.wav) |
| AMI IS1009a.m4a | 13:59 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/IS1009a.Mix-Headset.wav) |
| AMI TS3010a.m4a | 17:21 | 产品设计场景 | [WAV](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/HeadsetAudio/TS3010a.Mix-Headset.wav) |

## Idea Cards 与 Idea Graph

短 Idea 生成与存储位于 `src/ideaagent/idea_cards`，关系判断、SQLite 反馈和 NetworkX 3.6.1 有向加权 PPR 位于 `src/ideaagent/idea_graph`。会议编排负责调用两个模块。

每场卡片独立保存到 `.idea-agent/runtime/idea_cards/<meeting_id>.json`，记录报告修订号和文本哈希。现有详情、报告 JSON 下载和发布快照提供对应的 Idea。旧报告内嵌的 Idea 可兼容读取并由既有迁移入口导入。

召回使用直接排序前两张有效卡作为等权种子，图可扩展到组织者全库中通过时间、状态和手动排除过滤的历史卡，最多采用五张。找旧质疑或验证方法时，对应关系的查询权重乘二。本场的历史快照记录实际采用的卡片与图路径。

会后反馈按来源会议和卡片对保存。整场会议内有共同讨论理由及每张卡原话依据的多卡共同提及，按组内卡片对每场增加 0.10，强化后的边权上限为 1。共同进入报告上下文的卡片对默认只记录共同召回，不增加权重。同场采用较强信号，重跑覆盖本场记录，后续会议才使用这些增量。图数据保存在原有 SQLite 中。

持续回归在项目解释器下运行。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests\unit -t .
.\.venv\Scripts\python.exe -m unittest discover -s tests\integration -t .
```

## 多 Idea 识别与问题生成实验（P1–P2）

这个实验检查能否先从一场会议识别多个可以独立验证的想法，再围绕每个想法提出研究问题。P1 每场读取一次完整逐字稿，同时提取附有发言引用的已确认范围和约束（`confirmed_facts`），P2 针对每个 Idea 单独读取同一份全文，生成 0–10 项候选任务。模型使用现有 DeepSeek 配置。结果用于评估拆分和规划质量，尚未接入网页会议处理。

输入来自已完成的 20 场 AMI WhisperX 转写批次 `artifacts/transcripts/local/ami20-local-20261208-152422`。原始录音位于 `data/datasets`，WhisperX 将录音转换为含时间戳和说话人标签的 `results/<会议编号>/audio.json`。历史 `question_breakdown` 实验使用官方人工稿，它与本实验的发言编号分别计算。

```text
data/datasets/*.m4a
  → 已完成的 WhisperX 转写 → artifacts/transcripts/local/.../results/<会议>/audio.json
  → P1 提取 → artifacts/runs/idea_planning/<run_id>/<会议>/ideas.json
  → P2 逐 Idea 规划 → 同目录 plans.json
  → 逐批统计 → <run_id>/summary.json
```

实验在 Windows 项目目录中使用 Python 3.11 虚拟环境。模型调用需要联网，根目录 `.env` 或进程环境变量中需要设置 `DEEPSEEK_API_KEY`，进程环境优先。运行会产生模型费用，每场正常调用次数为 1 加 Idea 数，失败最多重试一次。

先运行三场样本，终端显示本次时间戳批次编号。

```powershell
Set-Location -LiteralPath 'D:\projects\IdeaAgent'
.\.venv\Scripts\python.exe -B -X utf8 experiments\question_breakdown\run_idea_planning.py --meetings ES2014a IN1009 IS1008a
```

检查三场结果后扩展到 20 场，替换 `$runId` 为终端打印的批次编号。已完成的阶段和 Idea 会复用。

```powershell
$runId = '20261215-142857'
.\.venv\Scripts\python.exe -B -X utf8 experiments\question_breakdown\run_idea_planning.py --resume $runId --all
```

中断后补跑原批次和重新生成统计分别使用下面两条命令。统计模式只读取已有结果，无模型调用。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 experiments\question_breakdown\run_idea_planning.py --resume $runId
.\.venv\Scripts\python.exe -B -X utf8 experiments\question_breakdown\run_idea_planning.py --resume $runId --summary-only
```

每场只保存两个 JSON，批次级保存两个 JSON，总共 42 个文件。全文保留在原输入位置，产物通过文件路径与 SHA-256 关联输入。

| 文件 | 产生者与来源 | 内容与下游用途 |
|---|---|---|
| 转写批次 `manifest.json` | 已有转写任务读取原始录音信息生成 | 指定 20 场会议清单，供实验选择输入 |
| 转写 `results/<会议>/audio.json` | WhisperX 从录音生成 | 保存原文、秒数和说话人，是所有引用的核对依据 |
| 实验批次 `manifest.json` | 实验入口生成并逐次更新 | 保存模型配置、代码及输入哈希、会议清单、API 请求状态和 Token 用量，用于恢复与复现 |
| 实验 `<会议>/ideas.json` | P1 读取全文生成并校验 | `result.ideas` 保存标题、描述、动机、阶段和直接依据，供 P2 逐个读取 |
| 实验 `<会议>/plans.json` | P2 针对当前 Idea 读取全文生成 | 保存每个 Idea 的规划、候选问题、分类、查询及原文依据，供质量审阅和后续研究 |
| 实验批次 `summary.json` | 从已保存的结果汇总 | 保存 Idea 数、问题数、分类与数量分布、失败项和调用统计，方便检查整个批次 |

`idea_id` 按首次依据在全文出现的顺序生成，例如 `ES2014a-I01`。同批次恢复时直接读取已有 ID。`evidence_ids` 对应标准逐字稿的 `chunk_index`，它是跳过空发言后从 0 开始的编号。题目可以引用 P1 直接依据以外的全文发言。定位一道题需要同时指定会议、Idea ID 和 `plan.tasks[].id`。`source_type` 的 `user` 表示需要用户掌握的信息，`web` 表示公开产品、统计或案例，`academic` 表示论文证据。`depends_on` 只引用同一 Idea 规划中的任务编号。本实验保存查询和依赖，暂不执行这些任务。

P1 的 `ready` 表示提取成功，包括 `result.ideas=[]` 的合法空结果。P2 的 `ready` 可以包含零问题。`failed` 表示两次尝试仍未通过调用或输出校验，包含错误原因。P1 失败时 `plans.json` 为 `blocked`，P2 单项失败时会议为 `partial`，其他 Idea 继续保存。中间保存的文件可能尚无会议级完成状态，查看各条目的状态和进程输出即可确认进度。恢复时补齐失败项。输入哈希或代码配置变化会要求开启新批次，避免混合不同实验条件。

结果追溯可以先打开 `ES2014a/ideas.json` 找到 `ES2014a-I01`，再在同目录 `plans.json` 查找同一 ID 的问题。把问题的 `evidence_ids` 对照 `audio.json` 中跳过空文本后的发言列表，即可查看引用原文及时间。当前验证批次 `20261215-142857` 中，P1 的首个想法为“按键易按、易读且操作简便的电视遥控器”，直接引用编号为 103、104、108、118。`plans.json` 中该 Idea 的第 1 道问题属于 `academic`，询问低成本按键易用性方案的公开先例，引用 124、125、126、127、129，涉及按钮数量与功能复杂度的权衡。后续新批次的拆分可能变化，应以该批次保存的结果为准。

实验输出位于 `artifacts/runs/idea_planning`，固定基线位于 `artifacts/baselines`，人工反馈位于 `data/feedback`，训练输出位于 `artifacts/training`，正式会议及卡片位于 `.idea-agent/runtime`。本入口通过共享业务模块和实验客户端运行，导入时无需初始化正式会议数据库。人工质量判断应单独保存，并标明审阅者及对应批次，不应把候选问题数量作为质量结论。



`confirmed_facts` 从本场发言提取，包含 `text` 与 `evidence_ids`，用于明确会议已经决定的范围及约束。它描述会上说了什么，公开事实仍需后续检索验证。P2 每次仍接收完整逐字稿，不局限于这些事实或目标 Idea 的直接引用。

同一批次中，原始发言文件与代码内容的哈希必须一致才能恢复。`--summary-only` 可读取旧批次重新统计，无需恢复模型运行。批次 `manifest.json` 的 `requests` 为每次模型请求记录会议、Idea、阶段、调用状态和原始 Token 用量，`summary.json` 另提供分类合计、Token 合计、问题数量分布和有效发言编号引用数。有效引用比例仅验证编号存在，语义是否支持问题需要审阅。

前三场的 Codex 逐项审阅保存在 `data/feedback/idea_planning/20261215-142857/agent_review.json`。其中明确标注审阅者为 Codex，并记录拆分、覆盖、引用、问题聚焦、全文利用和重复问题。此记录与人工用户反馈区分，没有代填用户答案或标注为人工金标准。当前样本发现 IS1008a 两道外观与易用性取舍问题语义相近，IN1009 一道实时与离线用途问题可能存在重复确认，后续展示给用户前仍需要筛选。前期试验批次保留在同一实验目录，各自的代码哈希和结果可追溯，正式汇总使用当前验证批次。

本轮验证批次 `20261215-142857` 已完成 20/20 场，共生成 61 个 Idea、247 项候选问题，其中 `user` 55 项、`web` 111 项、`academic` 81 项。IS1003a 和 IS1004a 返回合法的零 Idea 结果，另有一个 Idea 返回零问题。83 次模型请求包含两次输出校验后的重试，所有会议最终均为 `ready`。当前批次 Token 合计 1,001,628，前期试验费用另计，保留在各自批次的请求记录中。

验收核对了 20 份输入哈希、所有参与模块的源代码哈希、Idea 与规划的一一对应、每 Idea 最多五题、任务依赖和 960 处问题引用，引用编号存在比例为 100%。这不代表语义正确率为 100%。已实际执行恢复与只读统计，模型请求保持 83 次。项目虚拟环境中的 99 项单元测试与 6 项集成测试通过。测试覆盖零 Idea、零问题、全文共享、跨段依据、无效引用、数量上限、部分失败、断点复用、输入变化拒绝和实验导入隔离。



## 正式会议的多 Idea 处理

网页中的音频上传、样本运行与“开始会后分析/重新分析”现已使用多 Idea 流程。服务先读取整场正式逐字稿，识别可独立验证的 Idea 及带原话依据的已确认事实，再逐个 Idea 生成候选问题。每次规划都会收到完整逐字稿、当前 Idea、已确认事实、用户答复与相关历史上下文。

```text
完整逐字稿 → Idea 提取及缓存 → 逐 Idea 出题
  → 原有会议澄清批次 → 答复后复用 Idea ID 并重新规划
  → 逐 Idea 调用原调研、证据综合与短卡生成
  → 独立 Idea Cards + 按 Idea 分节的会议报告
```

问题通过 `idea_id` 关联想法，会议内任务编号统一且不重复。沿用每场最多五个用户澄清问题、原有稍后回答次数与保守假设规则，每个 Idea 最多十项候选任务。相同文本的问题可共享一次答复，并在页面显示关联的 Idea 标题。其他 Idea 的相关发言和已确认答复可以作为共享背景。所有待确认问题完成后开始调研，各 Idea 分别检索、综合并生成一张对应短卡。

业务编排集中在已有 `research/service.py`，全文规划与校验集中在 `research/pipeline.py`，会议状态仍由 `meetings/organizer.py` 管理。复用 `idea_cards/extractor.py`，此次正式接入没有新增业务源文件。网页通过报告的 `ideas` 数组显示多卡及原文依据按钮，旧 `idea` 字段继续兼容旧报告。

运行数据以 `.idea-agent/runtime/meetings/<meeting_id>` 为会议根目录，来源与用途如下。

| 路径 | 来源 | 用途 |
|---|---|---|
| `audio.json` | 原录音经 WhisperX 转写 | 正式发言与时间戳来源，已有结果继续复用 |
| `input.json` | 正式转写读取器生成，调研结束补充证据事件 | 所有 Idea 共用的全文及页面证据定位，不在每个 Idea 下重复保存 |
| `ideas.json` | P1 模型读取全文后生成 | 保存提取结果、已确认事实、输入哈希和提取 Prompt 版本，澄清恢复时复用拆分及 ID |
| `draft_plan.json` | 逐 Idea 规划后由会议编排保存 | 保存合并后的任务、Idea 元信息、澄清问题和归属，方便追溯规划 |
| `user_answers.json` | 原有澄清批次读取用户答复后生成 | 保留用户答复，模型假设仍保存在计划中 |
| `ideas/<idea_id>/research.json` | 当前 Idea 的原调研执行器生成 | 保存该 Idea 的问题、检索来源、结果与执行状态 |
| `ideas/<idea_id>/report.md` 与 `report.json` | 当前 Idea 的原综合逻辑生成 | 保存该 Idea 的独立调研报告，作为对应短卡的生成材料 |
| 根目录 `research.json` | 各 Idea 结果汇总 | 按 Idea 分组并兼容读取扁平任务列表 |
| 根目录 `report.md` 与 `report.json` | 各 Idea 独立报告汇总 | 网页报告和下载内容，JSON 包含全部 Idea Cards |
| `.idea-agent/runtime/idea_cards/<meeting_id>.json` | 原卡片存储模块写入 | schema 2 保存带唯一 Idea ID、标题、原文依据、文本哈希、状态和报告版本的卡片集合 |

卡片的 `ready`、`empty`、`failed` 分别表示生成成功、合法空结果和生成失败。某个 Idea 的规划或调研失败会在对应卡片保留错误状态，其他 Idea 继续处理，会议提示部分未完成。零 Idea 时保留空集合和会议报告。旧 schema 1 单卡及旧报告内嵌 Idea 可继续读取，无需批量迁移。发布快照与 JSON 下载包含整个卡片集合。

每张 ready 卡片以 `idea_id` 独立参与历史筛选、关系判断、PPR、共同提及和共同召回。同一场会议可有多个节点。旧的单卡报告沿用原来的会议 ID。旧的会议级汇总边不分摊给新节点，后续会后分析按卡片对重判并缓存。已保存的报告和历史快照保留生成时的结果。

在 Windows PowerShell 使用原环境运行，启动方式保持一致。

```powershell
Set-Location -LiteralPath 'D:\projects\IdeaAgent'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests\unit -t .
.\.venv\Scripts\python.exe -B -m unittest discover -s tests\integration -t .
Push-Location frontend
npm.cmd run build
Pop-Location
.\Start-IdeaAgent.cmd
```

网页地址为 `http://127.0.0.1:4344/`。已有服务进程需重启一次以加载新后端，浏览器刷新后加载新前端。已完成的旧会议保持原报告，点击重新分析才会生成多 Idea 结果。独立实验入口仍可使用；正式模块变更后，旧实验批次的源代码哈希检查会阻止继续生成新结果，可用 `--summary-only` 阅读旧统计，新的实验应开启新批次。

本次正式接入验收使用项目原有虚拟环境，99 项单元测试、9 项集成测试及前端 lint/build 通过。合成会议的两个 Idea 分别完成三项真实公开检索、证据综合和卡片生成，页面已实际打开并检查多卡显示与原文定位。验收会议已清理，未保留在正式历史记忆中。
