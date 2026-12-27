"""Portal integration with the installed Workflow engine and native HRMS records."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate

from dinext_portal.portal import leave, leave_native_settings, leave_setup, leave_upgrade
from dinext_portal.portal.cabinets import absences, data, widgets
from dinext_portal.portal.cabinets.registry import provider


def workflow(*, field="custom_stage", name="Company vacation", states=(), transitions=()):
	return frappe._dict(
		name=name, document_type=leave.DOCTYPE, workflow_state_field=field,
		states=[frappe._dict(row) for row in states],
		transitions=[frappe._dict(row) for row in (
			{"custom_approver_source": "Registered Source", "custom_approver_provider": leave.APPLICANT},
			*transitions,
		)],
	)


class TestLeaveWidgets(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self.employee = frappe._dict(name="E", company="C")
		self.workflow = workflow(states=({"state": "Editing"}, {"state": "Agreed"}, {"state": "Sent"}))

	def test_saved_type_and_renamed_workflow_states(self):
		widget = ("My Team", "team-leave")
		with patch.object(absences, "shared_states", return_value=["Approved", "Agreed"]):
			default = absences.settings("C", {"leave_type": "Annual"}, widget=widget)
			self.assertEqual(default.filters["leave_type"], ["in", ["Annual"]])
			self.assertEqual(default.states, {"Approved", "Agreed"})
			self.assertEqual(absences.calendar_filters(default, "E")["portal_leave_states"], ["Agreed", "Approved"])
			selected = absences.settings("C", {
				"leave_types": ["Annual", "Study", "Annual"], "leave_states": ["Agreed", "Sent"],
			}, widget=widget)
			with patch.object(absences, "workflow_catalog", return_value=[self.workflow]):
				link = absences.calendar_filters(selected, "E")
				self.assertEqual(link["custom_stage"], ["in", ["Agreed", "Sent"]])
			self.assertEqual(selected.types, ["Annual", "Study"])
			self.assertFalse(absences.settings("C", {"leave_type": "Annual", "leave_types": []}, widget=widget).types)
			with self.assertRaises(frappe.ValidationError):
				absences.settings("C", {"leave_states": "untrusted"}, widget=widget)

	def test_personal_balance_uses_the_date_and_only_filters_allocations_by_type(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("HRMS")
		future = getdate().year + 1
		allocations = {"Annual": {"remaining_leaves": 15.5}, "Study": {"remaining_leaves": 10}}
		with (
			patch.object(widgets, "actor", return_value=self.employee),
			patch.object(absences, "workflow_catalog", return_value=[self.workflow]),
			patch("hrms.hr.doctype.leave_application.leave_application.get_leave_details",
				return_value={"leave_allocation": allocations}) as details,
			patch.object(data, "read", return_value=[]) as applications,
			patch.object(absences, "authorized_report", return_value=True),
			patch.object(widgets.HubAccess, "card_route", return_value="/app/query-report"),
			patch.object(frappe, "has_permission", return_value=True),
		):
			result = widgets.leave_balance("My Cabinet", {
				"year": future, "leave_types": ["Annual"], "leave_states": ["Approved"],
			})
			details.assert_called_once_with("E", date(future, 1, 1))
			self.assertEqual([row["days"] for row in result["balances"]], [15.5])
			self.assertEqual(result["balance_link"]["filters"], {
				"employee": "E", "company": "C", "date": f"{future}-01-01",
			})
			self.assertEqual(result["links"][0]["filters"], {"employee": "E"})
			calendar = result["schedule_link"]
			self.assertEqual(calendar["parts"], ["List", leave.DOCTYPE, "Calendar", "default"])
			self.assertEqual(calendar["filters"]["employee"], "E")
			self.assertEqual(calendar["filters"]["status"], ["in", ["Approved"]])
			self.assertEqual(calendar["filters"], {
				k: v for k, v in applications.call_args.args[2].items() if k != "from_date"
			})

	def test_team_report_does_not_inherit_personal_filters_or_elevate_access(self):
		with (
			patch.object(widgets, "actor", return_value=self.employee),
			patch.object(widgets, "team", return_value={"EMP": {}}),
			patch.object(absences, "workflow_catalog", return_value=[self.workflow]),
			patch.object(data, "leave_rows", return_value=[]),
			patch.object(absences, "authorized_report", return_value=True) as allowed,
			patch.object(widgets.HubAccess, "card_route", return_value="/app/query-report"),
		):
			self.assertEqual(widgets.team_leave("", {})["balance_link"]["filters"], {"company": "C"})
			allowed.return_value = None
			self.assertIsNone(widgets.team_leave("", {})["balance_link"])
			with self.assertRaises(frappe.PermissionError):
				absences.report_metadata()

	def test_calendar_excludes_unselected_department_events_and_preserves_holidays(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("HRMS")
		criteria = [[leave.DOCTYPE, "employee", "=", "E", False]]
		events = [
			{"name": "L1", "doctype": leave.DOCTYPE, "title": "Person"},
			{"name": "L2", "doctype": leave.DOCTYPE, "title": "Other"},
			{"name": "L1", "doctype": leave.DOCTYPE, "title": "Duplicate"},
			{"name": "Holiday", "doctype": "Holiday", "title": "Holiday"},
		]
		with (
			patch.object(absences, "application_fields", return_value=["name", "status", "custom_stage"]),
			patch.object(leave, "request_workflows", return_value={"L1": self.workflow}),
			patch("hrms.hr.doctype.leave_application.leave_application.get_events", return_value=events),
			patch.object(absences, "workflow_catalog", return_value=[self.workflow]),
			patch.object(frappe, "get_list", return_value=[frappe._dict(name="L1", custom_stage="Agreed", status="Open")]) as read,
		):
			result = absences.get_events("2027-01-01", "2027-01-31", frappe.as_json(criteria))
			self.assertEqual([item["name"] for item in result], ["L1", "Holiday"])
			self.assertIn("Agreed", result[0]["title"])
			query = next(call for call in read.call_args_list if call.args and call.args[0] == leave.DOCTYPE)
			self.assertEqual(query.kwargs["filters"][0], criteria[0][:4])

	def test_calendar_matches_combined_native_and_workflow_states(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("HRMS")
		criteria = [[leave.DOCTYPE, "employee", "=", "E", False]]
		events = [{"name": key, "doctype": leave.DOCTYPE, "title": key} for key in ("A", "B", "C")]
		rows = [
			frappe._dict(name="A", status="Approved"),
			frappe._dict(name="B", status="Open", custom_stage="Agreed"),
			frappe._dict(name="C", status="Open", custom_stage="Editing"),
		]
		with (
			patch("hrms.hr.doctype.leave_application.leave_application.get_events", return_value=events),
			patch.object(absences, "workflow_catalog", return_value=[self.workflow]),
			patch.object(absences, "application_fields", return_value=["name", "status", "custom_stage"]),
			patch.object(leave, "request_workflows", return_value={"B": self.workflow, "C": self.workflow}),
			patch.object(frappe, "get_list", return_value=rows),
		):
			result = absences.get_events(
				"2027-01-01", "2027-01-31", frappe.as_json(criteria), '["Approved","Agreed"]',
			)
			self.assertEqual([item["name"] for item in result], ["A", "B"])

	def test_two_widgets_share_selectors(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("HRMS")
		config = provider()
		widgets_by_kind = config["types"]
		for kind in ("portal_team_leave", "portal_balance"):
			fields = {field["fieldname"]: field for field in widgets_by_kind[kind]["fields"]}
			for key in ("leave_types", "leave_states"):
				self.assertEqual(fields[key]["fieldtype"], "MultiSelectList")
			self.assertEqual(fields["calendar_view"]["options"], "Calendar View")
			self.assertEqual(fields["leave_types"]["legacy_option"], "leave_type")

	def test_existing_open_records_are_protected_and_closed_history_is_untouched(self):
		old = frappe._dict(company="C", creation="2019-01-01", status="Approved")
		doc = frappe._dict(company="C", status="Approved", get_doc_before_save=lambda: old)
		with patch.object(leave, "workflow_for", side_effect=lambda source: (
			self.workflow if source.status == "Open" else None
		)), patch.object(frappe.db, "get_value") as lookup:
			leave.validate(doc)
			lookup.assert_not_called()
			old.status = doc.status = "Open"
			lookup.return_value = None
			with self.assertRaises(frappe.ValidationError):
				leave.validate(doc)
			self.assertEqual(lookup.call_args.args[0], "Employee")

	def test_desk_projects_approver_only_for_saved_applicant_forms(self):
		doc = frappe._dict(
			employee="E", company="C", owner="staff", status="Open", custom_stage="Editing",
			name="L", creation="2019-01-01",
		)
		with (
			patch.object(leave, "workflow_for", return_value=self.workflow),
			patch.object(frappe.db, "get_value", return_value="lead") as lookup,
			patch.object(frappe, "get_cached_value", return_value="Manager"),
			patch.dict(frappe.session, user="staff"),
		):
			for change in ({"owner": "peer"}, {"name": None},
					{"status": "Cancelled"}, {"leave_approver": "existing"}):
				leave.load_applicant_approver(frappe._dict({**doc, **change}))
			lookup.assert_not_called()
			leave.load_applicant_approver(doc)
			lookup.assert_called_once_with("Employee", {
				"name": "E", "company": "C", "user_id": "staff", "status": "Active",
			}, "leave_approver")
			self.assertEqual((doc.leave_approver, doc.leave_approver_name), ("lead", "Manager"))

	def test_protected_status_only_comes_from_the_authorized_decision(self):
		from dinext_common.workflow_approval.scenarios import compat

		self.workflow.states = [
			frappe._dict(state="Sent", allow_edit="Restricted"),
			frappe._dict(state="Employee Withdrew", update_field="status", update_value="Cancelled"),
		]
		old = frappe._dict(
			company="C", employee="E", creation="2026-01-02", custom_stage="Sent",
			owner="staff", status="Open", leave_type="Annual",
		)
		doc = frappe._dict(old)
		doc.update(
			get_doc_before_save=lambda: old, docstatus=0, custom_stage="Employee Withdrew",
			meta=frappe._dict(has_field=lambda key: False),
		)
		staff = frappe._dict(company="C", user_id="staff", leave_approver="lead", status="Active")
		with (
			patch.dict(frappe.session, user="staff"),
			patch.object(leave, "workflow_for", return_value=self.workflow),
			patch.object(frappe, "get_cached_doc", return_value=self.workflow),
			patch.object(frappe, "get_roles", return_value=["Employee"]),
			patch.object(frappe.db, "get_value", side_effect=lambda dt, *a, **kw: staff if dt == "Employee" else 1),
			patch.object(compat, "is_authorized_finalization", return_value=False) as authorized,
			patch.object(compat, "transition_execution", return_value=frappe._dict(workflow=self.workflow.name)),
		):
			with self.assertRaises(frappe.PermissionError):
				leave.validate(doc)
			self.assertEqual(doc.status, "Open")
			authorized.return_value = True
			leave.validate(doc)
			self.assertEqual(doc.status, "Cancelled")

	def test_reminder_uses_applicant_language_at_delivery(self):
		doc = frappe._dict(owner="applicant")

		def lookup(doctype, name, field):
			self.assertEqual((doctype, name, field), ("User", doc.owner, "language"))
			return language

		context = {"doc": doc, "frappe": {"db": {"get_value": lookup}}}
		for language in ("en", "ru"):
			for template, source in (
				(leave_setup.REMINDER_TITLE, "Confirm leave dates"),
				(leave_setup.REMINDER_BODY, "Confirm your planned leave dates in the application."),
			):
				expected = frappe._(source, lang=language)
				self.assertEqual(frappe.render_template(template, context), expected)

	def test_conditions_use_the_site_date_and_notice_setting(self):
		from frappe.model.workflow import is_transition_condition_satisfied

		def transitions(days, horizon, source, who, kind="Annual"):
			doc = frappe._dict(
				leave_type=kind, from_date=add_days(getdate(), days), owner="staff", leave_approver="lead",
			)
			def lookup(dt, *args, **kwargs):
				return horizon if dt == "Notification" else "lead"

			with patch.object(frappe.db, "get_value", side_effect=lookup), patch.dict(frappe.session, user=who):
				return {
					t["action"] for t in leave_setup._transitions(["Annual"], "Notice", "Employee", "Approver")
					if t["state"] == source and is_transition_condition_satisfied(frappe._dict(t), frappe._dict(as_dict=lambda: doc))
				}

		self.assertIn("Request Leave Plan Approval", transitions(14, 14, leave_setup.DRAFT, "staff"))
		self.assertNotIn("Request Leave Plan Approval", transitions(13, 14, leave_setup.DRAFT, "staff"))
		self.assertNotIn("Request Leave Plan Approval", transitions(60, 14, leave_setup.DRAFT, "staff", "Other"))
		for days, horizon, action in ((14, 14, "Approve Leave Plan"), (13, 14, "Approve and Submit Leave"),
				(13, 10, "Approve Leave Plan")):
			self.assertEqual(transitions(days, horizon, leave_setup.PENDING, "lead"),
				{action, "Return Leave for Revision"})
		self.assertIn("Request Final Approval", transitions(30, 14, leave_setup.REVISION, "staff"))
		self.assertIn("Confirm Leave Dates", transitions(4, 14, leave_setup.AGREED, "staff"))


class TestSiteLeavePlanning(FrappeTestCase):
	def test_only_revision_and_withdrawal_are_optional_destinations(self):
		states = leave_setup._states("Employee", "Approver")
		optional = {row["state"] for row in states if row["is_optional_state"]}
		self.assertEqual(optional, {"Leave Revision Requested", "Leave Withdrawn"})

		transitions = list(leave_setup._transitions(["Annual"], "Notice", "Employee", "Approver"))
		for stage in (leave_setup.PENDING, leave_setup.FINAL):
			required_roles = {
				row["allowed"] for row in transitions
				if row["state"] == stage and row["next_state"] not in optional
			}
			self.assertEqual(required_roles, {"Approver"})

	def test_planned_direct_and_revised_routes_have_one_final_decision(self):
		rows = list(leave_setup._transitions(["Annual"], "Notice", "Employee", "Approver"))
		final = "Leave Pending Approval"
		self.assertEqual({row["action"] for row in rows if row["next_state"] == final}, {
			"Confirm Leave Dates", "Request Unplanned Leave", "Request Final Approval",
		})
		self.assertCountEqual([row["action"] for row in rows if row["state"] == final], [
			"Approve and Submit Leave", "Return Leave for Revision", "Revise Leave Dates", "Withdraw Leave Request",
		])
		for row in rows:
			self.assertEqual(leave.recheck_applicant(row), row["allowed"] == "Employee")
			self.assertEqual(bool(row["custom_comment_is_required"]), row["action"] == "Return Leave for Revision")

	def test_upgrade_removes_only_generated_cutoffs(self):
		start = "2026-06-01 12:34:56"
		check = f"frappe.utils.get_datetime(doc.creation) >= frappe.utils.get_datetime({start!r})"
		scope = "doc.company == 'Example' and "
		status = "doc.status == 'Open'"
		activation = f"{scope}(not doc.creation or {check}) and {status}"
		reminder = f"{scope}(doc.stage == 'Agreed' and {status} and doc.creation and {check})"
		self.assertEqual(leave_upgrade._remove_cutoff(activation, start), scope + status)
		self.assertEqual(leave_upgrade._remove_cutoff(reminder, start), f"{scope}(doc.stage == 'Agreed' and {status})")
		self.assertEqual(leave_upgrade._remove_cutoff(activation, "other"), activation)
		self.assertEqual(leave_upgrade._remove_cutoff(status, start), status)

	def test_upgrade_preserves_custom_rules_and_saved_widget_filters(self):
		first, second = leave_upgrade._OLD_FINAL
		workflow = frappe.get_doc({
			"doctype": "Workflow", "states": [{"state": key} for key in (first, second)],
			"transitions": [
				{"state": "Draft", "next_state": second},
				{"state": first, "action": "Approve", "next_state": "Done", "allowed": "Manager"},
				{"state": second, "action": "Approve", "next_state": "Done", "allowed": "HR"},
			],
		})
		for index, row in enumerate(workflow.states):
			row.name = str(index)
		profile = dict(visible=["0", "1", "2"], decisions=["0", "1"], editable=["3"])
		self.assertFalse(leave_upgrade._combine_final(workflow, profile))
		workflow.transitions[-1].allowed = "Manager"
		with patch.object(frappe.db, "exists", return_value=True):
			self.assertTrue(leave_upgrade._combine_final(workflow, profile))
			self.assertFalse(leave_upgrade._combine_final(workflow, profile))
		self.assertEqual(profile, dict(visible=["0", "2"], decisions=["0"], editable=["3"], final="0"))
		self.assertEqual([(t.state, t.next_state) for t in workflow.transitions], [
			("Draft", leave_setup.FINAL), (leave_setup.FINAL, "Done"),
		])
		options = {"leave_states": ["Custom", second, first], "leave_types": ["Annual"]}
		for value in (frappe.as_json(options), options):
			widget = {"options": value}
			self.assertTrue(leave_upgrade._merge_filter(widget))
			self.assertFalse(leave_upgrade._merge_filter(widget))
			self.assertEqual(frappe.parse_json(widget["options"]), {
				"leave_states": ["Custom", leave_setup.FINAL], "leave_types": ["Annual"],
			})

	def test_new_company_is_selected_by_native_workflow_order(self):
		shared = workflow(name="Default")
		local = workflow(name="Company Workflow")
		shared.custom_activation_condition = leave_setup.activation_condition(None)
		local.custom_activation_condition = leave_setup.activation_condition("C")
		with patch.object(leave.service, "is_ready", return_value=True), patch.object(
			leave.service, "_definitions", return_value=[local, shared],
		):
			local.custom_selection_order = 1
			shared.custom_selection_order = 2
			self.assertTrue(leave.selects_planning({"company": "C"}))
			self.assertEqual(leave.service.select_workflow(
				frappe._dict(doctype=leave.DOCTYPE, company="New company", status="Open"),
			).name, shared.name)
			self.assertEqual(leave.service.select_workflow(
				frappe._dict(doctype=leave.DOCTYPE, company="C", status="Open"),
			).name, local.name)

	def test_repeat_site_setup_keeps_edited_settings(self):
		configured = workflow()
		with (
			patch.object(frappe, "only_for"),
			patch.object(leave_setup, "is_engine_enabled", return_value=True),
			patch.object(frappe, "get_installed_apps", return_value=["hrms"]),
			patch.object(frappe.db, "get_value", return_value=configured.name),
			patch.object(frappe, "get_doc", return_value=configured),
			patch.object(frappe.db, "set_global") as write,
		):
			self.assertEqual(leave_setup.configure_site(["New type"], notice_days=7), configured.name)
			write.assert_not_called()
			with self.assertRaises(frappe.ValidationError):
				leave_setup.configure("", ["New type"])

	def test_reconcile_uses_running_workflow_and_leaves_unrelated_requests_alone(self):
		managed = workflow(transitions=({"state": "Awaiting lead", "condition": "doc.from_date"},))
		legacy = frappe._dict(transitions=[])
		documents = {"L": {"id": "L"}, "Other": {"id": "Other"}}
		contexts = {
			"L": {"workflow": managed, "context": {"state": "Awaiting lead"}},
			"Other": {"workflow": legacy, "context": {"state": "Draft"}},
		}
		with (
			patch.object(leave.service, "supports_doctype", return_value=True),
			patch.object(leave.service, "workflow_records", return_value=[managed, legacy]),
			patch.object(leave.service, "read_contexts", return_value=(True, contexts)),
			patch("dinext_common.workflow_approval.scenarios.read.load_documents", return_value=documents),
			patch.object(frappe, "get_all", side_effect=[list(documents), []]) as requests,
			patch("dinext_common.workflow_approval.engine.reconcile_source") as reconcile,
		):
			leave.reconcile_pending(company="C")
			filters = [call.kwargs["filters"] for call in requests.call_args_list]
			scope = {"company": "C", "status": "Open", "docstatus": 0}
			self.assertEqual(filters, [scope, {**scope, "name": [">", "Other"]}])
			reconcile.assert_called_once_with(documents["L"], apply_automatic=False, preserve_stored_state=True)

	def test_reconciliation_continues_when_one_request_has_no_approver(self):
		from dinext_common.workflow_approval.engine import NoEligibleApproversError

		wf = workflow(transitions=({"state": "Waiting", "condition": "doc.from_date"},))
		docs = {"Missing approver": {}, "Ready": {}}
		contexts = {name: {"workflow": wf, "context": {"state": "Waiting"}} for name in docs}
		missing = NoEligibleApproversError({
			"doctype": leave.DOCTYPE, "name": "Missing approver", "workflow": wf.name,
			"state": "Waiting", "transitions": [],
		})
		with (
			patch.object(leave.service, "supports_doctype", return_value=True),
			patch.object(leave.service, "workflow_records", return_value=[wf]),
			patch.object(leave.service, "read_contexts", return_value=(True, contexts)),
			patch("dinext_common.workflow_approval.scenarios.read.load_documents", return_value=docs),
			patch.object(frappe, "get_all", side_effect=[list(docs), []]),
			patch.object(frappe.db, "savepoint"),
			patch.object(frappe.db, "rollback") as rollback,
			patch.object(frappe, "logger"),
			patch("dinext_common.workflow_approval.engine.reconcile_source",
				side_effect=[missing, None]) as reconcile,
		):
			leave.reconcile_pending()
			rollback.assert_called_once_with(save_point="reconcile_leave_request")
			self.assertEqual(reconcile.call_count, 2)

	def test_timeline_uses_actual_states_and_one_current_style_lookup(self):
		options = frappe._dict(filters={}, types=[], phase_states=set(), states={"Open"})
		wf = workflow(field="custom_phase", transitions=({
			"state": "Review", "custom_approver_source": "User Field", "custom_approver_field": "leave_approver",
		},))
		now = getdate()
		periods = [frappe._dict(name=f"L{i}", employee="E", from_date=now, to_date=now, status="Open",
			custom_phase=state) for i, state in enumerate(["New label", "Review", "Extra"])]
		with (
			patch.object(absences, "workflow_catalog", return_value=[wf]),
			patch.object(absences, "application_fields", return_value=[]),
			patch.object(leave, "request_workflows", return_value={row.name: wf for row in periods}),
			patch("dinext_portal.portal.staff_records.leave_periods", return_value=[]),
			patch.object(data, "read", return_value=periods),
			patch.object(data, "employee_photos", return_value={}),
			patch("dinext_common.boot.workflow_state_styles", return_value={
				"New label": "Success", "Review": "Success",
			}) as styles,
		):
			row, = data.leave_rows({"E": frappe._dict(employee_name="Person")}, now, now, settings=options)
			styles.assert_called_once_with()
			self.assertEqual(
				[(period["workflow_state"], period["workflow_style"]) for period in row["periods"]],
				[("New label", "Success"), ("Review", "Success"), ("Extra", None)],
			)
			styles.return_value = {"Extra": "Info"}
			row, = data.leave_rows({"E": frappe._dict(employee_name="Person")}, now, now, settings=options)
			self.assertEqual(row["periods"][-1]["workflow_style"], "Info")
			self.assertIsNone(row["periods"][0]["workflow_style"])

	def test_approver_change_reconciles_only_open_decisions(self):
		if "hrms" not in frappe.get_installed_apps():
			self.skipTest("HRMS")
		employee = frappe._dict(name="E", company="C", leave_approver="new",
			get_doc_before_save=lambda: True, has_value_changed=lambda field: field == "leave_approver")
		config = workflow(field="phase", transitions=({
			"state": "Review", "custom_approver_source": "User Field", "custom_approver_field": "leave_approver",
		},))
		saved = []
		doc = frappe._dict(docstatus=0, status="Open", phase="Review", leave_approver="old",
			db_set=lambda field, value: saved.append((field, value)))
		with (
			patch.object(leave, "workflow_for", return_value=config),
			patch.object(leave, "is_engine_enabled", return_value=True),
			patch("frappe.share.remove") as remove,
			patch.object(frappe.db, "get_value", return_value=1),
			patch("hrms.hr.utils.share_doc_with_approver") as share,
			patch.object(frappe, "get_all", return_value=["L"]) as read,
			patch.object(frappe, "get_doc", return_value=doc),
			patch("dinext_common.workflow_approval.engine.reconcile_source") as reconcile,
		):
			leave.refresh_approver(employee)
			self.assertEqual(read.call_args.kwargs["filters"]["status"], "Open")
			remove.assert_called_once_with(leave.DOCTYPE, doc.name, "old", flags={"ignore_permissions": True})
			self.assertNotIn("creation", read.call_args.kwargs["filters"])
			self.assertEqual(saved, [("leave_approver", "new")])
			share.assert_called_once_with(doc, "new")
			reconcile.assert_called_once_with(doc, apply_automatic=False)
			doc.docstatus = 1
			leave.refresh_approver(employee)
			self.assertEqual(reconcile.call_count, 1)

	def test_native_notice_change_enqueues_reconciliation_after_commit(self):
		doc = frappe._dict(document_type=leave.DOCTYPE, event="Days Before", days_in_advance=7,
			get_doc_before_save=lambda: True, has_value_changed=lambda field: field == "days_in_advance")
		with patch.object(leave, "is_engine_enabled", return_value=True), patch.object(frappe, "enqueue") as enqueue:
			leave.refresh_notice_period(doc)
			enqueue.assert_called_once_with(leave.reconcile_pending, enqueue_after_commit=True)
			doc.event = "Save"
			leave.refresh_notice_period(doc)
			self.assertEqual(enqueue.call_count, 1)

	def test_removes_legacy_value_only_after_copying_native_settings(self):
		wf = workflow(states=(
			{"name": "draft-id", "state": "Author's draft", "doc_status": "0", "allow_edit": "Staff"},
			{"name": "plan-id", "state": "Booked provisionally", "doc_status": "0", "allow_edit": "Staff"},
			{"name": "posted-id", "state": "Posted", "doc_status": "1", "allow_edit": "HR"},
		))
		legacy = frappe._dict(defvalue=frappe.as_json({"": {
			"workflow": wf.name, "reminder": "Staff confirmation",
			"visible": ["plan-id", "posted-id"], "editable": ["draft-id"],
		}}))
		with (
			patch.object(frappe, "get_installed_apps", return_value=["hrms"]),
			patch.object(frappe.db, "get_value", side_effect=[legacy, None]),
			patch.object(frappe, "get_doc", return_value=wf),
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(leave_native_settings, "save_default_states") as defaults,
			patch.object(frappe.db, "set_value") as set_value,
			patch.object(frappe, "clear_document_cache"),
			patch.object(frappe, "clear_cache"),
			patch.object(frappe.defaults, "clear_default") as clear_default,
		):
			leave_native_settings.execute()
			leave_native_settings.execute()
			defaults.assert_called_once_with(["Booked provisionally", "Posted"])
			set_value.assert_called_once_with(
				"Workflow Document State", "plan-id", "allow_edit", "Administrator", update_modified=False,
			)
			clear_default.assert_called_once_with(leave_upgrade.LEGACY_KEY, parent="__global")
