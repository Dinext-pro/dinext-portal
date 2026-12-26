"""Dinext Portal integrations with Frappe and the shared Dinext engines."""

app_name = "dinext_portal"
app_title = "Dinext Portal"
app_publisher = "Dinext"
app_description = "Corporate workspaces, publications and employee services"
app_license = "GNU General Public License (v3)"
app_email = "info@dinext.ru"
required_apps = ["dinext_common"]

before_install = "dinext_portal.install.before_install"
after_install = "dinext_portal.install.after_install"
after_sync = ["dinext_portal.install.after_sync"]
before_migrate = ["dinext_portal.portal.cabinets.migration.migrate_legacy_workspaces"]
after_migrate = ["dinext_portal.install.provision"]
setup_wizard_complete = "dinext_portal.portal.welcome_article.complete_setup"

app_include_css = ["dinext-portal.bundle.css"]
app_include_js = ["dinext-portal-announcement.bundle.js", "/assets/dinext_portal/js/desk_attendance.js"]
doctype_calendar_js = {"Leave Application": "public/js/portal/leave_calendar.js"}
extend_bootinfo = [
	"dinext_portal.portal.announcements.add_to_boot",
	"dinext_portal.portal.attendance.add_to_boot",
]
scheduler_events = {"cron": {"* * * * *": ["dinext_portal.portal.delivery.dispatch_due"]}}
dinext_settings_workspace_children = ["Corporate Portal"]
dinext_dashboard_providers = [
	"dinext_portal.portal.settings_workspace.provider",
	"dinext_portal.portal.cabinets.registry.provider",
	"dinext_portal.portal.editorial.provider",
	"dinext_portal.portal.company_workspace.provider",
]
dinext_dashboard_target_access = [
	"dinext_portal.portal.news_reports.report_access",
	"dinext_portal.portal.attendance.report_access",
]
doc_events = {"File": {"before_validate": "dinext_portal.portal.news_cover.validate_file"}}
has_permission = {"File": ["dinext_portal.portal.news_cover.file_permission"]}
final_has_permission = {"File": ["dinext_portal.portal.news_cover.file_permission"]}
permission_query_conditions = {"File": ["dinext_portal.portal.news_cover.file_query"]}
final_permission_query_conditions = {"File": ["dinext_portal.portal.news_cover.file_query"]}
override_doctype_class = {}
override_whitelisted_methods = {}
auth_hooks = []

workflow_approval_candidate_sources = {"Corporate News": ["Corporate News Author"]}
workflow_approval_domain_handlers = {
	"Corporate News": {
		"before_apply": "dinext_portal.portal.news.before_apply",
		"apply_native": "dinext_portal.portal.news.apply_native",
		"resolve_approvers": "dinext_portal.portal.news.resolve_approvers",
		"filter_native_transitions": "dinext_portal.portal.news.filter_native_transitions",
	},
}

for _doctype, _document_handler, _list_handler in (
	("Corporate News", "news.article_permission", "news.article_query"),
	("Publication Rating", "news.rating_permission", "news.rating_query"),
	("Comment", "news_discussion.comment_permission", "news_discussion.comment_query"),
):
	_permission_handler = f"dinext_portal.portal.{_document_handler}"
	_query_handler = f"dinext_portal.portal.{_list_handler}"
	has_permission[_doctype] = _permission_handler
	final_has_permission[_doctype] = _permission_handler
	permission_query_conditions[_doctype] = _query_handler
	final_permission_query_conditions[_doctype] = _query_handler

final_has_permission["Workspace"] = "dinext_portal.portal.editorial.workspace_permission"

override_doctype_class["Comment"] = "dinext_portal.portal.news_discussion.NewsDiscussionComment"
override_whitelisted_methods.update({
	"frappe.desk.search.get_link_title": "dinext_portal.portal.publication_catalog.get_link_title",
	"frappe.desk.desktop.get_workspace_sidebar_items": "dinext_portal.portal.editorial.get_workspace_sidebar_items",
	"frappe.desk.desktop.get_desktop_page": "dinext_portal.portal.editorial.get_desktop_page",
	"frappe.desk.form.load.getdoc": "dinext_portal.portal.news_discussion.getdoc",
	"frappe.desk.form.load.get_docinfo": "dinext_portal.portal.news_discussion.get_docinfo",
	"frappe_comment_xt.overrides.whitelist.comment.get_all_replies":
		"dinext_portal.portal.news_discussion.get_all_replies",
})
for _doctype, _event, _handler in (
	("DocShare", "validate", "dinext_portal.portal.news.prevent_feedback_sharing"),
	("Notification Log", "before_insert", "dinext_portal.portal.news_discussion.validate_mention_delivery"),
):
	_events = doc_events.setdefault(_doctype, {})
	_handlers = _events.get(_event, [])
	_events[_event] = [*([_handlers] if isinstance(_handlers, str) else _handlers), _handler]

standard_queries = {"Publication Kind": "dinext_portal.portal.publication_catalog.search_kinds"}

