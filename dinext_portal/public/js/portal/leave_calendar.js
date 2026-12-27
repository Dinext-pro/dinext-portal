// Desk asks for a saved-view picker even when the user opened the built-in calendar.
// Leave the HRMS calendar and all other document types on their standard paths.
(() => {
	const selector = frappe.views.ListViewSelect?.prototype;
	if (!selector?.get_calendars || selector.get_calendars.dinextLeave || frappe.model.can_read("Calendar View")) return;
	const getCalendars = selector.get_calendars;
	selector.get_calendars = function (...args) {
		if (this.doctype === "Leave Application" && !frappe.model.can_read("Calendar View")) {
			return Promise.resolve();
		}
		return getCalendars.apply(this, args);
	};
	selector.get_calendars.dinextLeave = true;
})();

// Keep the widget selection on the active view as the user changes months.
// The saved view still uses its native date, title and permissions.
(() => {
	const view = frappe.views.CalendarView?.prototype;
	if (!view || view.before_refresh.dinextLeaveStates) return;
	const beforeRefresh = view.before_refresh;
	view.before_refresh = function (...args) {
		if (this.doctype === "Leave Application" && frappe.route_options) {
			this.portal_leave_states = frappe.route_options.portal_leave_states;
			delete frappe.route_options.portal_leave_states;
		}
		return beforeRefresh.apply(this, args);
	};
	view.before_refresh.dinextLeaveStates = true;

	const getPreferences = view.get_calendar_preferences;
	view.get_calendar_preferences = async function (...args) {
		const options = await getPreferences.apply(this, args);
		if (this.doctype !== "Leave Application") return options;
		return {
			...options,
			get_events_method: options.get_events_method
				|| "dinext_portal.portal.cabinets.absences.saved_calendar_events",
			get_args(...dates) {
				const request = frappe.views.Calendar.prototype.get_args.apply(this, dates);
				const states = this.list_view.portal_leave_states;
				if (Array.isArray(states) && states.length) {
					request.portal_leave_states = JSON.stringify(states);
				}
				return request;
			},
		};
	};
})();
