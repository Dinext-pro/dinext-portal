from unittest.mock import patch

import frappe
from frappe.desk.doctype.notification_log import notification_log
from frappe.tests.utils import FrappeTestCase

from dinext_portal.portal.news_discussion import deliver_news_mentions


class TestNewsMentionLocalization(FrappeTestCase):
	def test_shared_mention_keeps_comment_and_localizes_per_recipient(self):
		frappe.db.savepoint("portal_email_localization")
		self.addCleanup(lambda: frappe.db.rollback(save_point="portal_email_localization"))
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.db.set_single_value("System Settings", "language", "ru")
		users = []
		for language in ("en", "ru"):
			users.append(frappe.get_doc(
				doctype="User",
				email=f"news-mention-{frappe.generate_hash(length=10)}@example.invalid",
				first_name="Mention Test",
				language=language,
				send_welcome_email=0,
			).insert(ignore_permissions=True).name)
		notification = {
			"type": "Mention", "from_user": "Administrator",
			"email_content": "<p>Комментарий пользователя &amp; details</p>",
		}
		frappe.local.lang = "ru"
		deliveries = []

		def capture(doc, recipients):
			deliveries.append((doc.subject, doc.email_content, recipients, frappe.local.lang))

		with patch.object(notification_log, "make_notification_logs", side_effect=capture):
			deliver_news_mentions(users, notification)
		self.assertEqual(deliveries, [
			("You were mentioned in a news discussion.", notification["email_content"], [users[0]], "en"),
			("Вас упомянули в обсуждении новости.", notification["email_content"], [users[1]], "ru"),
		])
		self.assertEqual(frappe.local.lang, "ru")

