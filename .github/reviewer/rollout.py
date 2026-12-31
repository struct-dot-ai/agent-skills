"""Audit recommended branch protections separately from review delivery."""

import json
import re
import sys


def missing_requirements(rules):
    required = {
        "pull request review",
        "code owners",
        "conversation resolution",
        "stale review dismissal",
        "GitHub Actions Plugin validation",
        "GitHub Actions CI Status",
    }
    for rule in rules:
        params = rule.get("parameters", {})
        if rule["type"] == "pull_request":
            if params.get("required_approving_review_count", 0) >= 1:
                required.discard("pull request review")
            for key, name in (
                ("require_code_owner_review", "code owners"),
                ("required_review_thread_resolution", "conversation resolution"),
                ("dismiss_stale_reviews_on_push", "stale review dismissal"),
            ):
                if params.get(key) is True:
                    required.discard(name)
        if rule["type"] == "required_status_checks":
            checks = params.get("required_status_checks", [])
            for context, label in (
                ("Plugin validation", "GitHub Actions Plugin validation"),
                ("CI Status", "GitHub Actions CI Status"),
            ):
                if any(
                    check.get("context") == context and check.get("integration_id") == 15368
                    for check in checks
                ):
                    required.discard(label)
    return sorted(required)


def current_approval(latest_review, head):
    """Check the latest authenticated App receipt independently of merge settings."""
    return bool(
        re.fullmatch("[0-9a-f]{40}", head)
        and latest_review.get("commit_id") == head
        and latest_review.get("state") == "APPROVED"
    )


if __name__ == "__main__":
    missing = missing_requirements(json.load(sys.stdin))
    if missing:
        sys.exit("Missing recommended branch protections: " + ", ".join(missing))
    print(
        "Branch prerequisites present."
    )
