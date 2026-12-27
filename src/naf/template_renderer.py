"""Jinja2 template renderer for NETCONF XML configuration payloads."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from naf.config_loader import PROJECT_ROOT


@lru_cache(maxsize=4)
def _get_jinja_env(template_dir: str) -> Environment:
    """Return a cached Jinja2 Environment for the given directory."""
    return Environment(
        loader=FileSystemLoader(template_dir),
        undefined=StrictUndefined,
        autoescape=True,
        trim_blocks=False,
        lstrip_blocks=False,
    )


def render_interfaces_netconf(
    interfaces: list[dict[str, Any]],
    template_dir: str | Path | None = None,
    template_name: str = "interfaces_netconf.xml.j2",
) -> str:
    """Render a list of interface dictionaries into a NETCONF <config> XML payload.

    Raises:
        ValueError: If interfaces list is empty or an item is missing 'name'.
    """
    if not interfaces:
        raise ValueError("interfaces list must not be empty")

    for idx, iface in enumerate(interfaces, start=1):
        if not iface.get("name"):
            raise ValueError(f"Interface entry #{idx} is missing required key 'name'")

    tpl_dir = str(Path(template_dir) if template_dir else PROJECT_ROOT / "templates")
    template = _get_jinja_env(tpl_dir).get_template(template_name)
    return template.render(interfaces=interfaces)
