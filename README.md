# agent-skills
Public downloads for Struct agent skills.

## Python environment checker

[`python/v1/struct-python-check.py`](python/v1/struct-python-check.py) checks a Python environment for
mismatched `struct-sdk`, `struct-sdk-native` and OpenTelemetry versions, even when
`import struct_sdk` fails. It is one standard-library file for Python 3.8 or later. The checker makes
no network call and prints no key, payload or file path; it can't stop code that Python itself
runs at startup, before any script. Run it with the application's own interpreter:

```bash
curl -fsSLo struct-python-check.py https://raw.githubusercontent.com/struct-dot-ai/agent-skills/main/python/v1/struct-python-check.py
echo "4436815fca779311ea0c33a250bc299f196f87420371b1a07e777959ec4640e2  struct-python-check.py" | sha256sum -c - && OTEL_PYTHON_DISTRO=none OTEL_PYTHON_CONFIGURATOR=none uv run python struct-python-check.py
```

On macOS, use `shasum -a 256 -c -` in place of `sha256sum -c -`. Instead of `uv run python`, use the interpreter the application runs with: `poetry run python`, `.venv/bin/python`, or `python` inside the container. Because of `&&`, the checker runs only if the checksum matches. The two `OTEL_PYTHON_*=none` settings keep OpenTelemetry's `auto_instrumentation` hook from starting an SDK, whether Python loads it through `PYTHONPATH` (as the OpenTelemetry Operator sets it) or through a startup hook installed in site-packages. Python runs startup hooks before any script.

Compare the checksum with the value in
[Struct's Python SDK docs](https://docs.struct.ai/observability/instrumentation/python#check-versions-when-the-sdk-fails-to-import-or-observations-stay-empty),
which also explain each verdict and the options (`--reported`, `--service-telemetry`, `--json`,
`--metadata-only`; `--help` lists them). The exit status is 0 only when the environment is ready.

Struct tests this file before publishing it here unchanged; report problems at
https://struct.ai/help.
