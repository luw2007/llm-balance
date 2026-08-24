"""
Platform configuration management
Default configurations are maintained in Python code, with generation to YAML
"""

import os
import yaml
from typing import Dict, Any, List, Optional
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class PlatformConfig:
    """Platform configuration data class"""
    name: str
    display_name: str
    handler_class: str
    description: str
    auth_type: str
    default_enabled: bool = True
    env_var: Optional[str] = None

    # Display control options
    show_cost: bool = True
    show_package: bool = True
    
    # API configuration
    api_url: str = ""
    official_url: str = ""
    api_management_url: str = ""
    method: str = "GET"
    headers: Dict[str, Any] = field(default_factory=dict)
    params: Dict[str, Any] = field(default_factory=dict)
    data: Dict[str, Any] = field(default_factory=dict)
    setup_steps: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    # Extended API URLs for platforms with multiple endpoints
    account_url: Optional[str] = None
    balance_url: Optional[str] = None
    statistics_url: Optional[str] = None
    usage_url: Optional[str] = None
    packages_url: Optional[str] = None
    group_id: Optional[str] = None

    # Authentication configuration
    cookie_domain: Optional[str] = None
    cookie_api_url: Optional[str] = None
    projects_api_url: Optional[str] = None
    cookie_org_id_url: Optional[str] = None
    region: Optional[str] = None
    api_user_id: Optional[str] = None
    console_token: Optional[str] = None
    token: Optional[str] = None
    account_ids: List[int] = field(default_factory=list)
    org_id: Optional[str] = None
    ingress_cookie: Optional[str] = None
    
    # Legacy compatibility fields
    balance_path: Optional[list] = None
    currency_path: Optional[str] = None
    browser: Optional[str] = None
    
    # Status
    enabled: bool = True
    
    def __post_init__(self):
        if self.headers is None:
            self.headers = {}
        if self.params is None:
            self.params = {}
        if self.data is None:
            self.data = {}
        if self.balance_path is None:
            self.balance_path = []
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        result = {
            'name': self.name,
            'display_name': self.display_name,
            'handler_class': self.handler_class,
            'description': self.description,
            'auth_type': self.auth_type,
            'default_enabled': self.default_enabled,
            'enabled': self.enabled,
            'show_cost': self.show_cost,
            'show_package': self.show_package,
        }

        if self.env_var:
            result['env_var'] = self.env_var
            
        if self.api_url:
            result['api_url'] = self.api_url
            result['official_url'] = self.official_url
            result['api_management_url'] = self.api_management_url
            result['method'] = self.method
            
        if self.headers:
            result['headers'] = self.headers
            
        if self.params:
            result['params'] = self.params
            
        if self.data:
            result['data'] = self.data

        if self.setup_steps:
            result['setup_steps'] = self.setup_steps

        if self.notes:
            result['notes'] = self.notes

        if self.group_id:
            result['group_id'] = self.group_id

        # Extended API URLs for platforms with multiple endpoints
        if self.account_url:
            result['account_url'] = self.account_url
        if self.balance_url:
            result['balance_url'] = self.balance_url
        if self.statistics_url:
            result['statistics_url'] = self.statistics_url
        if self.usage_url:
            result['usage_url'] = self.usage_url
        if self.packages_url:
            result['packages_url'] = self.packages_url

        if self.cookie_domain:
            result['cookie_domain'] = self.cookie_domain
        if self.cookie_api_url:
            result['cookie_api_url'] = self.cookie_api_url
        if self.projects_api_url:
            result['projects_api_url'] = self.projects_api_url
        if self.cookie_org_id_url:
            result['cookie_org_id_url'] = self.cookie_org_id_url
        if self.region:
            result['region'] = self.region
        if self.token:
            result['token'] = self.token
        if self.account_ids:
            result['account_ids'] = self.account_ids
            
        # Legacy compatibility
        if self.balance_path:
            result['balance_path'] = self.balance_path
        if self.currency_path:
            result['currency_path'] = self.currency_path
        if self.browser:
            result['browser'] = self.browser
            
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PlatformConfig':
        """Create from dictionary"""
        return cls(**data)


