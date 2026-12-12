# Ecosystems

Frozen install = fails if lockfile and manifest disagree; tests the lockfile as committed. Check project docs/CI first; use what they use.

| Ecosystem      | Lockfile                     | Frozen install                                 | Upgrade one package (step 5 / consolidation) | dependabot.yml `package-ecosystem` |
| -------------- | ---------------------------- | ---------------------------------------------- | -------------------------------------------- | ---------------------------------- |
| uv             | `uv.lock`                    | `uv sync --frozen`                             | `uv lock -P pkg==X`                          | `uv`                               |
| Poetry         | `poetry.lock`                | `poetry install` (after `poetry check --lock`) | `poetry add pkg@X` or `poetry update pkg`    | `pip`                              |
| pip-tools      | `requirements.txt`           | `pip install -r requirements.txt`              | `pip-compile -P pkg==X`                      | `pip`                              |
| npm            | `package-lock.json`          | `npm ci`                                       | `npm install pkg@X`                          | `npm`                              |
| pnpm           | `pnpm-lock.yaml`             | `pnpm install --frozen-lockfile`               | `pnpm update pkg@X`                          | `npm`                              |
| Yarn Berry     | `yarn.lock`                  | `yarn install --immutable`                     | `yarn up pkg@X`                              | `npm`                              |
| Cargo          | `Cargo.lock`                 | `cargo build --locked`                         | `cargo update -p pkg --precise X`            | `cargo`                            |
| Go             | `go.sum`                     | `go mod download && go build ./...`            | `go get pkg@vX && go mod tidy`               | `gomod`                            |
| Bundler        | `Gemfile.lock`               | `BUNDLE_FROZEN=true bundle install`            | `bundle update pkg`                          | `bundler`                          |
| Composer       | `composer.lock`              | `composer install`                             | `composer update vendor/pkg`                 | `composer`                         |
| Maven          | none                         | `mvn -B verify`                                | edit version in `pom.xml`                    | `maven`                            |
| Gradle         | `gradle.lockfile` if enabled | `./gradlew build`                              | edit version, `--write-locks` if locking     | `gradle`                           |
| Docker         | none                         | `docker build .`                               | edit `FROM` tag                              | `docker`                           |
| GitHub Actions | none                         | workflow run on the PR                         | edit `uses:` ref                             | `github-actions`                   |

Smoke when a dir has no tests: import every entry module, or start the binary/server with `--help`/healthcheck. State in the report that smoke ≠ behavior test.
