#!/usr/bin/env python3
"""Check a Python environment for Struct SDK, native runtime and OpenTelemetry mismatches.

Run it with the application's own interpreter, for example `uv run python struct-python-check.py`
or `python struct-python-check.py` inside the container. It reads installed package metadata, which
works even when `import struct_sdk` fails, and tries that import and the native capability report
in a short-lived child process so the original error is kept. It makes no network call, never
calls `struct.init()`, and prints no key, payload or file path.

Exit status: 0 when the verdict is `ready`, 1 when it names a problem or can't decide, 2 for a usage
error. Only the Python standard library is used, and Python 3.8 or later runs it.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import sysconfig
import tempfile
from importlib import metadata
from typing import Any, Dict, List, Optional, Tuple

CHECKER_VERSION = "1"
# The newest struct-sdk / struct-sdk-native pair this checker was verified against.
VERIFIED_SDK = "0.5.32"
VERIFIED_NATIVE = "0.2.3"
# struct-sdk releases before this one fail to import with opentelemetry-sdk 1.46.0 or later.
OTEL_IMPORT_FIX = "0.5.29"
OTEL_IMPORT_BREAK = "1.46.0"
# struct-sdk-native releases before this one refuse current Observation definitions with
# invalid_plan; struct-sdk 0.5.25 and older install them.
PLAN_NATIVE = "0.2.0"

PACKAGES = (
    "struct-sdk",
    "struct-sdk-native",
    "opentelemetry-api",
    "opentelemetry-sdk",
    "opentelemetry-exporter-otlp-proto-http",
    "opentelemetry-instrumentation-logging",
)
REPORTED = ("invalid_plan", "configuration_forbidden", "client_not_approved", "no_data_yet")
VERDICTS = (
    "ready", "sdk_missing", "import_incompatible", "native_unavailable", "plan_incompatible",
    "permission_denied", "no_matching_process", "absent_traffic", "undetermined",
)
PROBE_TIMEOUT_SECONDS = 60
_MARK = "STRUCT-PYTHON-CHECK:"

_PROBE = r'''
import json, sys
out = {}
try:
    from struct_sdk_native import capability_report
    r = capability_report()
    out["capture"] = {"available": bool(r.available), "reason": r.reason,
                      "native_version": r.native_version}
except BaseException as e:
    out["capture"] = {"error": "%s: %s" % (type(e).__name__, e)}
try:
    import struct_sdk  # noqa: F401
    out["sdk_import"] = {"ok": True}
except BaseException as e:
    out["sdk_import"] = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
sys.stdout.write("\nSTRUCT-PYTHON-CHECK:" + json.dumps(out) + "\n")
'''

_PATH = re.compile(r"""(?:[A-Za-z]:)?(?:[\\/][^\s'"()<>,;]+)+""")
_SECRET = re.compile(r"\b(?:pk|sk)-[A-Za-z0-9._~+/=-]{6,}")


def clean(text: str, limit: int = 300) -> str:
    """An error message without file paths or anything shaped like a Struct key."""
    text = _SECRET.sub("<redacted>", _PATH.sub("<path>", " ".join(text.split())))
    return text if len(text) <= limit else text[: limit - 3] + "..."


# --- Versions -------------------------------------------------------------------------------

_VERSION = re.compile(
    r"^v?(\d+(?:\.\d+)*)(?:[-_.]?(a|b|rc|alpha|beta|c)[-_.]?(\d*))?"
    r"(?:[-_.]?(?:post|rev|r)[-_.]?(\d*))?(?:[-_.]?dev[-_.]?(\d*))?(?:\+.*)?$",
    re.IGNORECASE,
)
_PRE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "rc": 2}


def version_key(text: Optional[str]) -> Optional[Tuple[Any, ...]]:
    """A sortable PEP 440 key for ordinary versions, or None for one this checker can't read."""
    match = _VERSION.match((text or "").strip())
    if match is None:
        return None
    release, pre, pre_n, post, dev = match.groups()
    parts = [int(part) for part in release.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    if pre is not None:
        pre_key: Tuple[int, int] = (_PRE[pre.lower()], int(pre_n or 0))
    elif dev is not None and post is None:
        pre_key = (-1, 0)
    else:
        pre_key = (3, 0)
    post_key = -1 if post is None else int(post or 0)
    dev_key = float("inf") if dev is None else int(dev or 0)
    return (tuple(parts), pre_key, post_key, dev_key)


def older(version: Optional[str], than: str) -> Optional[bool]:
    mine, theirs = version_key(version), version_key(than)
    return None if mine is None or theirs is None else mine < theirs


def satisfies(version: str, specifier: str) -> Optional[bool]:
    """Whether a version meets a comma-separated specifier, or None when either can't be read."""
    for clause in filter(None, (part.strip() for part in specifier.split(","))):
        match = re.match(r"^(~=|==|!=|<=|>=|<|>|===)\s*(\S+)$", clause)
        if match is None:
            return None
        op, bound = match.groups()
        if op == "===":
            if version != bound:
                return False
            continue
        if bound.endswith(".*") and op in ("==", "!="):
            prefix = bound[:-2].split(".")
            same = version.split(".")[: len(prefix)] == prefix
            if same != (op == "=="):
                return False
            continue
        mine, theirs = version_key(version), version_key(bound)
        if mine is None or theirs is None:
            return None
        if op == "~=":
            prefix = bound.split(".")[:-1]
            upper = version_key(".".join(prefix[:-1] + [str(int(prefix[-1]) + 1)])) if prefix and prefix[-1].isdigit() else None
            ok = mine >= theirs and upper is not None and mine < upper
        else:
            ok = {
                "==": mine == theirs, "!=": mine != theirs, "<": mine < theirs,
                "<=": mine <= theirs, ">": mine > theirs, ">=": mine >= theirs,
            }[op]
        if not ok:
            return False
    return True


def parse_requirement(text: str) -> Optional[Tuple[str, str]]:
    """(name, specifier) for an unconditional requirement; None for one with a marker or extra."""
    if ";" in text:
        return None
    match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*\(?([^)]*)\)?\s*$", text)
    if match is None:
        return None
    return normalize(match.group(1)), match.group(2).replace(" ", "")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# --- Facts ----------------------------------------------------------------------------------


def _installed(name: str) -> Optional[str]:
    try:
        return metadata.version(name)
    except Exception:
        return None


def _wheel_tags(name: str) -> List[str]:
    try:
        text = metadata.distribution(name).read_text("WHEEL") or ""
    except Exception:
        return []
    return [line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("Tag:")]


def _requires(name: str) -> List[str]:
    try:
        return list(metadata.requires(name) or [])
    except Exception:
        return []


def _libc() -> Optional[str]:
    try:
        lib, ver = platform.libc_ver()
    except Exception:
        return None
    return "%s %s" % (lib, ver) if lib else None


def _key_kind(environ: Dict[str, str]) -> str:
    key = environ.get("STRUCT_INGEST_KEY", "").strip()
    if not key:
        return "not_set"
    if key.startswith("pk-v2."):
        return "signed_ingest"
    if key.startswith("pk-"):
        return "telemetry_only_ingest"
    if key.startswith("sk-"):
        return "api_key"
    return "unrecognized"


def _service(environ: Dict[str, str]) -> Dict[str, Optional[str]]:
    attributes: Dict[str, str] = {}
    for item in environ.get("OTEL_RESOURCE_ATTRIBUTES", "").split(","):
        name, sep, value = item.partition("=")
        if sep:
            attributes[name.strip()] = value.strip()
    return {
        "name": environ.get("OTEL_SERVICE_NAME") or attributes.get("service.name") or None,
        "environment": attributes.get("deployment.environment.name")
        or attributes.get("deployment.environment")
        or None,
    }


def _manager(directory: str) -> str:
    for marker, name in (
        ("uv.lock", "uv"), ("poetry.lock", "poetry"), ("Pipfile.lock", "pipenv"),
        ("Pipfile", "pipenv"), ("pdm.lock", "pdm"),
    ):
        if os.path.exists(os.path.join(directory, marker)):
            return name
    return "pip"


def probe() -> Dict[str, Any]:
    """Import the SDK and read the native capability report in a child process."""
    try:
        with tempfile.TemporaryDirectory() as cwd:
            done = subprocess.run(
                [sys.executable, "-c", _PROBE], cwd=cwd, capture_output=True, text=True,
                timeout=PROBE_TIMEOUT_SECONDS, stdin=subprocess.DEVNULL,
            )
    except subprocess.TimeoutExpired:
        return {"ran": False, "error": "timed out after %d s" % PROBE_TIMEOUT_SECONDS}
    except Exception as error:
        return {"ran": False, "error": clean("%s: %s" % (type(error).__name__, error))}
    for line in reversed(done.stdout.splitlines()):
        if line.startswith(_MARK):
            try:
                found = json.loads(line[len(_MARK):])
            except ValueError:
                break
            for part in found.values():
                if isinstance(part, dict) and part.get("error"):
                    part["error"] = clean(part["error"])
            found["ran"] = True
            return found
    tail = (done.stderr.strip().splitlines() or ["exit status %d" % done.returncode])[-1]
    return {"ran": False, "error": clean(tail)}


def collect(run_probe: bool = True, environ: Optional[Dict[str, str]] = None,
            directory: Optional[str] = None) -> Dict[str, Any]:
    environ = dict(os.environ if environ is None else environ)
    free_threaded = bool(sysconfig.get_config_var("Py_GIL_DISABLED"))
    return {
        "python": {
            "implementation": sys.implementation.name,
            "version": platform.python_version(),
            "cache_tag": sys.implementation.cache_tag,
            "soabi": sysconfig.get_config_var("SOABI"),
            "free_threaded": free_threaded,
            "platform": sys.platform,
            "machine": platform.machine(),
            "libc": _libc(),
        },
        "packages": {name: _installed(name) for name in PACKAGES},
        "sdk_requires": [r for r in _requires("struct-sdk") if parse_requirement(r)],
        "native_wheel_tags": _wheel_tags("struct-sdk-native"),
        "probe": probe() if run_probe else {"ran": False, "error": "skipped (--metadata-only)"},
        "key": _key_kind(environ),
        "service": _service(environ),
        "manager": _manager(directory or os.getcwd()),
    }


# --- Diagnosis ------------------------------------------------------------------------------


def capture_supported(python: Dict[str, Any]) -> Tuple[bool, str]:
    """Whether current native builds can capture here, and why not; mirrors capability_report()."""
    version = tuple(int(part) for part in re.findall(r"\d+", python.get("version") or "")[:3])
    if python.get("implementation") != "cpython":
        return False, "Observations need CPython; this is %s" % python.get("implementation")
    if version[:2] not in ((3, 12), (3, 13), (3, 14)):
        return False, "Observations need CPython 3.12, 3.13 or 3.14.5+; this is %s" % python.get("version")
    if version[:2] == (3, 14) and version < (3, 14, 5):
        return False, "Observations need CPython 3.14.5 or later on 3.14; this is %s" % python.get("version")
    if python.get("free_threaded"):
        return False, "Observations need a CPython build with the interpreter lock; this one is free-threaded"
    pair = (python.get("platform"), python.get("machine"))
    if pair not in {("darwin", "arm64"), ("darwin", "x86_64"), ("linux", "x86_64"), ("linux", "aarch64")}:
        return False, "Observations need Linux or macOS on x86_64 or arm64; this is %s %s" % pair
    return True, ""


def upgrade_command(manager: str) -> str:
    spec = '"struct-sdk>=%s"' % VERIFIED_SDK
    return {
        "uv": "uv add %s" % spec,
        "poetry": "poetry add %s" % spec,
        "pipenv": "pipenv install %s" % spec,
        "pdm": "pdm add %s" % spec,
    }.get(manager, "python -m pip install --upgrade %s (and update your requirements file)" % spec)


def _upgrade(facts: Dict[str, Any]) -> str:
    return (
        "Upgrade with your dependency manager: %s, keeping struct-sdk-native unpinned so struct-sdk "
        "installs its own exact native version. Then restart every process of the service, run "
        "'struct observations verify <scope-id> --since 15m' to confirm no configuration_* condition "
        "is reported, and send one new request through the observed code."
        % upgrade_command(facts.get("manager") or "pip")
    )


def _result(verdict: str, certainty: str, reason: Optional[str], why: str, recovery: str) -> Dict[str, Any]:
    assert verdict in VERDICTS and certainty in ("confirmed", "likely", "possible")
    return {"verdict": verdict, "certainty": certainty, "reason": reason, "why": why, "recovery": recovery}


def diagnose(facts: Dict[str, Any], reported: Optional[str] = None,
             service_telemetry: Optional[str] = None) -> Dict[str, Any]:
    packages = facts.get("packages") or {}
    sdk, native = packages.get("struct-sdk"), packages.get("struct-sdk-native")
    otel_sdk = packages.get("opentelemetry-sdk")
    probe_facts = facts.get("probe") or {}
    sdk_import = probe_facts.get("sdk_import") or {}
    import_error = sdk_import.get("error") if sdk_import.get("ok") is False else None
    behind = sdk is not None and older(sdk, VERIFIED_SDK) is True

    if sdk is None:
        return _result(
            "sdk_missing", "confirmed", None,
            "struct-sdk is not installed for this interpreter. Run the checker with the same Python the service uses.",
            _upgrade(facts),
        )

    # 1. Import incompatibility: a known-broken OpenTelemetry pairing, or an unmet requirement.
    if otel_sdk and older(sdk, OTEL_IMPORT_FIX) is True and older(otel_sdk, OTEL_IMPORT_BREAK) is False:
        return _result(
            "import_incompatible", "confirmed" if import_error else "likely", import_error,
            "struct-sdk %s can't import with opentelemetry-sdk %s: releases before %s fail with "
            "OpenTelemetry %s or later, which %s fixed." % (sdk, otel_sdk, OTEL_IMPORT_FIX, OTEL_IMPORT_BREAK, OTEL_IMPORT_FIX),
            _upgrade(facts),
        )
    unmet = []
    for requirement in facts.get("sdk_requires") or []:
        parsed = parse_requirement(requirement)
        if parsed is None:
            continue
        name, specifier = parsed
        installed = packages.get(name)
        if name not in packages or not specifier:
            continue
        if installed is None or satisfies(installed, specifier) is False:
            unmet.append("%s %s (installed: %s)" % (name, specifier, installed or "missing"))
    if unmet:
        return _result(
            "import_incompatible", "confirmed" if import_error else "likely", import_error,
            "struct-sdk %s requires %s. The packages were installed out of step, for example with "
            "--no-deps or a separate pin." % (sdk, "; ".join(unmet)),
            _upgrade(facts) if behind else
            "Reinstall with your dependency manager so it resolves struct-sdk's own requirements: %s, "
            "removing any separate struct-sdk-native or OpenTelemetry pin that conflicts. Then restart the service."
            % upgrade_command(facts.get("manager") or "pip"),
        )
    if import_error:
        return _result(
            "import_incompatible", "confirmed", import_error,
            "import struct_sdk fails with this error. The installed versions match what struct-sdk "
            "requires, so the checker can't name the cause.",
            _upgrade(facts) if behind else
            "Reinstall struct-sdk in a clean environment with your dependency manager. If the same "
            "error remains, report it to Struct with this checker's --json output.",
        )

    # 2. Native capture runtime unavailable.
    supported, unsupported_why = capture_supported(facts.get("python") or {})
    capture = probe_facts.get("capture") or {}
    tags = facts.get("native_wheel_tags") or []
    fallback = bool(tags) and all(tag.endswith("-none-any") for tag in tags)
    if not supported:
        return _result(
            "native_unavailable", "confirmed", capture.get("reason") or "unsupported_platform",
            unsupported_why + ". Telemetry still works on this interpreter; only Observations are unavailable.",
            "To capture Observations, run the service on CPython 3.12, 3.13 or 3.14.5+ (with the "
            "interpreter lock) on Linux or macOS, x86_64 or arm64, then reinstall its dependencies there.",
        )
    if native is None or capture.get("available") is False or (fallback and not capture):
        reason = capture.get("reason") or ("native_module_missing" if native and fallback else None)
        if native is None:
            why = "struct-sdk-native is not installed."
        elif fallback or reason == "native_module_missing":
            why = ("struct-sdk-native %s is the fallback wheel (py3-none-any), which has no compiled "
                   "module. struct-sdk-native %s has compiled wheels for this interpreter only if "
                   "the installer could pick one: glibc 2.28+ or musl 1.2+ on Linux, macOS 11+."
                   % (native, native))
        else:
            why = "struct-sdk-native %s is installed but its compiled module did not load (%s)." % (native, reason)
        return _result(
            "native_unavailable", "confirmed" if capture else "likely", reason, why,
            _upgrade(facts) if behind else
            "Reinstall struct-sdk-native from this platform's wheel with your dependency manager (for "
            "uv: uv sync --reinstall-package struct-sdk-native; for pip: python -m pip install "
            "--force-reinstall --no-deps --only-binary=:all: \"struct-sdk-native==%s\"), building on the "
            "same OS, architecture and Python as production. Then restart the service." % native,
        )
    if capture.get("error"):
        return _result(
            "native_unavailable", "possible", capture.get("error"),
            "The native capability report could not be read.",
            _upgrade(facts) if behind else "Reinstall struct-sdk with your dependency manager and restart the service.",
        )

    # 3. Codes reported by Struct for a running process.
    key = facts.get("key")
    if reported == "client_not_approved":
        return _result(
            "permission_denied", "confirmed", reported,
            "Struct refused this SDK version for Observations. This is a version check, not a key permission; "
            "no access grant changes it.",
            _upgrade(facts) if behind else
            "Report it to Struct with this checker's --json output; struct-sdk %s should be approved." % sdk,
        )
    if key == "telemetry_only_ingest" and reported in (None, "no_data_yet", "configuration_forbidden"):
        return _result(
            "permission_denied", "confirmed", reported or "ingest_only_key",
            "STRUCT_INGEST_KEY is an ingest key made before signing: it sends telemetry but never reads "
            "Observation configuration, so the SDK does not ask for it.",
            "Create an SDK key for this service: 'struct keys api create --preset sdk --grant "
            "<service>:<environment>', store it as STRUCT_INGEST_KEY, then restart the service.",
        )
    if reported == "configuration_forbidden":
        return _result(
            "permission_denied", "confirmed", reported,
            "Struct answered 403 when this key asked for Observation configuration: it may send telemetry "
            "but may not read this exact service and environment.",
            "In Settings → API Keys, add this service and environment as a selected pair on the key the "
            "service uses (or create one with 'struct keys api create --preset sdk --grant <service>:<environment>'). "
            "Don't switch to an every-service key. Then restart the service.",
        )
    old_plans = native is not None and older(native, PLAN_NATIVE) is True
    if reported == "invalid_plan" or (old_plans and reported is None):
        if old_plans:
            return _result(
                "plan_incompatible", "likely", reported,
                "struct-sdk-native %s refuses current Observation definitions with invalid_plan; "
                "struct-sdk-native %s and later read them. Telemetry is unaffected." % (native, PLAN_NATIVE),
                _upgrade(facts) + " If invalid_plan remains on the upgraded pair, report the Observation ID and code to Struct.",
            )
        if behind:
            return _result(
                "plan_incompatible", "possible", reported,
                "Native code refused the Observation's plan. struct-sdk %s / struct-sdk-native %s is older "
                "than the newest verified pair (%s / %s), which may explain it, but this is not confirmed."
                % (sdk, native, VERIFIED_SDK, VERIFIED_NATIVE),
                _upgrade(facts) + " If invalid_plan remains on the upgraded pair, report the Observation ID and code to Struct.",
            )
        return _result(
            "plan_incompatible", "likely", reported,
            "Native code refused the Observation's plan on a current package pair, so the installed "
            "versions don't explain it.",
            "Report the Observation ID, the invalid_plan code and this checker's --json output to Struct. "
            "Don't change package versions or key grants for it.",
        )
    if reported == "no_data_yet":
        service = facts.get("service") or {}
        identity = "service.name=%s, deployment.environment.name=%s" % (
            service.get("name") or "(set in code)", service.get("environment") or "(set in code)")
        if service_telemetry == "absent":
            return _result(
                "no_matching_process", "likely", reported,
                "No telemetry arrived from the scope's service and environment, so no running process "
                "matches it. From this shell's settings the process reports %s." % identity,
                "Make the service report the scope's exact service name and environment, restart it, "
                "and check 'struct telemetry services --since 15m' lists it.",
            )
        if service_telemetry == "seen":
            return _result(
                "absent_traffic", "likely", reported,
                "The service sends telemetry, so a process matches, but the observed code has not run "
                "since that process fetched the configuration.",
                "Send one new request that runs the observed function, then re-run "
                "'struct observations verify <scope-id> --since 15m'.",
            )
        return _result(
            "undetermined", "possible", reported,
            "no_data_yet means either no process matches the scope or the observed code has not run.",
            "Run 'struct telemetry services --since 1h --json'. Re-run this checker with "
            "--service-telemetry seen if the scope's service is listed, or absent if it isn't.",
        )

    if behind:
        return _result(
            "ready", "likely", reported,
            "The packages import and capture is available, but struct-sdk %s is older than the newest "
            "verified pair (%s / %s)." % (sdk, VERIFIED_SDK, VERIFIED_NATIVE),
            _upgrade(facts),
        )
    return _result(
        "ready", "confirmed" if probe_facts.get("ran") else "likely", reported,
        "struct-sdk %s, struct-sdk-native %s and OpenTelemetry %s are a matched set and capture is available."
        % (sdk, native, otel_sdk or "(not installed)"),
        "Restart the service if it predates this install, confirm with 'struct observations verify "
        "<scope-id> --since 15m' that no configuration_* condition is reported, and send one new "
        "request through the observed code.",
    )


# --- Output ---------------------------------------------------------------------------------


def report(facts: Dict[str, Any], diagnosis: Dict[str, Any]) -> Dict[str, Any]:
    return {"checker_version": CHECKER_VERSION, **diagnosis, "facts": facts}


def text(result: Dict[str, Any]) -> str:
    facts = result["facts"]
    python, packages = facts["python"], facts["packages"]
    probe_facts = facts.get("probe") or {}
    capture = probe_facts.get("capture") or {}
    tags = facts.get("native_wheel_tags") or []
    build = "fallback wheel (no compiled module)" if tags and all(t.endswith("-none-any") for t in tags) else (
        "compiled wheel %s" % tags[0] if tags else "wheel tag unknown")
    if capture.get("available") is not None:
        capture_text = "available" if capture["available"] else "unavailable (%s)" % capture.get("reason")
    else:
        capture_text = "not checked (%s)" % (capture.get("error") or probe_facts.get("error") or "no report")
    sdk_import = probe_facts.get("sdk_import") or {}
    import_text = {True: "ok", False: "failed"}.get(sdk_import.get("ok"), "not checked")
    native_requirement = next(
        (r.split("struct-sdk-native", 1)[1] for r in facts.get("sdk_requires") or [] if r.startswith("struct-sdk-native")),
        None,
    )
    lines = [
        "Struct Python check %s (verified pair: struct-sdk %s with struct-sdk-native %s)"
        % (result["checker_version"], VERIFIED_SDK, VERIFIED_NATIVE),
        "",
        "Verdict:   %s (%s)" % (result["verdict"], result["certainty"]),
    ]
    if result.get("reason"):
        lines.append("Reason:    %s" % result["reason"])
    lines += [
        "Why:       %s" % result["why"],
        "Next step: %s" % result["recovery"],
        "",
        "Python:        %s %s, %s, %s %s%s%s" % (
            python["implementation"], python["version"], python.get("soabi") or python.get("cache_tag"),
            python["platform"], python["machine"], ", %s" % python["libc"] if python.get("libc") else "",
            ", free-threaded" if python.get("free_threaded") else ""),
        "struct-sdk:    %s (requires struct-sdk-native %s); import %s" % (
            packages.get("struct-sdk") or "not installed", native_requirement or "-", import_text),
        "native:        %s, %s; capture %s" % (
            "struct-sdk-native %s" % packages["struct-sdk-native"] if packages.get("struct-sdk-native") else "struct-sdk-native not installed",
            build, capture_text),
        "OpenTelemetry: " + ", ".join(
            "%s %s" % (name.replace("opentelemetry-", ""), packages.get(name) or "-")
            for name in PACKAGES if name.startswith("opentelemetry-")),
        "Key:           STRUCT_INGEST_KEY %s" % {
            "not_set": "not set in this shell", "signed_ingest": "is a signed ingest key",
            "telemetry_only_ingest": "is a telemetry-only ingest key", "api_key": "is an API key",
            "unrecognized": "has an unrecognized format"}.get(facts.get("key"), "unknown"),
    ]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="struct-python-check.py",
        description="Check this Python environment for Struct SDK, native runtime and OpenTelemetry mismatches.",
    )
    parser.add_argument("--reported", choices=REPORTED,
                        help="a code Struct reported for this service, e.g. from 'struct observations verify'")
    parser.add_argument("--service-telemetry", choices=("seen", "absent"),
                        help="with --reported no_data_yet: whether 'struct telemetry services' lists the scope's service")
    parser.add_argument("--metadata-only", action="store_true",
                        help="read package metadata only; don't import struct_sdk in a child process")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    args = parser.parse_args(argv)
    facts = collect(run_probe=not args.metadata_only)
    result = report(facts, diagnose(facts, args.reported, args.service_telemetry))
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else text(result))
    return 0 if result["verdict"] == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
