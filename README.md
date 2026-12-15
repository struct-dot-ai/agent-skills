# agent-skills
Public downloads for Struct agent skills.

## Python environment checker

[`python/v1/struct-python-check.py`](python/v1/struct-python-check.py) checks a Python environment for
mismatched `struct-sdk`, `struct-sdk-native` and OpenTelemetry versions, even when
`import struct_sdk` fails. It is one standard-library file for Python 3.8 or later. The checker makes
no network call and can't stop code that Python itself runs at startup, before any script. By
default its output shows only the kind of `STRUCT_INGEST_KEY`, never its value, and no payload, file
path or error text: it reports each error by its type and a category, such as `missing_name` or
`native_load_failed`. It does show installed package names and versions as their metadata records
them (local labels included) and the service name and environment, so review the whole output before
you share it. Add `--include-error-text` to see the error text on your own machine; it may contain
file paths, names or keys. Run it with the application's own interpreter:

```bash
curl -fsSLo struct-python-check.py https://raw.githubusercontent.com/struct-dot-ai/agent-skills/main/python/v1/struct-python-check.py
echo "9ed4e736ddbd5bdd2091273439404edb9609dc8579daa7949f49306a112c1a5b  struct-python-check.py" | sha256sum -c - && OTEL_PYTHON_DISTRO=none OTEL_PYTHON_CONFIGURATOR=none uv run python struct-python-check.py
```

On macOS, use `shasum -a 256 -c -` in place of `sha256sum -c -`. Instead of `uv run python`, use the interpreter the application runs with: `poetry run python`, `.venv/bin/python`, or `python` inside the container. Because of `&&`, the checker runs only if the checksum matches. The two `OTEL_PYTHON_*=none` settings keep OpenTelemetry's `auto_instrumentation` hook from starting an SDK, whether Python loads it through `PYTHONPATH` (as the OpenTelemetry Operator sets it) or through a startup hook installed in site-packages. Python runs startup hooks before any script.

Compare the checksum with the value in
[Struct's Python SDK docs](https://docs.struct.ai/observability/instrumentation/python#check-versions-when-the-sdk-fails-to-import-or-observations-stay-empty),
which also explain each verdict and the options (`--reported`, `--service-telemetry`, `--json`,
`--metadata-only`, `--include-error-text`; `--help` lists them). The exit status is 0 only when the environment is ready.

Struct tests this file before publishing it here unchanged; report problems at
https://struct.ai/help.
