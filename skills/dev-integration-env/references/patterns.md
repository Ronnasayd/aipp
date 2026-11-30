# Patterns

Placeholders: `<SVC>` service, `<PATH_VAR>` repo dir var, `<PORT>`, `<ENTRY>` main package dir. Replace; keep `${VAR:-default}`.

## Go service (air reload)

Dockerfile:

```dockerfile
ARG GO_IMAGE=golang:<ver>-alpine
FROM ${GO_IMAGE}
RUN apk add --no-cache git gcc musl-dev tzdata && go install github.com/air-verse/air@v1.61.7
WORKDIR /src
CMD ["air", "-c", "/config/.air.toml"]
```

`.air.toml` keys: `root="/src"`, `tmp_dir="/tmp/air"`, `build.cmd="go build -mod=vendor -buildvcs=false -o /tmp/air/app ./<ENTRY>"`, `build.full_bin="cd /src/<ENTRY> && /tmp/air/app"` (when code loads `.env` from cwd), `include_ext=["go"]`, `exclude_dir=["vendor",".git","docs"]`, `exclude_regex=["_test\\.go$"]`, `send_interrupt=true`, `kill_delay="1s"`.

## Node service (dev server reload)

Dockerfile: `ARG NODE_IMAGE=node:<ver>` + `FROM ${NODE_IMAGE}` (ver from `.tool-versions`/`.nvmrc`/engines), `WORKDIR /app`, `ENV HOST=0.0.0.0 PORT=<PORT>`, `CMD ["sh","-c","yarn install --frozen-lockfile && yarn dev"]` (match lockfile: yarn/npm/pnpm).

## Compose service shape

```yaml
<SVC>:
  build: { context: ., dockerfile: <SVC>.dev.Dockerfile, args: { GO_IMAGE: ${GO_IMAGE:-...} } }
  volumes:
    - ${<PATH_VAR>:-<relative default>}:/src     # source, live
    - ./.air.toml:/config/.air.toml:ro
    - go-mod:/go/pkg/mod                          # caches / deps as named volumes
    - go-build:/root/.cache/go-build
  env_file: [ "${<SVC>_ENV_FILE:-${<PATH_VAR>:-...}/<path>/.env}" ]
  ports: [ "<PORT>:<PORT>" ]                      # ports the other repo expects
```

Node: mount repo app dir to `/app`, plus named volumes on `/app/node_modules` and build dir. `depends_on` front -> api. Top-level `name:` to isolate the project.

## Validation commands

```sh
docker compose -f dev.docker-compose.yaml config -q   # never without -q: prints env_file values
docker compose -f dev.docker-compose.yaml up -d --build
curl -s -o /dev/null -w '%{http_code}' localhost:<PORT>/<health>
curl -si -X OPTIONS localhost:<API_PORT>/<path> -H 'Origin: http://localhost:<FRONT_PORT>' -H 'Access-Control-Request-Method: POST' | grep -i access-control-allow-origin
docker compose -f dev.docker-compose.yaml logs --since 1m <SVC>
```
