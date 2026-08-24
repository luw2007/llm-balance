import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from llm_balance.plan_checker import PlanChecker
from llm_balance.platform_handlers.sub2api import Sub2APIHandler


class Sub2APIPlanTest(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(
            api_url="https://sub2api.example",
            token="secret",
            account_ids=[2, 6],
        )
        self.handler = Sub2APIHandler(self.config)
        self.accounts = [
            {
                "id": 2,
                "name": "GPT account",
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
                "name": "Claude account",
                "platform": "anthropic",
                "extra": {
                    "email_address": "must-not-leak@example.com",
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
    def test_fetches_configured_account_ids_with_configured_token(self, get):
        responses = self._responses()
        get.side_effect = responses

        plan = self.handler.get_coding_plan()

        self.assertEqual(plan.platform, "Sub2API")
        self.assertEqual(plan.status, "Running")
        self.assertEqual(
            [(quota.level, quota.percent) for quota in plan.quotas],
            [("gpt_5h", 12.0), ("gpt_7d", 34.0), ("claude_7d", 56.0)],
        )
        self.assertEqual([account["id"] for account in plan.raw_data["accounts"]], [2, 6])
        self.assertNotIn("credentials", plan.raw_data["accounts"][0])
        self.assertNotIn("email", plan.raw_data["accounts"][0]["extra"])
        self.assertNotIn("email_address", plan.raw_data["accounts"][1]["extra"])
        expected_headers = {"Accept": "application/json", "x-api-key": "secret"}
        self.assertEqual(
            get.call_args_list,
            [
                call(
                    "https://sub2api.example/api/v1/admin/accounts/2",
                    headers=expected_headers,
                    timeout=20,
                ),
                call(
                    "https://sub2api.example/api/v1/admin/accounts/6",
                    headers=expected_headers,
                    timeout=20,
                ),
            ],
        )
        for response in responses:
            response.raise_for_status.assert_called_once_with()

    @patch("llm_balance.platform_handlers.sub2api.requests.get")
    def test_rejects_failed_account_response(self, get):
        response = Mock()
        response.json.return_value = {"code": 404, "message": "account not found", "data": None}
        get.return_value = response

        with self.assertRaisesRegex(ValueError, "Account 2 request failed: account not found"):
            self.handler.get_coding_plan()

    @patch("llm_balance.platform_handlers.sub2api.requests.get")
    def test_rejects_missing_usage_values(self, get):
        del self.accounts[0]["extra"]["codex_5h_used_percent"]
        get.side_effect = self._responses()

        with self.assertRaisesRegex(ValueError, "GPT 5-hour used percent"):
            self.handler.get_coding_plan()

    def test_requires_http_configuration(self):
        handler = Sub2APIHandler(SimpleNamespace(api_url="", token="", account_ids=[]))

        with self.assertRaisesRegex(ValueError, "api_url"):
            handler.get_coding_plan()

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
