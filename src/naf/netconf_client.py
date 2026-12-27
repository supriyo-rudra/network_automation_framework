"""Unified NETCONF client supporting both offline mock mode and live ncclient."""

from __future__ import annotations

from typing import Any

from lxml import etree

from naf.config_loader import load_device_config
from naf.logger import get_logger
from naf.mock_netconf import MockNetconfSession
from naf.yang_validator import NETCONF_NS, TELECOM_NS


class NetconfClient:
    """Context-managed NETCONF client for device validation and configuration."""

    def __init__(
        self,
        device_config: dict[str, Any] | None = None,
        initial_mock_interfaces: list[dict[str, Any]] | None = None,
    ) -> None:
        self.config = device_config or load_device_config()
        self.mode = str(self.config.get("mode", "mock")).lower()
        self.logger = get_logger("naf.netconf")
        self._initial_mock_interfaces = initial_mock_interfaces or []
        self._session: Any = None

    def __enter__(self) -> NetconfClient:
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def connect(self) -> None:
        if self.mode == "mock":
            self.logger.info("Connecting to in-memory MOCK NETCONF session")
            self._session = MockNetconfSession(initial_interfaces=self._initial_mock_interfaces)
            return

        if self.mode == "live":
            from ncclient import manager  # lazy import for live devices

            host = self.config.get("host")
            if not host:
                raise ValueError("Live NETCONF mode requires device host (NAF_DEVICE_HOST).")
            self.logger.info("Connecting to live NETCONF device %s:%s", host, self.config["netconf_port"])
            self._session = manager.connect(
                host=host,
                port=int(self.config["netconf_port"]),
                username=self.config.get("username", ""),
                password=self.config.get("password", ""),
                hostkey_verify=False,
                timeout=30,
            )
            return

        raise ValueError(f"Unsupported NETCONF mode: {self.mode}")

    def close(self) -> None:
        if self._session is not None:
            self._session.close_session()
            self._session = None

    def get_running_interfaces(self) -> list[dict[str, Any]]:
        """Retrieve current running interfaces as a list of dictionaries."""
        self._require_session()
        if self.mode == "mock":
            return self._session.get_interfaces(source="running")

        xml_str = self._session.get_config(source="running").data_xml
        return _parse_interfaces_xml(xml_str)

    def get_config_xml(self, source: str = "running") -> str:
        """Retrieve NETCONF config XML from the target datastore."""
        self._require_session()
        if self.mode == "mock":
            return self._session.get_config_xml(source=source)
        return self._session.get_config(source=source).data_xml

    def apply_config(self, config_xml: str, commit: bool = True) -> None:
        """Push NETCONF edit-config XML to candidate datastore and optionally commit."""
        self._require_session()
        self._session.edit_config(target="candidate", config=config_xml) if self.mode == "live" else self._session.edit_config(config_xml, target="candidate")
        if commit:
            self._session.validate(source="candidate")
            self._session.commit()

    def discard_changes(self) -> None:
        self._require_session()
        self._session.discard_changes()

    def rollback(self) -> None:
        self._require_session()
        if self.mode == "mock":
            self._session.rollback()
        else:
            raise NotImplementedError("Rollback RPC requires vendor-specific implementation in live mode.")

    def get_capabilities(self) -> list[str]:
        """Return server NETCONF capabilities (live device or simulated RFC capabilities)."""
        self._require_session()
        if self.mode == "mock":
            return [
                "urn:ietf:params:netconf:base:1.0",
                "urn:ietf:params:netconf:base:1.1",
                "urn:ietf:params:netconf:capability:candidate:1.0",
                "urn:ietf:params:netconf:capability:validate:1.1",
                "urn:ietf:params:netconf:capability:rollback-on-error:1.0",
                TELECOM_NS,
            ]
        return sorted(str(cap) for cap in self._session.server_capabilities)

    def _require_session(self) -> None:
        if self._session is None:
            raise RuntimeError("NETCONF client is not connected. Call connect() or use a 'with' block.")


def _parse_interfaces_xml(xml_str: str) -> list[dict[str, Any]]:
    """Parse telecom-interfaces XML returned by a live NETCONF get-config RPC."""
    root = etree.fromstring(xml_str.encode("utf-8"))
    ns = {"nc": NETCONF_NS, "tif": TELECOM_NS}
    interfaces: list[dict[str, Any]] = []
    for node in root.findall(".//tif:interface", ns):
        entry: dict[str, Any] = {}
        if name := node.findtext("tif:name", namespaces=ns):
            entry["name"] = name
        if (desc := node.findtext("tif:description", namespaces=ns)) is not None:
            entry["description"] = desc
        if (enabled := node.findtext("tif:enabled", namespaces=ns)) is not None:
            entry["enabled"] = enabled.strip() == "true"
        if (mtu := node.findtext("tif:mtu", namespaces=ns)) is not None:
            entry["mtu"] = int(mtu)
        if (ip_addr := node.findtext("tif:ipv4-address", namespaces=ns)) is not None:
            entry["ipv4_address"] = ip_addr
        if (vlan := node.findtext("tif:vlan-id", namespaces=ns)) is not None:
            entry["vlan_id"] = int(vlan)
        if entry:
            interfaces.append(entry)
    return interfaces
