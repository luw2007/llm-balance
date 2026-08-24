"""Sub2API coding-plan usage from its admin accounts API."""

from datetime import datetime
from typing import Any, Dict, List

import requests

from .base import BasePlatformHandler, CodingPlanInfo, CodingPlanQuota, CostInfo
from ..config import PlatformConfig


class Sub2APIHandler(BasePlatformHandler):
    @classmethod
    def get_default_config(cls) -> dict:
        return {
            "display_name": "Sub2API",
            "handler_class": "Sub2APIHandler",
            "description": "Selected GPT and Claude account usage from the Sub2API admin API",
            "api_url": "",
            "method": "GET",
            "auth_type": "api_key",
            "env_var": None,
            "headers": {},
            "params": {},
            "data": {},
            "show_cost": False,
            "show_package": False,
            "token": None,
            "account_ids": [],
            "enabled": False,
        }

    def __init__(self, config: PlatformConfig, browser: str = "chrome"):
        super().__init__(browser)
        self.config = config

    def get_platform_name(self) -> str:
        return "Sub2API"

    def get_balance(self) -> CostInfo:
        raise NotImplementedError("Sub2API balance check not implemented; only plan is supported.")

    def get_coding_plan(self) -> CodingPlanInfo:
        accounts = self._get_selected_accounts()
        quotas = []
        for account in accounts:
            platform = account.get("platform")
            extra = account.get("extra")
            if not isinstance(extra, dict):
                raise ValueError(f"Account {account.get('id')} has no usage data")
            if platform == "openai":
                quotas.extend(self._gpt_quotas(extra))
            elif platform == "anthropic":
                quotas.append(self._claude_quota(extra))
            else:
                raise ValueError(f"Account {account.get('id')} has unsupported platform: {platform}")

        return CodingPlanInfo(
            platform=self.get_platform_name(),
            status="Running",
            quotas=quotas,
            raw_data={"accounts": [self._public_account_data(account) for account in accounts]},
        )

    def _public_account_data(self, account: Dict[str, Any]) -> Dict[str, Any]:
        extra = account["extra"]
        usage_keys = (
            "codex_5h_used_percent",
            "codex_5h_reset_at",
            "codex_7d_used_percent",
            "codex_7d_reset_at",
            "passive_usage_7d_utilization",
            "passive_usage_7d_reset",
        )
        return {
            "id": account.get("id"),
            "name": account.get("name"),
            "platform": account.get("platform"),
            "extra": {key: extra[key] for key in usage_keys if key in extra},
        }

    def _get_selected_accounts(self) -> List[Dict[str, Any]]:
        base_url = str(getattr(self.config, "api_url", "") or "").rstrip("/")
        token = getattr(self.config, "token", None)
        account_ids = getattr(self.config, "account_ids", None)
        if not base_url:
            raise ValueError("Sub2API api_url is required in configuration")
        if not token:
            raise ValueError("Sub2API token is required in configuration")
        if not isinstance(account_ids, list) or not account_ids:
            raise ValueError("Sub2API account_ids must be a non-empty list")
        if any(isinstance(value, bool) or not isinstance(value, int) for value in account_ids):
            raise ValueError("Sub2API account_ids must contain integers")

        headers = {"Accept": "application/json", "x-api-key": token}
        return [self._get_account(base_url, headers, account_id) for account_id in account_ids]

    def _get_account(self, base_url: str, headers: Dict[str, str], account_id: int) -> Dict[str, Any]:
        response = requests.get(
            f"{base_url}/api/v1/admin/accounts/{account_id}",
            headers=headers,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("code") not in (0, "0"):
            detail = payload.get("message", "invalid response") if isinstance(payload, dict) else "invalid response"
            raise ValueError(f"Account {account_id} request failed: {detail}")
        account = payload.get("data")
        if not isinstance(account, dict) or account.get("id") != account_id:
            raise ValueError(f"Account {account_id} response is invalid")
        return account

    def _gpt_quotas(self, extra: Dict[str, Any]) -> List[CodingPlanQuota]:
        return [
            self._iso_quota(
                "gpt_5h",
                "GPT 5-hour",
                extra.get("codex_5h_used_percent"),
                extra.get("codex_5h_reset_at"),
            ),
            self._iso_quota(
                "gpt_7d",
                "GPT 7-day",
                extra.get("codex_7d_used_percent"),
                extra.get("codex_7d_reset_at"),
            ),
        ]

    def _claude_quota(self, extra: Dict[str, Any]) -> CodingPlanQuota:
        utilization = extra.get("passive_usage_7d_utilization")
        if isinstance(utilization, bool) or not isinstance(utilization, (int, float)):
            raise ValueError("Missing Claude 7-day utilization")
        reset_value = extra.get("passive_usage_7d_reset")
        if isinstance(reset_value, bool) or not isinstance(reset_value, (int, float)):
            raise ValueError("Missing Claude 7-day reset")
        reset_at = datetime.fromtimestamp(float(reset_value)).astimezone()
        return self._build_quota("claude_7d", round(float(utilization) * 100, 10), reset_at)

    def _iso_quota(self, level: str, name: str, percent: Any, reset_value: Any) -> CodingPlanQuota:
        if isinstance(percent, bool) or not isinstance(percent, (int, float)):
            raise ValueError(f"Missing {name} used percent")
        if not isinstance(reset_value, str):
            raise ValueError(f"Missing {name} reset")
        try:
            reset_at = datetime.fromisoformat(reset_value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError(f"Invalid {name} reset: {reset_value}") from error
        return self._build_quota(level, float(percent), reset_at)

    def _build_quota(self, level: str, percent: float, reset_at: datetime) -> CodingPlanQuota:
        return CodingPlanQuota(
            level=level,
            percent=max(0.0, min(100.0, percent)),
            reset_timestamp=int(reset_at.timestamp()),
            reset_time=reset_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
        )
