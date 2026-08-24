import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from llm_balance.plan_checker import PlanChecker
from llm_balance.platform_handlers.sub2api import Sub2APIHandler


class Sub2APIPlanTest(unittest.TestCase):
    def setUp(self):
        self.handler = Sub2APIHandler(SimpleNamespace())
        self.payload = {
            "gpt": {
                "fiveHours": {
                    "usedPercent": 12,
                    "resetsAt": "2026-08-24T07:24:41.000Z",
                    "resets": "0d0h",
                },
                "sevenDays": {
                    "usedPercent": 34,
                    "resetsAt": "2026-08-31T00:58:25.000Z",
                    "resets": "6d18h",
                },
            },
            "claude": {
                "sevenDays": {
                    "usedPercent": 56,
                    "resetsAt": "2026-08-31T04:00:00.000Z",
                    "resets": "6d21h",
                }
            },
        }

    @patch("llm_balance.platform_handlers.sub2api.subprocess.run")
    def test_maps_usage_script_payload_to_plan_quotas(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(self.payload), stderr=""
        )

        plan = self.handler.get_coding_plan()

        self.assertEqual(plan.platform, "Sub2API")
        self.assertEqual(plan.status, "Running")
        self.assertEqual(
            [(quota.level, quota.percent) for quota in plan.quotas],
            [("gpt_5h", 12.0), ("gpt_7d", 34.0), ("claude_7d", 56.0)],
        )
        self.assertEqual(plan.raw_data, self.payload)
        self.assertTrue(run.call_args.args[0][0].endswith("/bin/sub2api-usage"))

    @patch("llm_balance.platform_handlers.sub2api.subprocess.run")
    def test_rejects_missing_usage_values(self, run):
        payload = json.loads(json.dumps(self.payload))
        del payload["gpt"]["fiveHours"]["usedPercent"]
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(payload), stderr=""
        )

        with self.assertRaisesRegex(ValueError, "GPT 5-hour usedPercent"):
            self.handler.get_coding_plan()

    @patch("llm_balance.platform_handlers.sub2api.subprocess.run")
    def test_rejects_non_object_provider_payload(self, run):
        payload = json.loads(json.dumps(self.payload))
        payload["gpt"] = None
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(payload), stderr=""
        )

        with self.assertRaisesRegex(ValueError, "GPT and Claude objects"):
            self.handler.get_coding_plan()

    def test_table_uses_readable_quota_labels(self):
        rendered = PlanChecker().format_plans(
            [
                {
                    "platform": "Sub2API",
                    "status": "Running",
                    "quotas": [
                        {
                            "level": "gpt_5h",
                            "percent": 12.0,
                            "reset_timestamp": -1,
                            "reset_time": None,
                        },
                        {
                            "level": "claude_7d",
                            "percent": 56.0,
                            "reset_timestamp": -1,
                            "reset_time": None,
                        },
                    ],
                }
            ]
        )

        self.assertIn("GPT 5h", rendered)
        self.assertIn("Claude 7d", rendered)


if __name__ == "__main__":
    unittest.main()
