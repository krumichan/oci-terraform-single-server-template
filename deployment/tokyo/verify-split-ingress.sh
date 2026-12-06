#!/usr/bin/env bash
set -euo pipefail

# Docker 상태 확인에 이어 루프백 준비 상태와 공개 요청의 인증 응답을 확인한다.
probe() {
  local name=$1 expected=$2 url=$3 actual
  actual=$(curl --silent --show-error --connect-timeout 2 --max-time 6 \
    --output /dev/null --write-out '%{http_code}' "$url")
  printf '%s_http=%s\n' "$name" "$actual"
  [[ "$actual" == "$expected" ]]
}

# 이미지가 물려받은 AI 음성 검사 대신 각 OCR의 현재 준비 상태를 사용한다.
probe capture_ocr 200 http://127.0.0.1:18102/healthz
probe webtoon_ocr 200 http://127.0.0.1:18096/healthz
probe capture 204 http://127.0.0.1:18106/healthz
probe wordbook 204 http://127.0.0.1:18086/healthz
probe accountbook 200 http://127.0.0.1:18097/actuator/health
probe webtoon 200 http://127.0.0.1:18098/health/ready

# 인증이 필요한 서비스는 실제 상태 코드만 기록한다.
probe accountbook_auth 401 http://127.0.0.1:18097/healthz
probe document_auth 401 http://127.0.0.1:18088/healthz
probe core_session_auth 401 http://127.0.0.1:8080/internal/v1/auth/session
probe novel_gateway_auth 404 http://127.0.0.1:18089/api/v1/syosyetu/n9636x/episodes/1/reader
probe novel_provider_auth 401 http://127.0.0.1:18109/v1/novel-metadata
probe novel 204 http://127.0.0.1:18111/healthz
probe shared_tts 200 http://127.0.0.1:18765/healthz

# 두 독립 워커가 실제 OCR 준비 상태를 Docker에도 보고하는지 검사한다.
for worker in translacat-capture-ocr translacat-webtoon-dedicated-ocr; do
  state=$(docker inspect --format '{{.State.Health.Status}}' "$worker")
  printf '%s_health=%s\n' "$worker" "$state"
  [[ "$state" == healthy ]]
done
