# Go Module

**Owner:** Group 6

**Compiler / interpreter:** Go toolchain (Go 1.23, inside the `mplab-go` Docker image)

This module receives a request in the format described in [API_SPEC.md](../../API_SPEC.md) (Section 1) and returns a response in the Section 2 format. The controller starts `languages/go/execute`, sends one request as JSON on stdin and reads one response from stdout (API_SPEC Section 7).


## Language summary (Task A)

Go (often called Golang) is an open-source, compiled programming language designed at Google by Robert Griesemer, Rob Pike, and Ken Thompson (first announced in 2009, with Go 1.0 released in 2012). It was created to combine the readability and fast development cycle of dynamic languages with the performance, static safety, and straightforward deployment of compiled languages.

### At a glance

| Property | Go |
| --- | --- |
| **Execution model** | Compiled directly to a native, standalone binary (no VM or external runtime needed) |
| **Typing** | Statically and strongly typed, with type inference (for example, `:=`) |
| **Memory management** | Automatic garbage collection; supports pointers without pointer arithmetic |
| **Paradigms** | Imperative/procedural, concurrent (goroutines and channels), composition over inheritance |
| **Error handling** | Explicit `error` return values (with `panic`/`recover` reserved for unrecoverable failures) |
| **Standard tooling** | Built-in `go run`, `go build`, `go test`, `go fmt`, and `go mod` |
| **Version in MPLab** | Go 1.23 inside the `mplab-go` Docker image (`Go 1.23 or later` on the host) |

### Key characteristics

- **Minimal syntax and fast compilation:** Go has a compact set of 25 keywords and an enforced formatting standard (`gofmt`), making unfamiliar code easy to read and quick to compile.
- **Built-in concurrency:** Lightweight goroutines and typed channels (`chan`, `select`) let programs run work concurrently without managing raw OS threads directly.
- **Interfaces and composition:** Instead of class hierarchies or an `implements` keyword, Go uses struct embedding for reuse and satisfies interfaces implicitly whenever a type defines the required methods.
- **Explicit error paths:** Functions return errors as ordinary values rather than throwing `try`/`catch` exceptions, keeping failure handling visible at the call site. `defer` handles cleanup reliably before a function returns.
- **Runtime safety and easy deployment:** Automatic bounds checks catch invalid indexing with a runtime `panic` (exit code `2`, as shown in Task B), garbage collection eliminates most manual memory bugs, and `go build` outputs a single executable ready to run in a minimal container.

### Strengths and trade-offs

| Strengths | Trade-offs |
| --- | --- |
| Simple, readable syntax with a short learning curve | Repetitive `if err != nil` boilerplate in error-heavy code |
| Fast builds and low-overhead native performance | Garbage collection adds small runtime overhead compared to manual memory languages (e.g., C, Rust) |
| Strong standard library for networking, HTTP, JSON, and testing | No classical inheritance, method overloading, or operator overloading |
| Single-binary builds suited to containers and sandboxed execution | Fewer abstractions for highly complex OOP or metaprogramming patterns |

### Common uses

Go is widely used for cloud infrastructure and container tooling (such as Docker and Kubernetes), backend APIs and microservices, command-line tools, and networked systems. Its fast compilation and self-contained binaries also fit well in MPLab's `mplab-go` sandbox, where student code is compiled and executed in isolated containers with no extra runtime to install.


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

## Installation guide (Task B)

MPLab needs the Go toolchain in two places:

| Where | What it's for | How it's installed |
| --- | --- | --- |
| Inside the `mplab-go` Docker image | Compiling and running student code in the sandbox | Automatically, by `docker build -t mplab-go languages/go` (based on `golang:1.23-alpine`) |
| On the host (faculty VM or your laptop) | Building the `executor` program that `execute` starts | By hand, with the steps below |

Any Go release from 1.23 onwards works on the host. Download the file for your system from [go.dev/dl](https://go.dev/dl/).

### Linux (faculty VM)

```bash
# 1. Download the release for your machine (replace <VERSION>, e.g. 1.23.x or newer)
wget https://go.dev/dl/go<VERSION>.linux-amd64.tar.gz

# 2. Remove any old installation and unpack the new one into /usr/local/go
sudo rm -rf /usr/local/go && sudo tar -C /usr/local -xzf go<VERSION>.linux-amd64.tar.gz

# 3. Add Go to the PATH (put this line in ~/.profile or ~/.bashrc to keep it)
export PATH=$PATH:/usr/local/go/bin
```

On an ARM machine, use the `linux-arm64` file instead.

### macOS

Download and open the `.pkg` installer from [go.dev/dl](https://go.dev/dl/), or install with Homebrew:

```bash
brew install go
```

### Windows

Download and run the `.msi` installer from [go.dev/dl](https://go.dev/dl/), then open a new terminal.

### Check the installation

```bash
go version
```

It should print the installed version, for example `go version go1.24.7 linux/amd64`.

### Command-line demonstration

These show the Go toolchain working on its own, before MPLab is involved.

**1. Run a program directly.** `go run` compiles to a temporary folder and runs the result:

```go
// hello.go
package main

import "fmt"

func main() {
	fmt.Println("Hello from Go!")
}
```

```text
$ go run hello.go
Hello from Go!
```

**2. Compile, then run the binary.** `go build` produces one standalone executable with no runtime to install. This is what MPLab's executor does inside the sandbox:

```text
$ go build -o hello hello.go
$ ./hello
Hello from Go!
```

**3. A compile error.** The compiler rejects the program before anything runs. In MPLab this is a `compile_error`:

```go
// broken.go
package main

import "fmt"

func main() {
	x := 5
	fmt.Println("missing quote)
}
```

```text
$ go build broken.go
# command-line-arguments
./broken.go:7:29: newline in string
./broken.go:7:29: syntax error: unexpected newline in argument list; possibly missing comma or )
```

**4. A runtime error.** The program compiles but crashes while running. Go reports a `panic` and the program exits with code 2. In MPLab this is a `runtime_error` with `exit_code` 2:

```go
// panic.go
package main

import "fmt"

func main() {
	nums := []int{1, 2, 3}
	fmt.Println(nums[5])
}
```

```text
$ go build -o panic panic.go
$ ./panic
panic: runtime error: index out of range [5] with length 3

goroutine 1 [running]:
main.main()
	/path/to/panic.go:7 +0x17
$ echo $?
2
```

`go run panic.go` shows the same panic but exits with 1, because `go run` reports its own status. MPLab runs the built binary, so it sees the program's real exit code, 2.

### Uninstalling or upgrading

On Linux, delete `/usr/local/go` and remove it from the PATH, then repeat the steps above with the new version. Afterwards, rebuild MPLab's executor with `go build -o languages/go/executor languages/go/executor.go`.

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
