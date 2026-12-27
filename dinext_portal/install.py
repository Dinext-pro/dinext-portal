"""Install an independent portal or adopt Common's existing Dinext Portal module."""

import frappe
from frappe import _

APP = "dinext_portal"
MODULE = "Dinext Portal"
LEGACY = "dinext_common.portal."
CURRENT = "dinext_portal.portal."
JOBS = ("delivery.dispatch_due", "leave.reconcile_pending")
LEGACY_PATCHES = (
	"cabinets.merge_team_widgets",
	"cabinets.retain_catalog_links",
	"retire_employee_event_settings",
	"leave_upgrade",
)


def before_install():
	"""Run before model sync. A coordinated upgrade uses install-app --force for the existing module."""
	if MODULE in frappe.get_module_list("dinext_common"):
		frappe.throw(_("Update Dinext Common before installing Dinext Portal."))
	owner = frappe.db.get_value("Module Def", MODULE, ["app_name", "custom"], as_dict=True, for_update=True)
	if owner and (owner.custom or owner.app_name not in ("dinext_common", APP)):
		frappe.throw(_("The Dinext Portal module belongs to another application."))
	frappe.flags.dinext_adopting_portal = bool(owner)
	frappe.flags.dinext_position_portal = not owner or owner.app_name == "dinext_common"
	if owner:
		# Frappe names jobs after the last two segments. Renaming methods in place
		# keeps the original stop flag, execution timestamp and linked job logs.
		for job in JOBS:
			_move_method("Scheduled Job Type", "method", job)
		_move_method("Fuzzy Search Provider", "provider_id", "staff_records.portal_search",
			{"parent": "Fuzzy Search Settings"}, {"application": APP})


def _move_method(doctype, field, suffix, scope=None, values=None):
	source, target = LEGACY + suffix, CURRENT + suffix
	filters = scope or {}
	rows = frappe.get_all(doctype, filters={**filters, field: ("in", [source, target])}, fields=["name", field])
	if len(rows) > 1:
		frappe.throw(_("Resolve duplicate registrations for {0} before installing Dinext Portal.").format(suffix))
	if rows and rows[0][field] == source:
		frappe.db.set_value(doctype, rows[0].name, {field: target, **(values or {})}, update_modified=False)


def after_install():
	"""Frappe's installer skips patches for a new app, even on an existing site."""
	from dinext_portal.portal import leave_native_settings, legacy_module, publication_catalog, welcome_article

	if frappe.flags.get("dinext_adopting_portal"):
		frappe.db.set_value("Module Def", MODULE, "app_name", APP, update_modified=False)
		legacy_module.execute()
		frappe.clear_document_cache("Fuzzy Search Settings", "Fuzzy Search Settings")
		for patch in LEGACY_PATCHES:
			if not frappe.db.exists("Patch Log", {"patch": LEGACY + patch, "skipped": 0}):
				frappe.get_attr(CURRENT + patch + ".execute")()
				frappe.get_doc({"doctype": "Patch Log", "patch": LEGACY + patch}).insert(ignore_permissions=True)
		leave_native_settings.execute()
	else:
		publication_catalog.install()
		welcome_article.install()


def _position_after_common():
	"""Keep the original priority of Desk handlers supplied by later applications."""
	from frappe.core.doctype.installed_applications.installed_applications import update_installed_apps_order

	apps = frappe.get_installed_apps()
	order = [app for app in apps if app != APP]
	order.insert(order.index("dinext_common") + 1, APP)
	if order != apps:
		update_installed_apps_order(order)


def after_sync():
	if frappe.flags.pop("dinext_position_portal", False):
		_position_after_common()
	provision()
	frappe.flags.pop("dinext_adopting_portal", None)


def _move_card_methods():
	"""A saved Number Card can outlive a standard JSON import with the same timestamp."""
	for card in frappe.get_all(
		"Number Card", filters={"type": "Custom", "method": ("like", LEGACY + "%")}, fields=["name", "method"]
	):
		if not card.method.startswith(LEGACY):
			continue
		target = CURRENT + card.method.removeprefix(LEGACY)
		if frappe.override_whitelisted_method(card.method) == target:
			frappe.db.set_value("Number Card", card.name, "method", target, update_modified=False)
			frappe.clear_document_cache("Number Card", card.name)


def provision():
	"""Create missing Desk records without overwriting shared or personal choices."""
	from dinext_common.dinext_dashboard.registry import provision as provision_workspaces
	from dinext_portal.portal import attendance, company_workspace, news_setup

	_move_card_methods()
	company_workspace.prepare_workspace()
	news_setup.ensure_defaults()
	provision_workspaces()
	attendance.ensure_default_workspaces()
