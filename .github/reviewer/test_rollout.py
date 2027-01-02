import unittest

from rollout import current_approval, missing_requirements


class Rollout(unittest.TestCase):
    def test_rules_and_new_push(self):
        review = {"commit_id": "a" * 40, "state": "APPROVED"}
        params = {
            "required_approving_review_count": 1,
            "require_code_owner_review": True,
            "required_review_thread_resolution": True,
            "dismiss_stale_reviews_on_push": False,
        }
        plugin_check = {"context": "Plugin validation", "integration_id": 15368}
        ci_check = {"context": "CI Status", "integration_id": 15368}
        rules = [
            {"type": "pull_request", "parameters": params},
            {
                "type": "required_status_checks",
                "parameters": {"required_status_checks": [plugin_check, ci_check]},
            },
        ]
        self.assertEqual(missing_requirements(rules), ["stale review dismissal"])
        self.assertTrue(current_approval(review, "a" * 40))
        params["dismiss_stale_reviews_on_push"] = True
        self.assertFalse(missing_requirements(rules))
        self.assertTrue(current_approval(review, "a" * 40))
        self.assertFalse(current_approval(review, "b" * 40))
        for state in ("COMMENTED", "DISMISSED", "CHANGES_REQUESTED"):
            self.assertFalse(
                current_approval(dict(review, state=state), "a" * 40)
            )
        ci_check["integration_id"] = 123
        self.assertEqual(missing_requirements(rules), ["GitHub Actions CI Status"])
        plugin_check["integration_id"] = 123
        self.assertEqual(
            missing_requirements(rules),
            ["GitHub Actions CI Status", "GitHub Actions Plugin validation"],
        )
        self.assertTrue(current_approval(review, "a" * 40))
        self.assertEqual(len(missing_requirements([])), 6)
