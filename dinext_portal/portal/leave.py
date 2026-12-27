"""Adapt native leave applications to the already selected Dinext Workflow."""

import frappe
from frappe import _
from frappe.utils import cint

from dinext_common.workflow_approval.lifecycle import is_engine_enabled
from dinext_common.workflow_approval.scenarios import service

DOCTYPE = "Leave Application"
APPLICANT = "Leave Applicant"
APPROVER_FIELD = "leave_approver"


def is_applicant_source(transition):
	return (
		transition.get("custom_approver_source") == "Registered Source"
		and transition.get("custom_approver_provider") == APPLICANT
	)


def supports_planning(workflow):
	return bool(workflow and any(is_applicant_source(row) for row in workflow.transitions))


def workflow_for(doc):
	"""Respect both current routing and the Workflow pinned to a running request."""
	context = service.workflow_context(doc)
	if context and supports_planning(context[1]):
		return context[1]


def request_workflows(names):
	"""Read Workflow context for a batch of already authorized application names."""
	from dinext_common.workflow_approval.scenarios.read import load_documents

	if not names or not service.supports_doctype(DOCTYPE):
		return {}
	documents = load_documents(DOCTYPE, names)
	_, contexts = service.read_contexts(DOCTYPE, documents)
	return {name: result["workflow"] for name, result in contexts.items() if result["workflow"]}


def planning_requests(names):
	return {name for name, workflow in request_workflows(names).items() if supports_planning(workflow)}


def has_planning_history(doc):
	"""Completed applications may no longer match any active Workflow."""
	if not doc.get("creation") or not doc.get("name") or not service.is_ready():
		return False
	context = service.source_key(doc)
	last = frappe.db.get_value("Workflow Document Context", context, "last_process")
	if last:
		workflow = frappe.db.get_value("Workflow Process", {"name": last, "source_key": context}, "workflow")
		if workflow and frappe.db.exists("Workflow", workflow):
			return supports_planning(frappe.get_cached_doc("Workflow", workflow))
	return False


def selects_planning(values):
	"""Check routing for a prospective application from a legacy calendar period."""
	if not values.get("company") or not service.is_ready():
		return False
	sample = frappe._dict(values, doctype=DOCTYPE, status="Open", docstatus=0)
	return supports_planning(service.select_workflow(sample))


def state_row(workflow, state):
	return next((row for row in workflow.states if row.state == state), None)


def needs_approver(workflow, state):
	return any(
		row.state == state and row.custom_approver_source == "User Field"
		and row.custom_approver_field == APPROVER_FIELD
		for row in workflow.transitions
	)


def resolve_applicant(doc, transition, provider, *, for_update=False):
	if provider == APPLICANT and doc.owner == frappe.db.get_value("Employee", doc.employee, "user_id"):
		return [doc.owner]
	return []


def recheck_applicant(transition):
	"""Optional applicant actions must not block an eligible manager's decision."""
	return is_applicant_source(transition)


def load_applicant_approver(doc, method=None):
	"""Supply HRMS's required form link without assigning a draft to the manager."""
	if doc.leave_approver or doc.status != "Open" or doc.owner != frappe.session.user or not doc.name:
		return
	if not workflow_for(doc):
		return
	# The Desk mandatory-field check runs before an applicant casts a Workflow vote.
	approver = frappe.db.get_value("Employee", {
		"name": doc.employee, "company": doc.company, "user_id": doc.owner, "status": "Active",
	}, APPROVER_FIELD)
	if approver:
		doc.leave_approver = approver
		doc.leave_approver_name = frappe.get_cached_value("User", approver, "full_name")


