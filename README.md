# agent-skills
Public downloads for Struct agent skills.

## Python environment checker

[`python/struct-python-check.py`](python/struct-python-check.py) checks a Python environment for
mismatched `struct-sdk`, `struct-sdk-native` and OpenTelemetry versions, even when
`import struct_sdk` fails. It is one standard-library file for Python 3.8 or later. It makes no
network call and prints no key, payload or file path. Run it with the application's own interpreter:

```bash
curl -fsSLo struct-python-check.py https://raw.githubusercontent.com/struct-dot-ai/agent-skills/main/python/struct-python-check.py
uv run python struct-python-check.py --help
```

Check the file's SHA-256 against the value in
[Struct's Python SDK docs](https://docs.struct.ai/observability/instrumentation/python#check-versions-when-the-sdk-fails-to-import-or-observations-stay-empty),
which also explain each verdict. Struct tests this file before publishing it here unchanged; report
problems at https://struct.ai/help.
