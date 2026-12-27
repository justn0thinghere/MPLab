# Go Module

**Owner:** Group 6

**Compiler / interpreter:** Go toolchain (Go 1.23, inside the `mplab-go` Docker image)

This module receives a request in the format described in [API_SPEC.md](../../API_SPEC.md) (Section 1) and returns a response in the Section 2 format. The controller starts `languages/go/execute`, sends one request as JSON on stdin and reads one response from stdout (API_SPEC Section 7).

## Host requirements

| Requirement | Why |
| --- | --- |
| Docker (running) | Student code is compiled and run inside the `mplab-go` image |
| Go 1.23 or later | Builds the `executor` program that the `execute` launcher starts |

## Build (once per machine, and after any change to this folder)

Run from the repository root:

```bash
docker build -t mplab-go languages/go
go build -o languages/go/executor languages/go/executor.go
```

The first command builds the sandbox image, with the Go build cache already warm so compiles stay under the 10 s limit. The second builds the executor binary. It is gitignored, so every fresh clone and every deployment must run it.

Check that Go is connected:

```bash
curl -s localhost:8000/api/languages     # "go" should show "available": true
```

## How it works

1. `execute` starts `executor`.
2. `executor` writes the source code to a new temporary folder and compiles it inside an `mplab-go` container (`go build`, 10 s limit).
3. It runs the compiled program inside a second `mplab-go` container with the request's stdin (5 s limit), keeping the first 64 KB of stdout and stderr.
4. It returns `success`, `compile_error`, `runtime_error`, `timeout` or `internal_error`, then deletes the temporary folder.

### Sandbox limits

| Limit | Compile | Run |
| --- | --- | --- |
| Memory 256 MB (`--memory`, `--memory-swap`) | Yes | Yes |
| 1 CPU (`--cpus=1`) | Yes | Yes |
| No network (`--network=none`) | Yes | Yes |
| At most 64 processes (`--pids-limit=64`) | Yes | Yes |
| No Linux capabilities (`--cap-drop=ALL`, `no-new-privileges`) | Yes | Yes |
| Read-only filesystem (`--read-only`, code folder mounted `:ro`, 64 MB `/tmp`) | No: `go build` writes its cache | Yes |

Containers are named `mplab-go-build-…` and `mplab-go-run-…`, removed after each request, and force-removed on timeout. If Docker itself fails (for example, the image was never built), the module returns `internal_error`, not `compile_error`.

## Tests

```bash
go run languages/go/tests/contract_check.go              # all checks
go run languages/go/tests/contract_check.go --skip-slow  # skip the timeout test
```

## Examples

Five concept examples (Task D) are in [`examples/`](examples/README.md).