_portal_document_events = doc_events.setdefault("*", {})
for _event, _handler in (
	("validate", "dinext_portal.portal.announcements.validate_period"),
	("validate_share", "dinext_portal.portal.announcements.prevent_sharing"),
):
	_handlers = _portal_document_events.get(_event, [])
	_portal_document_events[_event] = [*([_handlers] if isinstance(_handlers, str) else _handlers), _handler]
for _event in ("on_update", "after_delete", "on_cancel", "after_rename"):
    _handlers = _portal_document_events.get(_event, [])
    if isinstance(_handlers, str):
        _handlers = [_handlers]
    _portal_document_events[_event] = [
        *_handlers,
        "dinext_portal.portal.announcements.on_source_change",
    ]

_staff_records = "dinext_portal.portal.staff_records."
auth_hooks.append(_staff_records + "guard_certificate_download")
_staff_search = _staff_records + "portal_search"
portal_search_providers = [_staff_search]
portal_search_provider_info = [{
	"method": _staff_search,
	"label": "Staff directory and portal materials",
	"application": "dinext_portal",
	"mode": "Full Text",
}]
for _doctype in ("Contact", "Document", "Event"):
	permission_query_conditions[_doctype] = _staff_records + _doctype.lower() + "_query_condition"
	has_permission[_doctype] = _staff_records + "document_permission"
	_events = doc_events.setdefault(_doctype, {})
	for _event in ("validate", "on_trash"):
		_events[_event] = _staff_records + "guard_storage"
for _doctype, _handler in (("DocShare", "guard_share"), ("File", "guard_file")):
	_events = doc_events.setdefault(_doctype, {})
	for _event in ("validate", "on_trash"):
		_handler_before = _events.get(_event, [])
		_events[_event] = [
			*([_handler_before] if isinstance(_handler_before, str) else _handler_before),
			_staff_records + _handler,
		]
for _file_permissions in (has_permission, final_has_permission):
	_file_permission = _file_permissions.get("File", [])
	_file_permissions["File"] = [
		*([_file_permission] if isinstance(_file_permission, str) else _file_permission),
		_staff_records + "certificate_file_permission",
	]
_leave_events = doc_events.setdefault("Leave Application", {})
for _event in ("on_submit", "before_cancel"):
	_handler_before = _leave_events.get(_event, [])
	_leave_events[_event] = [
		*([_handler_before] if isinstance(_handler_before, str) else _handler_before),
		_staff_records + "sync_leave_application",
	]
override_whitelisted_methods["frappe.desk.doctype.event.event.get_events"] = _staff_records + "calendar_events"

# Opt-in absence planning. All decisions run through the existing Workflow Task engine.
workflow_approval_candidate_sources["Leave Application"] = ["Leave Applicant"]
workflow_approval_domain_handlers["Leave Application"] = {
	"resolve_approvers": "dinext_portal.portal.leave.resolve_applicant",
	"recheck_transition_candidates": "dinext_portal.portal.leave.recheck_applicant",
}
doc_events.setdefault("Employee", {}).setdefault("on_update", []).append(
	"dinext_portal.portal.leave.refresh_approver"
)
doc_events.setdefault("Notification", {}).setdefault("on_update", []).append(
	"dinext_portal.portal.leave.refresh_notice_period"
)
_leave_events["onload"] = "dinext_portal.portal.leave.load_applicant_approver"
_leave_events["before_validate"] = "dinext_portal.portal.leave.validate"
scheduler_events.setdefault("hourly", []).append("dinext_portal.portal.leave.reconcile_pending")
dinext_dashboard_target_access.append("dinext_portal.portal.cabinets.absences.report_access")
override_whitelisted_methods["hrms.hr.doctype.leave_application.leave_application.get_events"] = (
	"dinext_portal.portal.cabinets.absences.get_events"
)

# Preserve old Desk links without exposing arbitrary dotted paths.
for _method in (
	"announcements.current",
	"attendance.record_visit",
	"attendance.status_card",
	"attendance.today_card",
	"attendance.week_card",
	"cabinets.absences.get_events",
	"editorial.get_workspace_sidebar_items",
	"editorial.get_desktop_page",
	"editorial.get_published_articles_page",
	"news_discussion.getdoc",
	"news_discussion.get_docinfo",
	"news_discussion.get_all_replies",
	"news_ratings.get_article_feedback",
	"news_reports.record_opening",
	"news_reports.calendar_events",
	"organization_chart.get_chart",
	"organization_chart.get_filter_options",
	"organization_chart.get_employee_context",
	"publication_catalog.get_link_title",
	"publication_catalog.search_kinds",
	"staff_records.calendar_events",
	"staff_records.list_records",
	"staff_records.read_record",
	"staff_records.save_record",
	"staff_records.approve_leave",
	"staff_records.download_certificate",
	"staff_records.upload_attachment",
):
	override_whitelisted_methods["dinext_common.portal." + _method] = "dinext_portal.portal." + _method
