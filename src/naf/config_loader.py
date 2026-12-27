"""YAML configuration and device inventory loader."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_yaml(path: str | Path) -> dict[str, Any]:
    """Load and return a YAML file as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is empty or does not parse to a mapping.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"YAML file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML mapping in {file_path}, got {type(data).__name__}")
    return data


def load_settings(path: str | Path | None = None) -> dict[str, Any]:
    """Load framework settings from config/settings.yaml."""
    settings_path = Path(path) if path else PROJECT_ROOT / "config" / "settings.yaml"
    return load_yaml(settings_path)


def load_device_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load device connection settings with environment-variable overrides.

    Supported environment variables:
        NAF_DEVICE_HOST, NAF_DEVICE_USERNAME, NAF_DEVICE_PASSWORD,
        NAF_NETCONF_PORT, NAF_SSH_PORT, NAF_DEVICE_MODE
    """
    devices_path = Path(path) if path else PROJECT_ROOT / "config" / "devices.yaml"
    raw = load_yaml(devices_path)
    device = dict(raw.get("device", {}))

    env_map = {
        "host": "NAF_DEVICE_HOST",
        "username": "NAF_DEVICE_USERNAME",
        "password": "NAF_DEVICE_PASSWORD",
        "netconf_port": "NAF_NETCONF_PORT",
        "ssh_port": "NAF_SSH_PORT",
        "mode": "NAF_DEVICE_MODE",
    }
    for key, env_var in env_map.items():
        if env_val := os.getenv(env_var):
            device[key] = env_val

    device["netconf_port"] = int(device.get("netconf_port") or 830)
    device["ssh_port"] = int(device.get("ssh_port") or 22)
    device.setdefault("mode", "mock")
    return device


def load_desired_state(path: str | Path | None = None) -> dict[str, Any]:
    """Load desired interface state YAML."""
    data_path = Path(path) if path else PROJECT_ROOT / "data" / "desired_interfaces.yaml"
    return load_yaml(data_path)


def load_compliance_rules(path: str | Path | None = None) -> dict[str, Any]:
    """Load compliance policy rules YAML."""
    rules_path = Path(path) if path else PROJECT_ROOT / "data" / "compliance_rules.yaml"
    return load_yaml(rules_path)
