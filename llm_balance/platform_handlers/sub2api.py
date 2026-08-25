"""Sub2API coding-plan usage from configured admin accounts."""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import requests
import yaml

from .base import BasePlatformHandler, CodingPlanInfo, CodingPlanQuota, CostInfo
from ..config import PlatformConfig


class Sub2APIHandler(BasePlatformHandler):
    @classmethod
    def get_default_config(cls) -> dict:
        return {
            "display_name": "Sub2API",
            "handler_class": "Sub2APIHandler",
            "description": "Per-account GPT and Claude plan usage from the Sub2API admin API",
            "api_url": "",
            "method": "GET",
            "auth_type": "config_file",
            "env_var": None,
            "headers": {},
            "params": {},
            "data": {},
            "show_cost": False,
            "show_package": False,
            "enabled": False,
        }

    def __init__(self, config: PlatformConfig, browser: str = "chrome"):
        super().__init__(browser)
        self.config = config
        self.sub2api_config = self._load_config()

    def get_platform_name(self) -> str:
        return "Sub2API"

    def get_balance(self) -> CostInfo:
        raise NotImplementedError("Sub2API balance check not implemented; only plan is supported.")

    def get_coding_plan(self) -> CodingPlanInfo:
        raise NotImplementedError("Sub2API exposes one coding plan per configured account.")

    def get_coding_plans(self) -> List[CodingPlanInfo]:
        return [self._account_plan(account) for account in self._get_accounts()]

    def _load_config(self) -> Dict[str, Any]:
        config_path = Path.home() / ".llm_balance" / "sub2api_config.yaml"
        if not config_path.is_file():
            raise ValueError(f"Sub2API config not found: {config_path}")
        with config_path.open("r", encoding="utf-8") as stream:
            config = yaml.safe_load(stream) or {}
        if not isinstance(config, dict):
            raise ValueError("Sub2API config must be a mapping")

        api_url = config.get("api_url")
        token = config.get("token")
        account_ids = config.get("account_ids")
        if not isinstance(api_url, str) or not api_url.strip():
            raise ValueError("Sub2API api_url is required in sub2api_config.yaml")
        if not isinstance(token, str) or not token:
            raise ValueError("Sub2API token is required in sub2api_config.yaml")
        if not isinstance(account_ids, list) or not account_ids:
            raise ValueError("Sub2API account_ids must be a non-empty list")
        if any(isinstance(value, bool) or not isinstance(value, int) for value in account_ids):
            raise ValueError("Sub2API account_ids must contain integers")
        return {"api_url": api_url.rstrip("/"), "token": token, "account_ids": account_ids}

    def _get_accounts(self) -> List[Dict[str, Any]]:
        base_url = self.sub2api_config["api_url"]
        headers = {"Accept": "application/json", "x-api-key": self.sub2api_config["token"]}
        return [self._get_account(base_url, headers, account_id) for account_id in self.sub2api_config["account_ids"]]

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

    def _account_plan(self, account: Dict[str, Any]) -> CodingPlanInfo:
        platform = account.get("platform")
        extra = account.get("extra")
        if not isinstance(extra, dict):
            raise ValueError(f"Account {account.get('id')} has no usage data")
        if platform == "openai":
            provider = "GPT"
            quotas = self._gpt_quotas(extra)
        elif platform == "anthropic":
            provider = "Claude"
            quotas = self._claude_quotas(account, extra)
        else:
            raise ValueError(f"Account {account.get('id')} has unsupported platform: {platform}")

        return CodingPlanInfo(
            platform=f"Sub2API · {account.get('name') or account.get('id')} ({provider})",
            status="Running",
            quotas=quotas,
            raw_data=self._public_account_data(account),
        )

    def _public_account_data(self, account: Dict[str, Any]) -> Dict[str, Any]:
        extra = account["extra"]
        usage_keys = (
            "codex_5h_used_percent",
            "codex_5h_reset_at",
            "codex_7d_used_percent",
            "codex_7d_reset_at",
            "session_window_utilization",
            "passive_usage_7d_utilization",
            "passive_usage_7d_reset",
        )
        public = {
            "id": account.get("id"),
            "name": account.get("name"),
            "platform": account.get("platform"),
            "extra": {key: extra[key] for key in usage_keys if key in extra},
        }
        if account.get("platform") == "anthropic":
            public["session_window_end"] = account.get("session_window_end")
        return public

    def _gpt_quotas(self, extra: Dict[str, Any]) -> List[CodingPlanQuota]:
        return [
            self._iso_quota("five_hours", "GPT 5-hour", extra.get("codex_5h_used_percent"), extra.get("codex_5h_reset_at")),
            self._iso_quota("seven_days", "GPT 7-day", extra.get("codex_7d_used_percent"), extra.get("codex_7d_reset_at")),
        ]

    def _claude_quotas(self, account: Dict[str, Any], extra: Dict[str, Any]) -> List[CodingPlanQuota]:
        return [
            self._utilization_quota(
                "five_hours",
                "Claude 5-hour",
                extra.get("session_window_utilization"),
                account.get("session_window_end"),
            ),
            self._epoch_quota(
                "seven_days",
                "Claude 7-day",
                extra.get("passive_usage_7d_utilization"),
                extra.get("passive_usage_7d_reset"),
            ),
        ]

    def _utilization_quota(self, level: str, name: str, utilization: Any, reset_value: Any) -> CodingPlanQuota:
        if isinstance(utilization, bool) or not isinstance(utilization, (int, float)):
            raise ValueError(f"Missing {name} utilization")
        return self._iso_quota(level, name, round(float(utilization) * 100, 10), reset_value)

    def _epoch_quota(self, level: str, name: str, utilization: Any, reset_value: Any) -> CodingPlanQuota:
        if isinstance(utilization, bool) or not isinstance(utilization, (int, float)):
            raise ValueError(f"Missing {name} utilization")
        if isinstance(reset_value, bool) or not isinstance(reset_value, (int, float)):
            raise ValueError(f"Missing {name} reset")
        reset_at = datetime.fromtimestamp(float(reset_value)).astimezone()
        return self._build_quota(level, round(float(utilization) * 100, 10), reset_at)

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
