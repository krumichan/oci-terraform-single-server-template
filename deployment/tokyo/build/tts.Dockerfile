FROM python:3.11-slim-bookworm
RUN apt-get update \
    && apt-get install --no-install-recommends -y ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home translacat
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=10001:10001 translacat_tts ./translacat_tts
USER 10001
ENTRYPOINT ["python","-B","-m","translacat_tts.service"]
