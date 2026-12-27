from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from dinext_portal import install


class TestPortalInstallation(FrappeTestCase):
	def test_existing_job_keeps_identity_and_user_settings(self):
		job = install.JOBS[0]
		row = frappe._dict(name=job, method=install.LEGACY + job)
		with patch.object(frappe, "get_all", return_value=[row]), patch.object(frappe.db, "set_value") as update:
			install._move_method("Scheduled Job Type", "method", job)
			update.assert_called_once_with("Scheduled Job Type", job, {"method": install.CURRENT + job}, update_modified=False)
			row.method = install.CURRENT + job
			install._move_method("Scheduled Job Type", "method", job)
			self.assertEqual(update.call_count, 1)

	def test_conflicting_registrations_block_adoption(self):
		with patch.object(frappe, "get_all", return_value=[{}, {}]), self.assertRaises(frappe.ValidationError):
			install._move_method("Scheduled Job Type", "method", install.JOBS[0])

	def test_existing_portal_does_not_seed_publications(self):
		with (
			patch.dict(frappe.flags, {"dinext_adopting_portal": True}),
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(frappe.db, "set_value"),
			patch("dinext_portal.portal.legacy_module.execute"),
			patch("dinext_portal.portal.welcome_article.install") as article,
			patch("dinext_portal.portal.publication_catalog.install") as catalog,
		):
			install.after_install()
		article.assert_not_called()
		catalog.assert_not_called()

	def test_first_sync_keeps_other_extensions_in_their_original_order(self):
		apps = ["frappe", "erpnext", "dinext_common", "other_app", install.APP]
		with (
			patch.object(frappe, "get_installed_apps", return_value=apps),
			patch("frappe.core.doctype.installed_applications.installed_applications.update_installed_apps_order") as update,
		):
			install._position_after_common()
			update.assert_called_once_with(["frappe", "erpnext", "dinext_common", install.APP, "other_app"])
			self.assertEqual(apps[-1], install.APP)
			apps.insert(3, apps.pop())
			install._position_after_common()
			update.assert_called_once()

	def test_existing_install_keeps_the_administrators_hook_order(self):
		with (
			patch.dict(frappe.flags, {}),
			patch.object(frappe, "get_module_list", return_value=[]),
			patch.object(frappe.db, "get_value", return_value=frappe._dict(app_name=install.APP)),
			patch.object(install, "_move_method"),
			patch.object(install, "_position_after_common") as position,
			patch.object(install, "provision"),
		):
			install.before_install()
			install.after_sync()
			position.assert_not_called()

	def test_saved_cards_keep_their_identity_and_site_overrides(self):
		old = install.LEGACY + "attendance.today_card"
		new = install.CURRENT + "attendance.today_card"
		rows = [
			frappe._dict(name="Personal card", method=old),
			frappe._dict(name="Overridden", method=install.LEGACY + "attendance.week_card"),
			frappe._dict(name="Already transferred", method=new),
		]
		with (
			patch.object(frappe, "get_all", return_value=rows),
			patch.object(frappe, "override_whitelisted_method", side_effect=lambda key: new if key == old else "other_app.custom"),
			patch.object(frappe.db, "set_value") as update,
			patch.object(frappe, "clear_document_cache") as clear,
		):
			install._move_card_methods()
			update.assert_called_once_with("Number Card", "Personal card", "method", new, update_modified=False)
			clear.assert_called_once_with("Number Card", "Personal card")
			rows[0].method = new
			install._move_card_methods()
			update.assert_called_once()
