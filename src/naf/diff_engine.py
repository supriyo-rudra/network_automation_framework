"""Configuration drift detection between desired and running interface state."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

TRACKED_FIELDS = ("description", "enabled", "mtu", "ipv4_address", "vlan_id")


@dataclass
class InterfaceDrift:
    """Structured summary of differences between desired and running interfaces."""

    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    modified: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    @property
    def has_drift(self) -> bool:
        return bool(self.missing or self.unexpected or self.modified)


def compute_interface_drift(
    desired: list[dict[str, Any]],
    running: list[dict[str, Any]],
) -> InterfaceDrift:
    """Compare desired vs running interface lists and return an InterfaceDrift report."""
    desired_map = {item["name"]: item for item in desired}
    running_map = {item["name"]: item for item in running}

    missing = sorted(set(desired_map) - set(running_map))
    unexpected = sorted(set(running_map) - set(desired_map))
    modified: dict[str, dict[str, dict[str, Any]]] = {}

    for name in sorted(set(desired_map) & set(running_map)):
        d_item = desired_map[name]
        r_item = running_map[name]
        diffs: dict[str, dict[str, Any]] = {}
        for attr in TRACKED_FIELDS:
            if attr in d_item or attr in r_item:
                if d_item.get(attr) != r_item.get(attr):
                    diffs[attr] = {"desired": d_item.get(attr), "running": r_item.get(attr)}
        if diffs:
            modified[name] = diffs

    return InterfaceDrift(missing=missing, unexpected=unexpected, modified=modified)
