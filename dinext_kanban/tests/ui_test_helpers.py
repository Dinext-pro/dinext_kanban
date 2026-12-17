"""Development-server fixtures for the Kanban Cypress suite."""

from uuid import uuid4

import frappe
import frappe.share
from frappe.tests.ui_test_helpers import whitelist_for_tests

from dinext_kanban.tests.move_fixtures import make_records


def _check_access():
	if not (frappe.session.user == "Administrator" and frappe.conf.allow_tests and frappe.conf.mute_emails):
		raise frappe.PermissionError


@whitelist_for_tests(methods=["POST"])
def seed():
	_check_access()
	project = frappe.get_doc({
		"doctype": "Project",
		"project_name": f"Kanban acceptance {uuid4().hex[:10]}",
		"company": frappe.defaults.get_global_default("company"),
	}).insert()
	data = make_records(project.name)
	for key in ("reader", "writer"):
		frappe.share.add_docshare("Project", project.name, user=data[key], notify=0)
	data["project"] = project.name
	key = uuid4().hex
	frappe.cache.set_value(f"kanban-test-{key}", {k: v for k, v in data.items() if k != "password"}, expires_in_sec=3600)
	return {**data, "key": key}


@whitelist_for_tests(methods=["POST"])
def cleanup(key: str):
	_check_access()
	data = frappe.cache.get_value(f"kanban-test-{key}")
	if data:
		for doctype, fields in (
			("Kanban Board", ("board", "private")),
			("Task", ("visible", "hidden")),
			("Project", ("project",)),
			("User", ("reader", "writer")),
		):
			for field in fields:
				frappe.delete_doc(doctype, data[field], delete_permanently=True)
		frappe.cache.delete_value(f"kanban-test-{key}")
