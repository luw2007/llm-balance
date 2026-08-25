import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from llm_balance.plan_checker import PlanChecker
from llm_balance.platform_handlers.zhipu import ZhipuHandler


class ZhipuPlanTest(unittest.TestCase):
    def setUp(self):
        config = SimpleNamespace(
            api_url="https://bigmodel.cn/api/biz/customer/accountSet",
            method="GET",
            headers={},
            params={},
            data={},
            cookie_domain=".bigmodel.cn",
        )
        self.handler = ZhipuHandler(config)
        self.response = {
            "success": True,
            "code": 200,
            "msg": "Operation successful",
            "data": {
                "level": "pro",
                "limits": [
                    {
                        "type": "TIME_LIMIT",
                        "unit": 5,
                        "percentage": 0,
                        "currentValue": 0,
                        "nextResetTime": 1788489251998,
                    },
                    {
                        "type": "TOKENS_LIMIT",
                        "unit": 3,
                        "percentage": 1,
                        "nextResetTime": 1787637362246,
                    },
                    {
                        "type": "TOKENS_LIMIT",
                        "unit": 6,
                        "percentage": 24,
                        "nextResetTime": 1787970851998,
                    },
                ],
            },
        }

    @patch.dict("os.environ", {"ZHIPU_API_KEY": "coding-token"}, clear=True)
    def test_maps_real_quota_response_to_plan_windows(self):
        self.handler._make_request = Mock(return_value=self.response)
        self.handler._get_cookies = Mock()

        plan = self.handler.get_coding_plan()

        self.assertEqual(plan.platform, "Zhipu AI · Pro")
        self.assertEqual(
            [(quota.level, quota.percent) for quota in plan.quotas],
            [("five_hours", 1.0), ("seven_days", 24.0), ("mcp_monthly", 0.0)],
        )
        self.assertEqual(
            [quota.reset_timestamp for quota in plan.quotas],
            [1787637362, 1787970851, 1788489251],
        )
        self.assertTrue(all(quota.reset_time for quota in plan.quotas))
        self.assertEqual(plan.raw_data, self.response)
        self.handler._make_request.assert_called_once_with(
            url="https://open.bigmodel.cn/api/monitor/usage/quota/limit",
            method="GET",
            headers={
                "Authorization": "coding-token",
                "Content-Type": "application/json",
                "Accept-Language": "en-US,en",
            },
        )
        self.handler._get_cookies.assert_not_called()

    @patch.dict("os.environ", {"ZHIPU_API_KEY": "coding-token"}, clear=True)
    def test_ignores_unknown_limits_instead_of_mislabeling_them(self):
        self.response["data"]["limits"].append(
            {"type": "TOKENS_LIMIT", "unit": 99, "percentage": 88}
        )
        self.handler._make_request = Mock(return_value=self.response)

        plan = self.handler.get_coding_plan()

        self.assertEqual(
            [quota.level for quota in plan.quotas],
            ["five_hours", "seven_days", "mcp_monthly"],
        )

    @patch.dict("os.environ", {"ZHIPU_API_KEY": "coding-token"}, clear=True)
    def test_rejects_business_error_response(self):
        self.handler._make_request = Mock(
            return_value={"success": False, "code": 200, "msg": "plan unavailable"}
        )

        with self.assertRaisesRegex(ValueError, "plan unavailable"):
            self.handler.get_coding_plan()

    def test_plan_table_labels_zhipu_windows(self):
        rendered = PlanChecker().format_plans(
            [
                {
                    "platform": "Zhipu AI · Pro",
                    "status": "Running",
                    "quotas": [
                        {"level": "five_hours", "percent": 1.0, "reset_time": None},
                        {"level": "seven_days", "percent": 24.0, "reset_time": None},
                        {"level": "mcp_monthly", "percent": 0.0, "reset_time": None},
                    ],
                }
            ]
        )

        self.assertIn("5 hours", rendered)
        self.assertIn("7 days", rendered)
        self.assertIn("MCP month", rendered)


if __name__ == "__main__":
    unittest.main()
