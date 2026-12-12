# Acceptance only. Build unmodified upstream sources from a verified Go module.
FROM golang:1.24.8-bookworm@sha256:4ed690d6649d63c312b99a6120025ec79ce3b542968a37da53d6236c7c61a848 AS build
ENV GOTOOLCHAIN=local GOMAXPROCS=4
RUN set -eu; \
    mod=github.com/minio/minio@v0.0.0-20260212201848-7aac2a2c5b7c; \
    go mod download -json "$mod" > /tmp/source.json; \
    grep -F '"Sum": "h1:/qdoYujxF5MBLDMVLeiYJ/7fBa1HikX39Dvzb9Ji8pA="' /tmp/source.json; \
    cd "$(go env GOMODCACHE)/$mod"; \
    go build -mod=readonly -buildvcs=false -o /tmp/minio .
FROM golang:1.24.8-bookworm@sha256:4ed690d6649d63c312b99a6120025ec79ce3b542968a37da53d6236c7c61a848
COPY --from=build /tmp/minio /usr/local/bin/minio
ENV HOME=/tmp MINIO_BROWSER=off MINIO_UPDATE=off
USER 65534:65534
ENTRYPOINT ["/usr/local/bin/minio"]
