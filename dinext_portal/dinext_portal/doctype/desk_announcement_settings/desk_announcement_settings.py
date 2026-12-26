from frappe.model.document import Document

from dinext_portal.portal import announcements


class DeskAnnouncementSettings(Document):
	def validate(self):
		announcements.validate(self)

	def on_update(self):
		announcements.invalidate()
