"""Shared pytest fixtures for the Network Automation Framework test suite."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from naf.config_loader import (
    PROJECT_ROOT,
    load_compliance_rules,
    load_desired_state,
    load_settings,
)
from naf.netconf_client import NetconfClient


@pytest.fixture(scope="session")
def project_root():
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def settings() -> dict[str, Any]:
    return load_settings()


@pytest.fixture(scope="session")
def desired_interfaces() -> list[dict[str, Any]]:
    return load_desired_state()["interfaces"]


@pytest.fixture(scope="session")
def compliance_rules() -> dict[str, Any]:
    return load_compliance_rules()


@pytest.fixture
def mock_client(desired_interfaces: list[dict[str, Any]]):
    """Yield a mock NETCONF client pre-seeded with desired interfaces."""
    client = NetconfClient(
        device_config={"mode": "mock", "netconf_port": 830, "ssh_port": 22},
        initial_mock_interfaces=deepcopy(desired_interfaces),
    )
    with client:
        yield client


@pytest.fixture
def empty_mock_client():
    """Yield a mock NETCONF client starting from an empty datastore."""
    client = NetconfClient(device_config={"mode": "mock", "netconf_port": 830, "ssh_port": 22})
    with client:
        yield client
