import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from llm_balance.plan_checker import PlanChecker
from llm_balance.platform_handlers.sub2api import Sub2APIHandler
from llm_balance.platform_configs import ConfigManager


class Sub2APIPlanTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.home = Path(self.tempdir.name)
        config_dir = self.home / ".llm_balance"
        config_dir.mkdir()
        self.global_config = config_dir / "config.yaml"
        self.global_config.write_text("platforms:\n  sub2api:\n    enabled: true\n", encoding="utf-8")
        (config_dir / "sub2api_config.yaml").write_text(
            "api_url: https://sub2api.example\n"
            "token: secret\n"
            "account_ids: [2, 6]\n",
            encoding="utf-8",
        )
        self.home_patch = patch("llm_balance.platform_handlers.sub2api.Path.home", return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)
        self.handler = Sub2APIHandler(ConfigManager(str(self.global_config)).get_platform("sub2api"))
        self.accounts = [
            {
                "id": 2,
                "name": "20xpro",
                "platform": "openai",
                "credentials": {"access_token": "must-not-leak"},
                "extra": {
                    "email": "must-not-leak@example.com",
                    "codex_5h_used_percent": 12,
                    "codex_5h_reset_at": "2026-08-24T15:24:41+08:00",
                    "codex_7d_used_percent": 34,
                    "codex_7d_reset_at": "2026-08-31T08:58:25+08:00",
                },
            },
            {
                "id": 6,
                "name": "max",
                "platform": "anthropic",
                "session_window_end": "2026-08-24T17:30:00+08:00",
                "extra": {
                    "email_address": "must-not-leak@example.com",
                    "session_window_utilization": 0.29,
                    "passive_usage_7d_utilization": 0.56,
                    "passive_usage_7d_reset": 1788148800,
                },
            },
        ]

    def _responses(self):
        responses = []
        for account in self.accounts:
            response = Mock()
            response.json.return_value = {"code": 0, "message": "success", "data": account}
            responses.append(response)
        return responses

    @patch("llm_balance.platform_handlers.sub2api.requests.get")
    def test_returns_gpt_weekly_and_claude_five_and_seven_day_plans(self, get):
        responses = self._responses()
        get.side_effect = responses

        plans = self.handler.get_coding_plans()

        self.assertEqual([plan.platform for plan in plans], ["Sub2API · 20xpro (GPT)", "Sub2API · max (Claude)"])
        self.assertEqual(
            [[(quota.level, quota.percent) for quota in plan.quotas] for plan in plans],
            [
                [("seven_days", 34.0)],
                [("five_hours", 29.0), ("seven_days", 56.0)],
            ],
        )
        self.assertNotIn("credentials", plans[0].raw_data)
        self.assertNotIn("email", plans[0].raw_data["extra"])
        self.assertNotIn("email_address", plans[1].raw_data["extra"])
        self.assertNotIn("codex_5h_used_percent", plans[0].raw_data["extra"])
        self.assertNotIn("codex_5h_reset_at", plans[0].raw_data["extra"])
        expected_headers = {"Accept": "application/json", "x-api-key": "secret"}
        self.assertEqual(
            get.call_args_list,
            [
                call("https://sub2api.example/api/v1/admin/accounts/2", headers=expected_headers, timeout=20),
                call("https://sub2api.example/api/v1/admin/accounts/6", headers=expected_headers, timeout=20),
            ],
        )
        for response in responses:
            response.raise_for_status.assert_called_once_with()

    def test_loads_details_only_from_sub2api_config(self):
        config = ConfigManager(str(self.global_config)).get_platform("sub2api")
        self.assertFalse(config.api_url)
        self.assertIsNone(config.token)

        self.assertEqual(self.handler.sub2api_config["account_ids"], [2, 6])

    def test_requires_separate_config_file(self):
        (self.home / ".llm_balance" / "sub2api_config.yaml").unlink()

        with self.assertRaisesRegex(ValueError, "sub2api_config.yaml"):
            Sub2APIHandler(ConfigManager(str(self.global_config)).get_platform("sub2api"))

    @patch("llm_balance.platform_handlers.sub2api.requests.get")
    def test_rejects_missing_claude_five_hour_usage(self, get):
        del self.accounts[1]["extra"]["session_window_utilization"]
        get.side_effect = self._responses()

        with self.assertRaisesRegex(ValueError, "Claude 5-hour utilization"):
            self.handler.get_coding_plans()

    @patch("llm_balance.platform_handlers.sub2api.requests.get")
    def test_plan_checker_expands_accounts_into_separate_plans(self, get):
        get.side_effect = self._responses()
        config_file = self.home / ".llm_balance" / "config.yaml"
        config_file.write_text("platforms:\n  sub2api:\n    enabled: true\n", encoding="utf-8")

        plans = PlanChecker(str(config_file)).check_platform_plans("sub2api")

        self.assertEqual([plan["platform"] for plan in plans], ["Sub2API · 20xpro (GPT)", "Sub2API · max (Claude)"])

    def test_table_uses_window_labels(self):
        rendered = PlanChecker().format_plans(
            [
                {
                    "platform": "Sub2API · max (Claude)",
                    "status": "Running",
                    "quotas": [
                        {"level": "five_hours", "percent": 29.0, "reset_timestamp": -1, "reset_time": None},
                        {"level": "seven_days", "percent": 56.0, "reset_timestamp": -1, "reset_time": None},
                    ],
                }
            ]
        )

        self.assertIn("5 hours", rendered)
        self.assertIn("7 days", rendered)
        self.assertIn("Sub2API · max (Claude)", rendered)


if __name__ == "__main__":
    unittest.main()
