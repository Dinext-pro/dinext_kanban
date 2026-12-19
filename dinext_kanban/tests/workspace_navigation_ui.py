"""Build isolated data for the two workspace navigation surfaces."""

import json
from uuid import uuid4

import frappe
from frappe.desk.utils import slug

from dinext_kanban.workspace_navigation import LAUNCHER


def launcher_workspace(title, board, doctype="ToDo"):
	return frappe.get_doc(
		doctype="Workspace",
		title=title,
		label=title,
		public=1,
		content=json.dumps([
			{"id": "kanban", "type": "custom_block", "data": {"custom_block_name": LAUNCHER, "col": 12}},
		]),
		custom_blocks=[{"custom_block_name": LAUNCHER, "label": LAUNCHER}],
		shortcuts=[
			{"type": "DocType", "doc_view": "Kanban", "link_to": doctype, "kanban_board": board, "label": title},
		],
	)


def seed(data):
	from dinext_common.dinext_dashboard import layouts
	from dinext_common.dinext_dashboard.api import set_enabled
	from dinext_common.dinext_dashboard.providers.navigation import definitions

	prefix = f"Kanban Navigation {uuid4().hex[:8]}"
	for role, theme in (("reader", "Light"), ("writer", "Dark")):
		frappe.db.set_value("User", data[role], "desk_theme", theme)
	result = {}
	items = []
	for key, suffix, label in (
		("public", "Shared", "My Board"),
		("private", "Private", "Private demo board"),
	):
		private = key == "private"
		board = frappe.get_doc(
			doctype="Kanban Board",
			kanban_board_name=f"{prefix} {suffix}",
			reference_doctype="ToDo",
			field_name="status",
			owner=data["writer"] if private else "Administrator",
			private=int(private),
			columns=[{"column_name": "Open"}, {"column_name": "Closed"}],
			filters=json.dumps([["ToDo", "description", "like", prefix + "%"]]),
			fields='["description"]',
		).insert()
		workspace = launcher_workspace(f"{board.name} Workspace", board.name).insert()
		result[key] = {"board": board.name, "workspace": workspace.name, "path": "/app/" + slug(workspace.title)}
		items.append({"section": "My Work", "element_type": "Workspace", "target": workspace.name, "label": label, "enabled": 1})

	hub = frappe.get_doc(
		doctype="Workspace", title=prefix, label=prefix, public=1, icon="kanban", content="[]",
	).insert()
	set_enabled(hub.name, 1)
	widgets = definitions(hub.name, [("dinext_common", {"items": items})])
	layouts.write(hub.name, layouts.PUBLIC, {}, migrated={"widgets": widgets})
	result.update(hub=hub.name, hub_path="/app/" + slug(hub.title))
	return result
