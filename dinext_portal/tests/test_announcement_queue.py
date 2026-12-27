from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from dinext_portal.portal import announcements, delivery


class TestAnnouncementQueue(TestCase):
	def setUp(self):
		self.now = datetime(2026, 12, 15, 12)
		self.config = frappe._dict(
			notification="Bulletin",
			starts_field="start",
			publication_end_field="end",
			ends_field="urgent_end",
			urgency_field="priority",
			urgency_value="Urgent",
		)
		self.doc = frappe._dict(
			doctype="Note",
			name="NEWS-1",
			priority="Urgent",
			creation=self.now,
			start=self.now + timedelta(hours=1),
			end=self.now + timedelta(hours=3),
			urgent_end=self.now + timedelta(hours=2),
			meta=Mock(),
			get_doc_before_save=Mock(return_value=None),
		)
		self.doc.meta.get_field.return_value.fieldtype = "Datetime"
		self.db = self.enterContext(patch.object(frappe, "db", new=Mock()))
		self.db.get_value.return_value = None
		self.enterContext(patch.object(delivery, "now_datetime", return_value=self.now))

	def test_reschedule_and_cancel_before_due(self):
		with patch.object(delivery, "_record") as record, patch.object(frappe, "enqueue") as enqueue:
			delivery.schedule(self.config, self.doc, "on_update")
			record.assert_called_once()
			self.assertEqual(record.call_args.args[-1], self.doc.start)
			self.db.get_value.return_value = frappe._dict(name="job", status="Pending")
			self.doc.start += timedelta(minutes=5)
			delivery.schedule(self.config, self.doc, "on_update")
			self.assertEqual(self.db.set_value.call_args.args[-1]["due_at"], self.doc.start)
			self.doc.priority = "Normal"
			delivery.schedule(self.config, self.doc, "on_update")
			self.db.set_value.assert_called_with(delivery.QUEUE, "job", "status", "Cancelled")
			enqueue.assert_not_called()

	def test_earlier_expiration_wins_and_archive_edits_do_not_alert(self):
		self.assertEqual(announcements.expiry(self.config, self.doc), self.doc.urgent_end)
		self.doc.end = self.doc.urgent_end - timedelta(minutes=5)
		self.assertEqual(announcements.expiry(self.config, self.doc), self.doc.end)
		self.assertFalse(delivery._eligible(self.config, self.doc, self.doc.end))
		self.doc.start = self.now - timedelta(hours=2)
		self.doc.get_doc_before_save.return_value = self.doc
		with patch.object(delivery, "_record") as record:
			delivery.schedule(self.config, self.doc, "on_update")
			record.assert_not_called()

	def test_failure_rolls_back_alert_and_schedules_retry(self):
		self.db.get_value.return_value = frappe._dict(attempts=0, status="Pending", due_at=self.now)
		with patch.object(delivery, "_process", side_effect=RuntimeError), patch.object(frappe, "logger"):
			delivery.deliver("job")
		self.db.rollback.assert_called_once()
		self.db.set_value.assert_called_once_with(
			delivery.QUEUE,
			"job",
			{"status": "Failed", "attempts": 1, "due_at": self.now + timedelta(minutes=1)},
		)