class ConfigManager:
    """Simplified configuration manager using platform handlers"""
    
    def __init__(self, config_file: str = None):
        self.config_file = config_file or self._get_default_config_path()
        self.global_config: Dict[str, Any] = {'browser': 'chrome'}
        self.user_config: Dict[str, Any] = {}
        self.load_user_config()
    
    def _get_default_config_path(self) -> str:
        """Get default configuration file path"""
        home = Path.home()
        config_dir = home / '.llm_balance'
        config_dir.mkdir(exist_ok=True)
        return str(config_dir / 'config.yaml')
    
    def load_user_config(self):
        """Load user configuration from file"""
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f) or {}
                self.user_config = config.get('platforms', {})
                self.global_config['browser'] = config.get('browser', 'chrome')
        except FileNotFoundError:
            self.user_config = {}
        except Exception as e:
            print(f"Error loading user config: {e}")
            self.user_config = {}
    
    def get_platform_config(self, platform_name: str) -> Optional[Dict[str, Any]]:
        """Get platform configuration directly from handler"""
        from .platform_handlers.registry import registry

        handler_class = registry.get_handler_class(platform_name)
        if not handler_class:
            return None

        try:
            config = handler_class.get_default_config()

            # Apply user overrides (but preserve default enabled status)
            user_override = self.user_config.get(platform_name, {})
            default_enabled = config.get('enabled', False)
            config.update(user_override)

            # Restore default enabled status unless explicitly overridden by enable/disable command
            # Check if user explicitly set enabled via enable/disable commands
            if 'enabled' in user_override:
                # User explicitly set it, keep user's choice
                pass
            else:
                # No explicit setting, use default
                config['enabled'] = default_enabled

            return config
        except Exception as e:
            print(f"Error getting config for {platform_name}: {e}")
            return None
    
    def save_config(self):
        """Save configuration to file"""
        config = {
            'browser': self.global_config.get('browser', 'chrome'),
            'platforms': self.user_config
        }
        
        with open(self.config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
    
    def get_platform(self, name: str) -> Optional[PlatformConfig]:
        """Get platform configuration by name"""
        config_dict = self.get_platform_config(name)
        if config_dict is None:
            return None
        
        # Convert dict to PlatformConfig
        return PlatformConfig(
            name=config_dict.get('name', name),
            display_name=config_dict.get('display_name', name.title()),
            handler_class=config_dict.get('handler_class', f'{name.title()}Handler'),
            description=config_dict.get('description', f'{name.title()} platform'),
            auth_type=config_dict.get('auth_type', 'api_key'),
            enabled=config_dict.get('enabled', True),
            **{k: v for k, v in config_dict.items() if k not in ['name', 'display_name', 'handler_class', 'description', 'auth_type', 'enabled', 'user_id']}
        )

    def update_platform(self, name: str, config: Dict[str, Any]):
        """Update platform configuration"""
        if name not in self.user_config:
            self.user_config[name] = {}
        self.user_config[name].update(config)
        self.save_config()

    def get_global_browser(self) -> str:
        """Get global browser configuration"""
        return self.global_config.get('browser', 'chrome')
    
    def set_global_browser(self, browser: str):
        """Set global browser configuration"""
        self.set_global_config('browser', browser)

    def get_platform_info(self, name: str) -> Optional[Dict[str, Any]]:
        """Get platform information"""
        platform_config = self.get_platform(name)
        if not platform_config:
            return None
        
        return {
            'name': platform_config.name,
            'display_name': platform_config.display_name,
            'description': platform_config.description,
            'auth_type': platform_config.auth_type,
            'env_var': platform_config.env_var,
            'enabled': platform_config.enabled,
            'config': platform_config.to_dict()
        }

    def get_all_platforms(self) -> List[str]:
        """Get all available platform names"""
        from .platform_handlers.registry import registry
        return registry.list_platforms()

    def list_platforms(self) -> List[str]:
        """List all available platform names"""
        return self.get_all_platforms()
    
    def get_enabled_platforms(self) -> List[PlatformConfig]:
        """Get enabled platform configurations"""
        enabled_platforms = []
        
        for platform_name in self.get_all_platforms():
            config = self.get_platform_config(platform_name)
            if config and config.get('enabled', True):
                # Create PlatformConfig object
                platform_config = PlatformConfig(
                    name=platform_name,
                    display_name=config.get('display_name', platform_name.title()),
                    handler_class=config.get('handler_class', f'{platform_name.title()}Handler'),
                    description=config.get('description', f'{platform_name.title()} platform'),
                    auth_type=config.get('auth_type', 'api_key'),
                    enabled=config.get('enabled', True),
                    **{k: v for k, v in config.items() if k not in ['name', 'display_name', 'handler_class', 'description', 'auth_type', 'enabled', 'user_id']}
                )
                enabled_platforms.append(platform_config)
        
        return enabled_platforms
    
    def enable_platform(self, platform_name: str):
        """Enable a platform"""
        if platform_name not in self.user_config:
            self.user_config[platform_name] = {}
        self.user_config[platform_name]['enabled'] = True
        self.save_config()
    
    def disable_platform(self, platform_name: str):
        """Disable a platform"""
        if platform_name not in self.user_config:
            self.user_config[platform_name] = {}
        self.user_config[platform_name]['enabled'] = False
        self.save_config()
    
    def get_global_config(self) -> Dict[str, Any]:
        """Get global configuration"""
        return self.global_config
    
    def set_global_config(self, key: str, value: Any):
        """Set global configuration"""
        self.global_config[key] = value
        self.save_config()
    
    def generate_config_file(self, output_file: str = None) -> str:
        """Generate a complete configuration file from all platform configs"""
        if output_file is None:
            output_file = self.config_file

        config = {
            'browser': self.global_config.get('browser', 'chrome'),
            'platforms': {}
        }

        # Get configurations from handlers
        from .platform_handlers.registry import registry

        for name, handler_class in registry.get_all_handlers().items():
            try:
                default_config = handler_class.get_default_config()
                config['platforms'][name] = default_config
                
                # Apply user overrides
                if name in self.user_config:
                    config['platforms'][name].update(self.user_config[name])
                    
            except Exception as e:
                print(f"Warning: Failed to generate config for {name}: {e}")
        
        with open(output_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        
        return output_file
