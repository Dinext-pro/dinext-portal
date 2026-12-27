"""Move legacy Portal settings into the existing Workflow and Dashboard records."""

import frappe
from frappe import _
from frappe.permissions import ADMIN_ROLE
from frappe.utils import cint

from dinext_portal.portal import leave
from dinext_portal.portal.cabinets.absences import save_default_states
from dinext_portal.portal.leave_upgrade import LEGACY_KEY


def execute():
	filters = {"parent": "__global", "defkey": LEGACY_KEY}
	record = frappe.db.get_value("DefaultValue", filters, ["name", "defvalue"], as_dict=True, for_update=True)
	if not record or "hrms" not in frappe.get_installed_apps():
		return
	profiles = frappe.parse_json(record.defvalue or "{}")
	protected = set()
	visible = set()
	workflows = set()
	for profile in profiles.values():
		name = profile["workflow"]
		workflow = frappe.get_doc("Workflow", name, for_update=True)
		if workflow.document_type != leave.DOCTYPE or not leave.supports_planning(workflow):
			frappe.throw(_("Select the Leave Applicant source in workflow {0} before migrating leave planning.").format(name))
		if not frappe.db.exists("Notification", {"name": profile["reminder"], "document_type": leave.DOCTYPE}):
			frappe.throw(_("Restore the leave reminder for workflow {0} before migrating leave planning.").format(name))
		workflows.add(name)
		visible.update(row.state for row in workflow.states if row.name in profile["visible"])
		protected.update(
			row.name for row in workflow.states
			if not cint(row.doc_status) and row.name not in profile["editable"] and row.allow_edit != ADMIN_ROLE
		)

	save_default_states(sorted(visible))
	for name in sorted(protected):
		frappe.db.set_value("Workflow Document State", name, "allow_edit", ADMIN_ROLE, update_modified=False)
	for name in workflows:
		frappe.clear_document_cache("Workflow", name)
	frappe.defaults.clear_default(LEGACY_KEY, parent="__global")
	frappe.clear_cache(doctype=leave.DOCTYPE)