def validate(doc, method=None):
	"""Apply HRMS's applicant and accounting constraints to the selected Workflow."""
	from dinext_common.workflow_approval.scenarios.compat import is_authorized_finalization, transition_execution

	old = doc.get_doc_before_save()
	execution = transition_execution(doc)
	previous = workflow_for(old) if old else None
	if execution:
		workflow = frappe.get_cached_doc("Workflow", execution.workflow)
		if not supports_planning(workflow):
			return
	else:
		workflow = workflow_for(doc)
		if not old and not workflow and doc.status != "Open":
			# Reject an attempt to skip the open draft on a new managed application.
			sample = frappe._dict(doc.as_dict(), status="Open", docstatus=0)
			if selects_planning(sample):
				raise frappe.PermissionError
		if not workflow and not previous:
			if old and old.status != "Open" and has_planning_history(old):
				raise frappe.PermissionError
			return
		if previous and (doc.company != old.company or doc.employee != old.employee):
			frappe.throw(_("The employee or company cannot change after saving."))
		if not workflow:
			frappe.throw(_("Check the leave planning workflow and its selection order."))

	company = old.company if old else doc.company
	staff = frappe.db.get_value(
		"Employee", doc.employee,
		["user_id", "company", APPROVER_FIELD, "status", "employee_number", "designation", "department"],
		as_dict=True,
	)
	if not staff or staff.status != "Active" or doc.company != staff.company or company != doc.company:
		frappe.throw(_("Select an active employee in this company."))
	if old and (doc.employee != old.employee or doc.owner != old.owner or doc.leave_type != old.leave_type):
		frappe.throw(_("The applicant and leave type cannot change after saving."))
	if not staff.user_id or not active_approver(staff):
		frappe.throw(_("Assign an active leave approver to this employee."))
	if doc.leave_approver and doc.leave_approver != staff.leave_approver and (
		not old or old.leave_approver != doc.leave_approver
	):
		frappe.throw(_("The leave approver must match the employee record."))

	state = state_row(workflow, doc.get(workflow.workflow_state_field))
	if execution and is_authorized_finalization(doc):
		# Frappe can restore the protected HRMS status before document validation.
		# Replay only the state update of the exact authorized transition.
		if state and state.update_field == "status":
			doc.status = state.update_value
		if cint(doc.docstatus) == 1 and (doc.status != "Approved" or staff.user_id == frappe.session.user):
			raise frappe.PermissionError
	else:
		if doc.status != "Open" or cint(doc.docstatus) or staff.user_id != frappe.session.user:
			raise frappe.PermissionError
		edit_workflow = previous or workflow
		previous_state = old.get(edit_workflow.workflow_state_field) if old else None
		edit_state = state_row(edit_workflow, previous_state) if previous_state else edit_workflow.states[0]
		if (old and old.status != "Open") or not edit_state or edit_state.allow_edit not in frappe.get_roles():
			frappe.throw(_("Use the workflow to revise leave dates."), frappe.PermissionError)

	# HRMS sends an unconditional PWA alert on insert when an approver is set.
	doc.leave_approver = staff.leave_approver if cint(doc.docstatus) or (
		state and needs_approver(workflow, state.state)
	) else None
	doc.department = staff.department
	doc.follow_via_email = 0
	for key, value in (("custom_staff_number", staff.employee_number), ("custom_staff_position", staff.designation)):
		if doc.meta.has_field(key):
			doc.set(key, value)


def active_approver(employee):
	approver = employee.leave_approver
	if approver and approver != employee.user_id and frappe.db.get_value("User", approver, "enabled"):
		return approver
	return None


def refresh_approver(doc, method=None):
	"""Reconcile outstanding decisions when HR changes the assigned approver."""
	if not doc.get_doc_before_save() or not doc.has_value_changed(APPROVER_FIELD) or not is_engine_enabled():
		return
	from dinext_common.workflow_approval.engine import reconcile_source

	approver = active_approver(doc)
	filters = {"employee": doc.name, "company": doc.company, "status": "Open", "docstatus": 0}
	for name in frappe.get_all(DOCTYPE, filters=filters, pluck="name", order_by="name"):
		request = frappe.get_doc(DOCTYPE, name, for_update=True)
		if request.docstatus or request.status != "Open":
			continue
		workflow = workflow_for(request)
		if not workflow or not needs_approver(workflow, request.get(workflow.workflow_state_field)):
			continue
		if request.leave_approver != approver:
			assign_approver(request, approver)
		reconcile_source(request, apply_automatic=False)


def assign_approver(request, approver):
	"""Keep HRMS sharing consistent when the designated approver changes."""
	from frappe.share import remove as remove_share
	from hrms.hr.utils import share_doc_with_approver

	previous = request.leave_approver
	request.db_set(APPROVER_FIELD, approver)
	if previous and previous != approver:
		remove_share(DOCTYPE, request.name, previous, flags={"ignore_permissions": True})
	if approver:
		share_doc_with_approver(request, approver)


def refresh_notice_period(doc, method=None):
	"""Reconcile date-sensitive transitions after a native reminder interval changes."""
	if (
		doc.document_type == DOCTYPE and doc.event in ("Days Before", "Days After")
		and doc.get_doc_before_save() and doc.has_value_changed("days_in_advance")
		and is_engine_enabled()
	):
		frappe.enqueue(reconcile_pending, enqueue_after_commit=True)


def reconcile_pending(*, company=None):
	"""Let Dinext recheck configured conditions even when no one saves the request."""
	from dinext_common.workflow_approval.engine import NoEligibleApproversError, reconcile_source
	from dinext_common.workflow_approval.scenarios.read import load_documents

	if not service.supports_doctype(DOCTYPE) or not any(map(supports_planning, service.workflow_records(DOCTYPE))):
		return
	filters = {"docstatus": 0, "status": "Open"}
	if company:
		filters["company"] = company
	while names := frappe.get_all(DOCTYPE, filters=filters, pluck="name", order_by="name", limit_page_length=200):
		documents = load_documents(DOCTYPE, names)
		_, contexts = service.read_contexts(DOCTYPE, documents)
		for name, context in contexts.items():
			workflow = context["workflow"]
			if not supports_planning(workflow):
				continue
			state = context["context"]["state"]
			if not state or not any(row.state == state and row.condition for row in workflow.transitions):
				continue
			frappe.db.savepoint("reconcile_leave_request")
			try:
				reconcile_source(documents[name], apply_automatic=False, preserve_stored_state=True)
			except NoEligibleApproversError as exc:
				frappe.db.rollback(save_point="reconcile_leave_request")
				frappe.logger().warning("%s", exc)
		filters = {**filters, "name": [">", names[-1]]}
