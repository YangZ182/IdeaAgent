# 云端转写（路线 B）

路线 B 把最耗时的「会后正式转写」交给带 GPU 的云端 worker，本机只保留实时字幕（faster-whisper）与网页交互。这样不改变现有的人物区分、声纹匹配和跨会议记忆逻辑：云端返回的仍是完整 WhisperX JSON（`segments` + `speaker_embeddings`），本机照常 `load_transcript`。

## 架构

| 环节 | 运行位置 | 引擎 | 说明 |
| --- | --- | --- | --- |
| 现场实时字幕 | 本机 | faster-whisper small（CPU int8） | 低延迟，不迁移 |
| 会后正式转写 | 云端 GPU | WhisperX 3.8.6 + pyannote | `--device cuda --compute_type float16` |
| 人物区分 / 声纹匹配 | 本机 | 复用云端返回的 `speaker_embeddings` | 逻辑不变 |
| 规划 / 检索 / 报告 | 本机 → DeepSeek API | — | 不变 |

数据流：本机 `transcribe()` 先用 FFmpeg 把录音转成 `audio.m4a`（供网页回放），再上传到 `{REMOTE_TRANSCRIBE_URL}/transcribe`，把返回的完整 JSON 存成 `audio.json`。若未配置 `REMOTE_TRANSCRIBE_URL`，则退回本机 CPU WhisperX，行为与原来一致。

## 云端实例准备

- **GPU**：CUDA 12.8（对应 PyTorch cu128 轮子），显存建议 ≥ 8 GB，T4 / RTX 4090 / 3090 等均足够。
- **系统**：Linux x86_64（WhisperX 依赖的 `torchcodec`、`triton` 只在 x86_64 Linux 提供）。
- **FFmpeg**：必须可用，WhisperX 用 FFmpeg 解码音频。
- **HF_TOKEN**：pyannote `speaker-diarization-community-1` 是 gated 模型，需在 Hugging Face 登录并接受该模型使用条款，再用有读取权限的 token。
- 首次运行会从 Hugging Face 下载 whisperx small、对齐用 wav2vec2 与 pyannote 权重，建议挂载持久化缓存目录。

## 运行方式一：Docker

```bash
# 在仓库根目录构建（torch/whisperx 体积大，首次较慢）
docker build -t ideaagent-transcribe .

# 运行：挂载缓存卷、传入 HF_TOKEN；REMOTE_TRANSCRIBE_TOKEN 可选
docker run --gpus all -d --name ideaagent-transcribe \
  -p 8001:8001 \
  -e HF_TOKEN=hf_你的token \
  -e REMOTE_TRANSCRIBE_TOKEN=换成足够长的随机字符串 \
  -v ideaagent-models:/models \
  ideaagent-transcribe
```

阿里云 GPU 实例可改用 `aliyun-setup.sh` 一键完成：驱动检查、Docker 与 nvidia-container-toolkit 安装、`docker compose up` 构建启动；用法见脚本开头注释（注意用 `sudo -E bash aliyun-setup.sh` 以保留 `HF_TOKEN` 环境变量）。

`--gpus all` 需要宿主机装好 NVIDIA 驱动与 nvidia-container-toolkit。缓存统一落在容器 `/models`（`HF_HOME` / `TORCH_HOME` / `NLTK_DATA` 已指向其子目录），挂载命名卷后重建容器也能保留权重。

## 运行方式二：裸机

```bash
# 安装 Python 3.11 与 ffmpeg（Ubuntu 示例）
sudo apt-get update && sudo apt-get install -y python3.11 python3.11-venv ffmpeg

# 建虚拟环境
python3.11 -m venv .venv
source .venv/bin/activate

# 安装依赖（torch 走 cu128 索引装 GPU 版，版本与 README 第 49 行一致）
pip install --extra-index-url https://download.pytorch.org/whl/cu128 \
  torch==2.8.0+cu128 torchaudio==2.8.0+cu128 torchvision==0.23.0+cu128
pip install whisperx==3.8.6 faster-whisper==1.2.1 pyannote-audio==4.0.0 \
  torchcodec==0.7.0 scipy==1.17.1 fastapi==0.116.1 uvicorn==0.35.0 python-multipart
python -m nltk.downloader -d .cache/nltk-data punkt_tab

# 把仓库里这三个文件按同目录结构放到工作目录
#   remote_transcribe_server.py
#   ideaagent/__init__.py
#   ideaagent/whisperx.py

export HF_TOKEN=hf_你的token
export REMOTE_TRANSCRIBE_TOKEN=换成足够长的随机字符串
# 默认监听 0.0.0.0:8001；可用 HOST / PORT 环境变量覆盖
python remote_transcribe_server.py
```

## 本地 `.env` 配置

在根目录 `.env` 追加两个键（见 `.env.example`）：

```dotenv
REMOTE_TRANSCRIBE_URL=http://<云主机IP>:8001
REMOTE_TRANSCRIBE_TOKEN=换成足够长的随机字符串
```

`REMOTE_TRANSCRIBE_URL` 留空时使用本机 CPU WhisperX；`REMOTE_TRANSCRIBE_TOKEN` 需与云端 worker 的 `REMOTE_TRANSCRIBE_TOKEN` 一致，云端未设置时本地也不必设置。修改后重启本机服务。

## 验证

1. 健康检查：

```bash
curl http://<云主机IP>:8001/health
# 期望 {"ok": true, "ffmpeg": true}
```

2. 直接测转写（用仓库里的短样本，先确认令牌校验与 CUDA 可用）：

```bash
curl -X POST http://<云主机IP>:8001/transcribe \
  -H "Authorization: Bearer $REMOTE_TRANSCRIBE_TOKEN" \
  -F "file=@meeting-samples/01 加拿大会议 - 减排目标与工业碳定价.wav" \
  -o audio.json
```

返回的 `audio.json` 应包含 `segments`（带 `speaker`）和 `speaker_embeddings`。

3. 端到端：配置好 `.env` 后重启本机服务，在网页「会议样本」选一个 AMI 或加拿大样本运行，会后分析完成后确认逐字稿与人物区分正常；同时可在云端 worker 日志看到对应转写调用。

## 注意事项

- **令牌与暴露面**：`/transcribe` 除可选的 Bearer 令牌外没有鉴权，公网开放时务必设置 `REMOTE_TRANSCRIBE_TOKEN`，并尽量限制来源 IP。
- **隐私**：正式录音会上传到云端 worker，原始音频不再完全留在本机，请按需评估。
- **超时**：本地上传超时 `(30, 3600)` 秒，worker 转写超时 3600 秒，超长会议请提前测试。
- **版本一致性**：worker 与本地共用 `ideaagent/whisperx.py` 的同一套 CLI 参数，务必保持 `whisperx==3.8.6`、`pyannote-audio==4.0.0` 等版本一致，避免声纹模型版本（`SPEAKER_MODEL`）不一致导致跨会议匹配失真。
