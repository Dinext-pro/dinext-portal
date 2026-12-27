"""Common filters and permission-checked native navigation for both leave widgets."""

import json

import frappe
from frappe import _
from frappe.desk.query_report import get_report_doc
from frappe.utils import cint
from frappe.utils.caching import request_cache

from dinext_common.dinext_dashboard import layouts
from dinext_common.record_access import selection
from dinext_common.workflow_approval.scenarios import service
from dinext_portal.portal import leave
from dinext_portal.portal.cabinets.merge_team_widgets import options as read_widget_options

REPORT = "Employee Leave Balance Summary"
NATIVE_STATUSES = ("Approved", "Open")
APPLICATION_FIELDS = ("name", "employee", "from_date", "to_date", "status", "docstatus")
DEFAULT_WIDGETS = (
	("My Cabinet", "cabinet-balance", "portal_balance", {}),
	("My Team", "team-leave", "portal_team_leave", {"range": "weeks"}),
)


def widget_options(row, defaults=None):
	raw = row.get("options")
	return {**(defaults or {}), **(raw if isinstance(raw, dict) else read_widget_options(row))}


def save_default_states(states):
	"""Seed the existing shared options without replacing an administrator's choices."""
	if not states:
		return
	for workspace, key, kind, defaults in DEFAULT_WIDGETS:
		if not frappe.db.exists("Workspace", workspace):
			continue
		layout = layouts.get_layout(workspace, layouts.PUBLIC)
		widgets = layouts.changes(layout)
		widget = widgets.get(key, {})
		if widget.get("kind", kind) != kind or any(widget.get(field) for field in ("source", "ref", "preset")):
			continue
		options = widget_options(widget, defaults)
		if not options.get("leave_states"):
			options["leave_states"] = list(dict.fromkeys(["Approved", *states]))
			widgets[key] = {**widget, "options": json.dumps(options, ensure_ascii=False)}
			layouts.write(workspace, layouts.PUBLIC, widgets, enabled=layout.enabled if layout else True)


@request_cache
def shared_states(workspace, key):
	layout = layouts.get_layout(workspace, layouts.PUBLIC)
	return selection(widget_options(layouts.changes(layout).get(key, {})).get("leave_states")) or ["Approved"]


@request_cache
def workflow_catalog():
	if not service.supports_doctype(leave.DOCTYPE):
		return []
	return [workflow for workflow in service.workflow_records(leave.DOCTYPE) if leave.supports_planning(workflow)]


def states_for_selector():
	return list(dict.fromkeys([
		*NATIVE_STATUSES, *(
			row.state for workflow in workflow_catalog() for row in workflow.states
			if row.update_field != "status" or row.update_value != "Cancelled"
		),
	]))


def settings(company, options, *, widget):
	types = options.get("leave_types")
	if types is None and options.get("leave_type"):
		types = [options["leave_type"]]
	types = selection(types)
	selected = selection(options.get("leave_states"))
	if types is None or selected is None:
		raise frappe.ValidationError(_("Select valid absence types and statuses."))
	states = selected or shared_states(*widget)
	filters = {"status": ["in", [state for state in states if state in NATIVE_STATUSES]]}
	phase_states = set(states) - set(NATIVE_STATUSES)
	if phase_states:
		filters["status"] = ["in", list(NATIVE_STATUSES)]
	if company:
		filters["company"] = company
	if types:
		filters["leave_type"] = ["in", types]
	return frappe._dict(filters=filters, types=types, states=set(states), phase_states=phase_states)


def application_fields():
	fields = {workflow.workflow_state_field for workflow in workflow_catalog()}
	if not fields:
		return list(APPLICATION_FIELDS)
	columns = frappe.get_meta(leave.DOCTYPE).get_valid_columns()
	return [*APPLICATION_FIELDS, *sorted(fields.intersection(columns) - set(APPLICATION_FIELDS))]


def decorate(rows):
	"""Make state and label available without exposing unrelated source fields."""
	for row in rows:
		# The query only selects approved and open requests. Use the native
		# document status if the role has no read access to HRMS's status field.
		if not row.get("status"):
			row.status = "Approved" if cint(row.docstatus) == 1 else "Open"
	catalog = workflow_catalog()
	if not catalog:
		for row in rows:
			row.stage = _(row.status)
		return
	open_names = [row.name for row in rows if row.status == "Open"]
	workflows = leave.request_workflows(open_names)
	for row in rows:
		workflow = workflows.get(row.name)
		if row.status == "Approved":
			# Completed processes may no longer be selected by their Activation Condition.
			states = {
				state.state for wf in catalog
				if (state := leave.state_row(wf, row.get(wf.workflow_state_field)))
				and cint(state.doc_status) == cint(row.docstatus)
			}
			if len(states) == 1:
				row.workflow_state = states.pop()
		elif leave.supports_planning(workflow):
			row.workflow_state = row.get(workflow.workflow_state_field)
			row.awaiting_approver = leave.needs_approver(workflow, row.workflow_state)
		row.stage = _(row.get("workflow_state") or row.status)


