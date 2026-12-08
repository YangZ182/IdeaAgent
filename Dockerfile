# IdeaAgent 云端转写 worker（路线 B）
# 构建（在仓库根目录执行）：docker build -t ideaagent-transcribe .
# 运行方式见 REMOTE_TRANSCRIBE.md。

# CUDA 12.8 运行时，匹配仓库固定的 PyTorch cu128 轮子。
# 若该 tag 不可用，可换成 12.8.0-runtime-ubuntu22.04。
FROM nvidia/cuda:12.8.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # 模型权重与缓存统一写入 /models，可挂载命名卷持久化。
    HF_HOME=/models/hf-cache \
    TORCH_HOME=/models/torch-cache \
    NLTK_DATA=/models/nltk-data

# 1) FFmpeg + Python 3.11（Ubuntu 22.04 默认 3.10，用 deadsnakes）。
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        software-properties-common \
    && add-apt-repository -y ppa:deadsnakes/ppa \
    && apt-get update && apt-get install -y --no-install-recommends \
        python3.11 python3.11-venv \
    && python3.11 -m venv /opt/venv \
    && rm -rf /var/lib/apt/lists/*

ENV PATH="/opt/venv/bin:$PATH"

# 2) PyTorch（CUDA cu128）。显式锁定 +cu128 本地版本，避免与 PyPI 的 CPU 轮子混淆。
RUN python -m pip install --extra-index-url https://download.pytorch.org/whl/cu128 \
        torch==2.8.0+cu128 \
        torchaudio==2.8.0+cu128 \
        torchvision==0.23.0+cu128

# 3) WhisperX 与其余运行依赖（版本与 README 第 49 行一致）。
RUN python -m pip install \
        whisperx==3.8.6 \
        faster-whisper==1.2.1 \
        pyannote-audio==4.0.0 \
        torchcodec==0.7.0 \
        scipy==1.17.1 \
        fastapi==0.116.1 \
        uvicorn==0.35.0 \
        python-multipart

# 4) WhisperX 时间对齐需要 nltk 的 punkt_tab，提前下载避免首次运行联网。
RUN python -m nltk.downloader -d /models/nltk-data punkt_tab

# 5) 运行时只需这三个文件即可导入（worker + ideaagent 包）。
WORKDIR /app
COPY remote_transcribe_server.py /app/
COPY ideaagent/__init__.py /app/ideaagent/
COPY ideaagent/whisperx.py /app/ideaagent/

VOLUME ["/models"]
EXPOSE 8001

CMD ["python", "remote_transcribe_server.py"]
