from frappe.model.document import Document

from dinext_portal.portal.organization_chart import directory_source


class DinextOrganizationChartSettings(Document):
	def validate(self):
		directory_source(self)