def applications(settings, filters, *, order_by="name asc", limit=0):
	from dinext_portal.portal.cabinets.data import read

	clauses = {**settings.filters, **filters}
	# Apply a database limit only when the native status clauses express the whole selection.
	rows = read(leave.DOCTYPE, application_fields(), clauses, order_by=order_by,
		limit=0 if settings.phase_states else limit)
	decorate(rows)
	if settings.phase_states:
		rows = [row for row in rows if matches_state(row, settings.states)]
	return rows[:limit] if limit else rows


def matches_state(row, states):
	return row.status in states or row.get("workflow_state") in states


def calendar_filters(settings, people):
	filters = {**settings.filters, "employee": people}
	if not settings.phase_states:
		return filters
	fields = {
		workflow.workflow_state_field for workflow in workflow_catalog()
		if any(row.state in settings.phase_states for row in workflow.states)
	}
	if len(fields) == 1 and not settings.states.intersection(NATIVE_STATUSES):
		return {**filters, fields.pop(): ["in", sorted(settings.phase_states)]}
	# Native Calendar accepts a conjunction of filters. Keep exact results if
	# selected states span independent fields or include a native HRMS status.
	return {**filters, "portal_leave_states": sorted(settings.states)}


def authorized_report():
	if "hrms" not in frappe.get_installed_apps() or not frappe.db.exists("Report", REPORT):
		return
	report = frappe.get_cached_doc("Report", REPORT)
	if (
		report.ref_doctype == "Employee" and report.module == "HR" and report.is_standard == "Yes"
		and report.report_type == "Script Report" and not report.disabled and report.is_permitted()
		and frappe.has_permission(report.ref_doctype, "report")
	):
		return get_report_doc(REPORT)


def report_access(target, check):
	if target.kind == "Report" and target.name == REPORT and check == "report_metadata":
		return bool(authorized_report())


def report_metadata():
	report = authorized_report()
	if not report:
		raise frappe.PermissionError
	if frappe.response.docs is None:
		frappe.response.docs = []
	frappe.response.docs.append({
		key: report.get(key) for key in (
			"doctype", "name", "is_standard", "ref_doctype", "report_name", "report_type",
			"filters", "reference_report", "prepared_report",
		)
	})


def _calendar_states(raw):
	states = selection(frappe.parse_json(raw) if isinstance(raw, str) else raw)
	if states is None:
		raise frappe.ValidationError(_("Select valid absence types and statuses."))
	return set(states)


def _visible_events(names, filters, states):
	if not names:
		return {}
	rows = frappe.get_list(
		leave.DOCTYPE, filters=[row[:4] for row in filters] + [
			["name", "in", list(names)], ["status", "in", list(NATIVE_STATUSES)],
		],
		fields=application_fields(), limit_page_length=0,
	)
	decorate(rows)
	return {row.name: row for row in rows if not states or matches_state(row, states)}


@frappe.whitelist()
def get_events(start, end, filters=None, portal_leave_states=None):
	"""HRMS adds department rows independently. Respect the requested employee and state selection."""
	from hrms.hr.doctype.leave_application.leave_application import get_events as native_events

	criteria = frappe.parse_json(filters or "[]")
	states = _calendar_states(portal_leave_states)
	events = native_events(start, end, frappe.as_json(criteria))
	if not states and not any(row[1] == "employee" for row in criteria):
		return events
	ids = {event["name"] for event in events if event.get("doctype") == leave.DOCTYPE}
	visible = _visible_events(ids, criteria, states)
	result = []
	for event in events:
		if event.get("doctype") != leave.DOCTYPE:
			result.append(event)
		elif row := visible.pop(event["name"], None):
			event["title"] += " · " + row.stage
			result.append(event)
	return result


@frappe.whitelist()
def saved_calendar_events(start, end, field_map, filters=None, fields=None, portal_leave_states=None):
	"""Apply the widget selection to the native saved Calendar View for its requested dates."""
	from frappe.desk.calendar import get_events as native_events

	states = _calendar_states(portal_leave_states)
	events = native_events(leave.DOCTYPE, start, end, field_map, filters, fields)
	if not states:
		return events
	visible = _visible_events({event.name for event in events}, [], states)
	return [event for event in events if event.name in visible]
