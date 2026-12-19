# Image cho khối `antigravity` (19/12/2026): agent Gemini qua CLI `agy` của Google Antigravity, làm worker CHIA
# (lớp chia.models.antigravity.AntigravityLLM). flow dùng nó với `python flow/run.py <project> agent --agent antigravity`.
#
# Build (từ thư mục gốc repo):
#   docker build -t chia-antigravity:latest -f docker/antigravity-ray.Dockerfile docker
#
# Dựng FROM image của khối claude (`chia-claude-code`): Ray, Python và gói chia trong đó đã chạy được làm worker của
# cluster này (Ray kiểm Python của worker khớp head tới bản vá). agy cài bằng script chính thức của Google (đường dẫn
# CHIA ghi trong docstring của AntigravityLLM) vào /opt/agy, cho mọi uid đọc được: container chạy với uid của host
# (--user), không phải user ray của image.
# CHƯA BUILD THỬ (sandbox của Claude Code không chạy script cài từ internet): thư mục script cài agy vào có thể khác,
# bước cuối tìm file agy và báo lỗi nếu không thấy.
ARG BASE=ghcr.io/ucb-bar/chia-claude-code:latest
FROM ${BASE}

USER root
RUN (command -v curl >/dev/null || (apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
      && rm -rf /var/lib/apt/lists/*)) \
 && mkdir -p /opt/agy \
 && curl -fsSL https://antigravity.google/cli/install.sh | HOME=/opt/agy bash \
 && AGY="$(find /opt/agy /usr/local -name agy -type f -perm -u+x 2>/dev/null | head -1)" \
 && test -n "$AGY" || { echo "không thấy agy sau khi cài: xem /opt/agy" >&2; exit 1; } \
 && chmod -R a+rX /opt/agy \
 && ln -sf "$AGY" /usr/local/bin/agy

# Kiểm nhanh: có agy, và gói chia của image có lớp AntigravityLLM (CHIA >= 2.0.1).
RUN agy --version || agy --help | head -5 \
 && python3 -c "from chia.models.antigravity import AntigravityLLM; print('AntigravityLLM ok')"
USER ray
