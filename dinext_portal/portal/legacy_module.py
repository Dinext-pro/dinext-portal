import frappe


def execute():
	# Frappe can skip an existing Page whose timestamp matches the source.
	for doctype, name in (
		("Page", "dinext-org-chart"),
		("DocType", "Dinext Organization Chart Settings"),
	):
		if frappe.db.get_value(doctype, name, "module") == "Dinext Common":
			frappe.db.set_value(doctype, name, "module", "Dinext Portal", update_modified=False)
			frappe.clear_document_cache(doctype, name)
