"""Sub2API coding-plan usage from the local usage helper."""

import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from .base import BasePlatformHandler, CodingPlanInfo, CodingPlanQuota, CostInfo
from ..config import PlatformConfig


class Sub2APIHandler(BasePlatformHandler):
    @classmethod
    def get_default_config(cls) -> dict:
        return {
            "display_name": "Sub2API",
            "handler_class": "Sub2APIHandler",
            "description": "GPT and Claude plan usage from ~/bin/sub2api-usage",
            "api_url": "",
            "method": "GET",
            "auth_type": "local_file",
            "env_var": None,
            "headers": {},
            "params": {},
            "data": {},
            "show_cost": False,
            "show_package": False,
            "enabled": True,
        }

    def __init__(self, config: PlatformConfig, browser: str = "chrome"):
        super().__init__(browser)
        self.config = config

    def get_platform_name(self) -> str:
        return "Sub2API"

    def get_balance(self) -> CostInfo:
        raise NotImplementedError("Sub2API balance check not implemented; only plan is supported.")

    def get_coding_plan(self) -> CodingPlanInfo:
        script = Path.home() / "bin" / "sub2api-usage"
        result = subprocess.run(
            [str(script)],
            capture_output=True,
            text=True,
            timeout=35,
            check=True,
        )
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON from {script}: {error}") from error

        if not isinstance(payload, dict):
            raise ValueError("Sub2API usage payload must be an object")
        gpt = payload.get("gpt")
        claude = payload.get("claude")
        if not isinstance(gpt, dict) or not isinstance(claude, dict):
            raise ValueError("Sub2API usage payload must contain GPT and Claude objects")

        windows = (
            ("gpt_5h", "GPT 5-hour", gpt.get("fiveHours")),
            ("gpt_7d", "GPT 7-day", gpt.get("sevenDays")),
            ("claude_7d", "Claude 7-day", claude.get("sevenDays")),
        )
        quotas = [self._quota(level, name, window) for level, name, window in windows]

        return CodingPlanInfo(
            platform=self.get_platform_name(),
            status="Running",
            quotas=quotas,
            raw_data=payload,
        )

    def _quota(self, level: str, name: str, window: Dict[str, Any]) -> CodingPlanQuota:
        if not isinstance(window, dict):
            raise ValueError(f"Missing {name} usage window")

        percent = window.get("usedPercent")
        if isinstance(percent, bool) or not isinstance(percent, (int, float)):
            raise ValueError(f"Missing {name} usedPercent")

        reset_value = window.get("resetsAt")
        if not isinstance(reset_value, str):
            raise ValueError(f"Missing {name} resetsAt")
        try:
            reset_at = datetime.fromisoformat(reset_value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError(f"Invalid {name} resetsAt: {reset_value}") from error

        return CodingPlanQuota(
            level=level,
            percent=max(0.0, min(100.0, float(percent))),
            reset_timestamp=int(reset_at.timestamp()),
            reset_time=reset_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
        )
