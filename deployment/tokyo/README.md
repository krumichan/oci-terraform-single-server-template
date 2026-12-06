# 도쿄 운영 배포

GitHub Actions의 `TranslaCat Tokyo release`에서 연결 확인, 이미지 준비, 배포, 이전 도쿄 릴리스 복구를 실행한다. `migration/tokyo-release`의 워크플로 변경은 자동으로 호스트 상태만 확인한다. 배포는 SHA를 입력해 실행한다.

GitHub 환경 `tokyo`에 `TOKYO_HOST`, `TOKYO_USER` 변수와 `TOKYO_CI_ED25519_KEY`, `TOKYO_CI_KNOWN_HOSTS` 비밀을 공급한다. 전용 SSH 공개 키는 `restrict,command="/usr/local/libexec/translacat-tokyo-ci"`로 제한한다. 서버의 `ci-ssh.sh`는 이 경로에, `host-release.sh`는 `/usr/local/sbin/translacat-tokyo-release`에 설치한다. SSH 계정에는 이 실행 파일만 비대화형 sudo로 허용한다.

`/opt/translacat/production/runtime.env`는 호스트에서 관리한다. `releases/<git SHA>/compose.yaml`은 해당 릴리스의 실제 이미지 digest를 사용한다. `prepare`가 Compose를 검증하고 이미지를 내려받으면 `deploy`를 실행할 수 있다.

`verify-ingress`는 실제 운영 ingress에 대한 해당 릴리스의 인증·대표 공개 경로 검증을 수행한다. 첫 배포의 `verify-writer-handoff`는 OCI와 도쿄가 동일 데이터에 동시에 쓰지 않도록 기존 writer와 대상 DB·스토리지 소유권을 대조한다. 두 경로는 실제 운영 구성에 맞춰 호스트에 설치한다. 기존 OCI 공개 경로에서 도쿄로 보내는 첫 전환과 데이터 역방향 복구는 현재 ingress 및 데이터 계약을 확인한 뒤 수행한다.
