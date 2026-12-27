"""Check installation and adoption against a synthetic CI database."""

import json
import sys
from pathlib import Path

import frappe

WORKSPACES = ("Corporate Portal", "My Cabinet", "My Team", "My Company", "News and Articles")


def inspect(phase, snapshot):
    legacy = phase == "legacy"
    owner = "dinext_common" if legacy else "dinext_portal"
    assert frappe.db.get_value("Module Def", "Dinext Portal", "app_name") == owner
    assert ("dinext_portal" in frappe.get_installed_apps()) != legacy
    apps = frappe.get_installed_apps()
    if not legacy:
        assert apps.index("dinext_portal") == apps.index("dinext_common") + 1
    if phase == "minimal":
        assert not set(frappe.get_installed_apps()).intersection({"hrms", "helpdesk"})
    for name in WORKSPACES:
        assert frappe.db.exists("Workspace", name), name
    assert frappe.db.exists("Corporate News", "dinext-getting-started")
    records = {
        doctype: sorted(frappe.get_all(doctype, pluck="name"))
        for doctype in ("Corporate News", "Corporate News Category", "Publication Kind")
    }
    cards = frappe.get_all("Number Card", filters={"module": "Dinext Portal"}, fields=["name", "method"])
    assert len(cards) == 3 and all(row.method.startswith(f"{owner}.portal.attendance.") for row in cards)
    records["cards"] = sorted(row.name for row in cards)
    records["other_apps"] = [app for app in apps if app != "dinext_portal"]
    for suffix in ("delivery.dispatch_due", "leave.reconcile_pending"):
        jobs = frappe.get_all(
            "Scheduled Job Type", filters={"method": ["like", f"%.portal.{suffix}"]},
            fields=["name", "method", "stopped"],
        )
        assert len(jobs) == 1 and jobs[0].method == f"{owner}.portal.{suffix}", jobs
        records[suffix] = [jobs[0].name, jobs[0].stopped]
    if phase in ("legacy", "upgrade"):
        from dinext_common.dinext_dashboard import layouts

        if legacy:
            layouts.write("My Cabinet", "Administrator", {"cabinet-balance": {"y": 12}})
            frappe.db.commit()
        layout = layouts.get_layout("My Cabinet", "Administrator")
        records["layout"] = [layout.name, layout.definition]
    if legacy:
        snapshot.write_text(json.dumps(records))
    elif phase == "upgrade":
        assert records == json.loads(snapshot.read_text())
    print("Validated", phase, "installation and registry", flush=True)


if __name__ == "__main__":
    frappe.init(site="ci.test", sites_path=str(Path.cwd()))
    frappe.connect()
    try:
        inspect(sys.argv[1], Path(sys.argv[2]))
    finally:
        frappe.destroy()
