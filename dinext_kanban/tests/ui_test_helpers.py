"""Fixture command for the disposable CI bench. No HTTP entry point."""

import json
import os
from pathlib import Path
from uuid import uuid4

import frappe
import frappe.share

from dinext_kanban.tests.move_fixtures import make_records
from dinext_kanban.tests.workspace_navigation_ui import seed as seed_workspace_navigation


def seed():
	if not (frappe.local.site == "ci.test" and frappe.conf.allow_tests and frappe.conf.mute_emails):
		raise frappe.PermissionError
	frappe.flags.in_test = True
	project = frappe.get_doc({
		"doctype": "Project",
		"project_name": f"Kanban acceptance {uuid4().hex[:10]}",
		"company": frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name"),
		"naming_series": "PROJ-.####",
	}).insert()
	data = make_records(project.name)
	for key in ("reader", "writer"):
		frappe.share.add_docshare("Project", project.name, user=data[key], notify=0)
	seed_paging(project.name, data)
	data["checklists"] = seed_checklists(project.name, data)
	data["workspace_navigation"] = seed_workspace_navigation(data)
	path = Path(os.environ["KANBAN_TEST_FIXTURE"])
	with path.open("x", encoding="utf-8") as fixture:
		path.chmod(0o600)
		json.dump(data, fixture)


def seed_paging(project, data):
	"""A flat board with enough permitted cards for two real scroll pages."""
	prefix = "Paging " + data["prefix"]
	board = frappe.get_doc({
		"doctype": "Kanban Board",
		"kanban_board_name": prefix,
		"reference_doctype": "Task",
		"field_name": "status",
		"columns": [{"column_name": "Open"}],
		"filters": json.dumps([["Task", "project", "=", project], ["Task", "subject", "like", prefix + "%"]]),
		"fields": '["subject"]',
	}).insert().name
	tasks = [
		frappe.get_doc({
			"doctype": "Task", "subject": f"{prefix} {index:02d}", "project": project, "status": "Open",
		}).insert().name
		for index in range(36)
	]
	for key in ("reader", "writer"):
		frappe.share.add_docshare("Kanban Board", board, user=data[key], notify=0)
		for name in tasks:
			frappe.share.add_docshare("Task", name, user=data[key], write=int(key == "writer"), notify=0)
	data.update(paged=board, paged_tasks=tasks)


def seed_checklists(project, data):
	from dinext_common.checklists import api, schema

	settings = frappe.get_single(schema.SETTINGS)
	if "Task" not in schema.enabled_types():
		settings.append("enabled_doctypes", {"reference_doctype": "Task"})
		settings.save()
	label = "Checklists " + data["prefix"]
	board = frappe.get_doc({
		"doctype": "Kanban Board", "kanban_board_name": label, "reference_doctype": "Task",
		"field_name": "status", "columns": [{"column_name": "Open"}],
		"fields": '["subject"]', "filters": json.dumps([["Task", "subject", "like", label + "%"]]),
	}).insert()
	for actor in ("reader", "writer"):
		frappe.share.add_docshare("Kanban Board", board.name, user=data[actor], notify=0)
	names = []
	for order in ("second", "first"):
		task = frappe.get_doc({"doctype": "Task", "subject": f"{label} {order}", "project": project}).insert()
		for actor in ("reader", "writer"):
			frappe.share.add_docshare("Task", task.name, user=data[actor], write=int(actor == "writer"), notify=0)
		names.append(task.name)
	draft = api.prepare_list("Task", names[1], "Release")
	api.save("Task", names[1], str(frappe.db.get_value("Task", names[1], "modified")), {
		"lists": [draft["list"]], "items": [
			{"checklist_key": draft["list"]["checklist_key"], "subject": "Collect files", "completed": 1},
			{"checklist_key": draft["list"]["checklist_key"], "subject": "Sign acceptance", "completed": 0},
		],
	})
	return {"name": board.name, "first": names[1], "second": names[0]}
