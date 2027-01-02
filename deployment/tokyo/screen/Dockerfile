# 운영 시 검증된 화면 번역 Core 이미지의 digest를 전달한다. 기본값은 호환성 확인용이다.
ARG CORE_IMAGE=eclipse-temurin:21-jre-jammy
FROM ubuntu:22.04 AS build
WORKDIR /build
RUN test "$(dpkg --print-architecture)" = amd64 && \
    apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update -qq && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates git cmake ninja-build g++ make

# 태그 이동을 허용하지 않고 검증한 커밋의 소스만 사용한다.
RUN git init -q . && \
    git -c http.version=HTTP/1.1 fetch --depth=1 --no-tags https://github.com/ggml-org/llama.cpp.git refs/tags/b13895 && \
    git checkout --detach -q FETCH_HEAD && \
    test "$(git rev-parse HEAD)" = af9545a50850bd6ccde01ff25f4b419139dacd29

# 실행 시 CPU 이외의 가속기와 외부 모델 다운로드가 필요 없는 독립 바이너리를 만든다.
RUN cmake -S . -B out -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_CCACHE=OFF \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_APP=OFF \
    -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TOOLS=ON -DLLAMA_OPENSSL=OFF \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_NUMBER=13895 && \
    cmake --build out --target llama-server --parallel 4 && \
    strip out/bin/llama-server

FROM ${CORE_IMAGE} AS screen
ARG VALIDATION_ID
LABEL tc.screen.check=$VALIDATION_ID
COPY --from=build /build/out/bin/llama-server /opt/screen/bin/llama-server
COPY --from=build /build/LICENSE /opt/screen/licenses/llama.cpp.txt
RUN test "$(dpkg --print-architecture)" = amd64 && \
    grep -qx 'VERSION_CODENAME=jammy' /etc/os-release && \
    /opt/screen/bin/llama-server --version && \
    sha256sum /opt/screen/bin/llama-server
