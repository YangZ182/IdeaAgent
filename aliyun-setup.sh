#!/usr/bin/env bash
# IdeaAgent 云端转写 worker（路线 B）—— 阿里云 GPU 实例一键初始化 + 启动
#
# 前提：
#   1. Ubuntu 22.04 x86_64，已装 NVIDIA 驱动（建议 ≥ 570，torch cu128 / CUDA 12.8）
#   2. 当前目录包含：Dockerfile、docker-compose.yml、remote_transcribe_server.py、ideaagent/
#   3. 已接受 pyannote 模型条款，并准备好 HF_TOKEN
#
# 用法（二选一）：
#   # 以 root 直接跑
#   export HF_TOKEN=hf_你的token                 # 必需
#   export REMOTE_TRANSCRIBE_TOKEN=随机长串       # 公网开放时强烈建议
#   bash aliyun-setup.sh
#
#   # 或用 sudo（-E 保留环境变量，否则 HF_TOKEN 会丢）
#   export HF_TOKEN=hf_你的token
#   sudo -E bash aliyun-setup.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "✗ 请以 root 运行：sudo -E bash aliyun-setup.sh"
  exit 1
fi

echo "==> [1/6] 检查 NVIDIA 驱动"
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "✗ 未找到 nvidia-smi。请安装 NVIDIA 驱动（≥ 570），或改用阿里云「预装 GPU 驱动」的镜像。"
  exit 1
fi
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
if [ "$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n1 | cut -d. -f1)" -lt 570 ]; then
  echo "⚠ 驱动低于 570，torch cu128 / CUDA 12.8 可能无法运行，建议升级驱动。"
fi

echo "==> [2/6] 安装基础工具（curl / gnupg）"
if ! command -v curl >/dev/null 2>&1 || ! command -v gpg >/dev/null 2>&1; then
  apt-get update
  apt-get install -y curl ca-certificates gnupg
fi

echo "==> [3/6] 安装 Docker"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
else
  echo "    Docker 已存在：$(docker --version)"
fi

echo "==> [4/6] 安装并配置 nvidia-container-toolkit"
if ! command -v nvidia-ctk >/dev/null 2>&1; then
  distribution=$(. /etc/os-release; echo "$ID$VERSION_ID")
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
    gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -s -L "https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list" | \
    sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    > /etc/apt/sources.list.d/nvidia-container-toolkit.list
  apt-get update
  apt-get install -y nvidia-container-toolkit
fi
if ! docker info 2>/dev/null | grep -q "Runtimes:.*nvidia"; then
  nvidia-ctk runtime configure --runtime=docker
  systemctl restart docker
fi

echo "==> [5/6] 检查令牌与部署文件"
if [ -z "${HF_TOKEN:-}" ]; then
  echo "✗ 未设置 HF_TOKEN。请：export HF_TOKEN=hf_你的token（需已接受 pyannote 模型条款）"
  exit 1
fi
[ -z "${REMOTE_TRANSCRIBE_TOKEN:-}" ] && echo "⚠ 未设置 REMOTE_TRANSCRIBE_TOKEN，公网开放 8001 端口时强烈建议设置。"
for f in Dockerfile docker-compose.yml remote_transcribe_server.py ideaagent/whisperx.py; do
  [ -e "$f" ] || { echo "✗ 缺少 $f，请先克隆仓库或把部署文件传上来。"; exit 1; }
done

echo "==> [6/6] 构建并启动 worker（首次拉取 torch / whisperx 较慢）"
docker compose up -d --build

sleep 3
echo ""
echo "==> 完成。健康检查："
curl -fsS http://127.0.0.1:8001/health && echo "" || echo "（未通过，用 docker compose logs -f transcribe 看日志）"
echo ""
echo "本地 .env 请配置："
echo "  REMOTE_TRANSCRIBE_URL=http://<公网IP>:8001"
echo "  REMOTE_TRANSCRIBE_TOKEN=${REMOTE_TRANSCRIBE_TOKEN:-（未设置，本地也留空）}"
