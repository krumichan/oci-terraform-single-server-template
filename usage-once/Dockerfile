FROM eclipse-temurin:21-jdk-jammy@sha256:e9208fed15b4bf24c2d8d074c3bc2441b58e9804aaf9ba96e09899d0d3081bb4 AS compiler
COPY PinnedCa.java PemCa.java /build/
RUN javac -encoding UTF-8 -d /opt/trust/classes /build/*.java \
    && jlink --add-modules java.base,jdk.crypto.ec --strip-debug --no-header-files --no-man-pages --output /opt/trust/runtime

FROM python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd AS client
COPY requirements.txt /opt/requirements.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check --require-hashes \
    --no-deps --no-compile --only-binary=:all: -r /opt/requirements.txt
COPY --from=compiler /opt/trust /opt/trust
WORKDIR /opt/screen
COPY --chmod=0444 screen_once.py usage_once.py trust_once.py screen_usage_install.py screen_usage_transport_review.py operator-shape-review.sql ./
COPY --chmod=0444 changes/scripts/sql/20270102_screen_translation_usage.sql ./changes/scripts/sql/
RUN chmod 0555 changes changes/scripts changes/scripts/sql
USER 65532:65532
RUN test -r changes/scripts/sql/20270102_screen_translation_usage.sql && test ! -w changes/scripts/sql
ENTRYPOINT ["/usr/local/bin/python", "-I", "-B", "/opt/screen/usage_once.py"]
