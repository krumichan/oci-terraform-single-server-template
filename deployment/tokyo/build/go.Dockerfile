FROM golang:1.25-bookworm AS build
WORKDIR /src
ARG GO_PACKAGE=.
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -o /out/service "$GO_PACKAGE"

FROM debian:bookworm-slim
ARG INCLUDE_FFMPEG=false
RUN apt-get update \
    && if [ "$INCLUDE_FFMPEG" = true ]; then \
        apt-get install --no-install-recommends -y ca-certificates ffmpeg; \
    else apt-get install --no-install-recommends -y ca-certificates; fi \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home translacat
WORKDIR /app
COPY --from=build --chown=10001:10001 /out/service /app/service
USER 10001
ENTRYPOINT ["/app/service"]
