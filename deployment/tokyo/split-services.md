# 도쿄 분리 서비스 운영

운영 서버는 이미지 태그 대신 검증한 digest를 사용한다. Core는 GitHub의 Tokyo release 워크플로로 검증과 배포를 수행한다. 분리 서비스는 Core Compose 프로젝트와 별도 이름으로 실행한다. TLS, 자격증명, 상태 값은 호스트에서 관리한다.

## 카메라와 웹툰 OCR

- 카메라 Go 서비스는 인증을 Core에서 확인한다. OCR은 도쿄의 `capture.py`로, 텍스트 번역은 기존 OCI AI로 전달한다.
- 웹툰 Fastify는 별도의 도쿄 `webtoon.py`에 페이지 OCR을 요청한다. 이미지와 좌표는 도쿄에서 처리하고 번역할 텍스트만 OCI AI로 전달한다. 웹툰의 DB와 R2 객체는 해당 서비스의 작업 수명과 계정 삭제 계약을 따른다.
- 각 실행 파일을 PaddleOCR가 포함된 동일한 AI 이미지에 읽기 전용으로 마운트한다. 언어 모델 캐시는 별도 볼륨에 둔다. 워커는 영어·일본어·한국어 모델에 대한 최초 인식이 끝난 뒤에 루프백 포트를 연다.
- 카메라 워커는 `SERVER_API_KEY`를 검증한다. 웹툰 워커는 `WEBTOON_OCR_KEY`로 페이지 호출을 확인하고, `WEBTOON_TRANSLATION_KEY`는 OCI 번역 프록시로만 보낸다. 두 워커 모두 `/healthz`를 제공한다.
- Docker의 카메라·웹툰 OCR 검사는 각각 `127.0.0.1:18102/healthz`와 `127.0.0.1:18096/healthz`를 조회한다. AI 이미지의 공통 음성용 검사는 OCR 워커를 실행할 때 재정의한다.
- 카메라와 웹툰의 신규 공개 경로를 열기 전에 레거시 OCR 작업을 확인한다. 전환 후에는 웹툰 원본 다운로드와 삭제가 같은 전용 DB·R2에서 처리되는지 확인한다.

## 운영 데이터와 복구

가계부와 단어장, 웹툰이 운영 쓰기를 받은 이후에는 기존 Core 스키마로 공개 요청을 보내기 전에 데이터와 탈퇴 연동을 대조한다. Core 롤백은 `compatible-core-releases`에 포함된 SHA만 실행한다.

문서 번역 입력·결과는 `noswap` tmpfs에 놓인다. 전용 TLS 주소와 인증서 갱신 타이머, Core 세션 검증, OCI 문서 모델 경로가 각각 정상이어야 한다. 회사 데이터 대신 합성 문서로 생성, 번역 및 다운로드를 점검한다.

Docker 컨테이너를 재시작하면 systemd 타이머에서 `verify-document-no-swap.sh`를 호출해 문서 앱과 공개 프록시의 현재 cgroup에 스왑 제한을 다시 적용한다. 각 cgroup의 `memory.swap.max`와 `memory.swap.current`가 0인지 확인한다.

공용 TTS는 루프백에 두고 소설·언어학습 소비자 키를 분리한다. Runpod GPU 과금 설정은 이 릴리스 작업과 별도로 관리한다.

## 소설과 언어학습

소설의 회차·번역 작업·카탈로그 스냅샷·낭독은 도쿄 Go 서비스에서 관리한다. Go는 전용 TiDB 카탈로그의 쓰기 계정과 기존 R2 음성 자산을 사용한다. Core는 사용자 인증 및 운영 원문·번역 모델 연결을 담당한다. 전환 후 호환 코어 목록에는 새 소설 저장소에 쓰는 릴리스만 허용한다.

Go 소설은 루프백에서 공용 TTS를 호출한다. OCI 언어학습은 전용 Docker 브리지를 통해 클라이언트 인증서로 보호한 도쿄 TLS 경로에 접근한다. 각 서비스의 런타임 자격 파일은 서버에서 관리한다.

운영 호스트에 `verify-split-ingress.sh`를 root 소유의 `/opt/translacat/production/verify-split-ingress`로 설치하면 Tokyo release의 `status`에서 각 서비스의 준비 상태와 인증 응답을 함께 확인한다.
