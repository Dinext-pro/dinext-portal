"""Public widget integration interface for installed domain applications."""

from dinext_common.record_access import readable_fields
from dinext_portal.portal.cabinets import data, registry, widgets
from dinext_portal.portal.cabinets.data import item_limit, read

__all__ = ["data", "item_limit", "read", "readable_fields", "registry", "widgets"]
