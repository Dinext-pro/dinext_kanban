"""Isolated Task shares for Kanban permission tests. No site-wide permission changes."""

import json
from uuid import uuid4

import frappe
import frappe.share
from frappe.utils.password import update_password


def make_records(project=None):
	token = uuid4().hex[:12]
	prefix = f"Kanban {token}"
	data = {"password": "K7!" + uuid4().hex, "prefix": prefix}

	for key, language in (("reader", "ru"), ("writer", "en")):
		user = frappe.get_doc({
			"doctype": "User",
			"email": f"kanban-{key}-{token}@example.com",
			"first_name": f"Kanban {key}",
			"language": language,
			"send_welcome_email": 0,
			"roles": [{"role": "Blogger"}],
		}).insert()
		update_password(user.name, data["password"])
		data[key] = user.name

	for key, private in (("board", 0), ("private", 1)):
		board = frappe.get_doc({
			"doctype": "Kanban Board",
			"kanban_board_name": f"{prefix} {key}",
			"reference_doctype": "Task",
			"field_name": "status",
			"private": private,
			"columns": [{"column_name": status} for status in ("Open", "Working")],
			"filters": json.dumps([["Task", "subject", "like", prefix + "%"]]),
			"fields": '["subject"]',
		}).insert()
		data[key] = board.name

	for key in ("visible", "hidden"):
		task = frappe.get_doc({
			"doctype": "Task",
			"subject": f"{prefix} {key}",
			"project": project,
			"status": "Open",
		}).insert()
		data[key] = task.name

	for key in ("reader", "writer"):
		frappe.share.add_docshare("Kanban Board", data["board"], user=data[key], notify=0)
		frappe.share.add_docshare("Task", data["visible"], user=data[key], write=int(key == "writer"), notify=0)
	return data
