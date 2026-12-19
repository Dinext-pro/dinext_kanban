"""Install / migrate hooks for Dinext Kanban."""

from __future__ import annotations

from hashlib import sha256

import frappe

from dinext_kanban.deadline import TASK_DEFAULT_DEADLINE_COLUMNS, ensure_column_value
from dinext_kanban.workspace_navigation import (
	LAUNCHER,
	LAUNCHER_HTML,
	LAUNCHER_SCRIPT,
	kanban_shortcut,
	launcher_code,
	launcher_workspaces,
	uses_launcher,
)

DEFAULT_SHORTCUT = {
	"type": "DocType",
	"doc_view": "Kanban",
	"link_to": "Task",
	"kanban_board": "Все задачи",
	"label": "My Board",
}
LEGACY_LAUNCHER_SOURCE = "00aed4203ec29affd8f3b71376b800ffd7c7e3af101b835d947320c7ada1fc13"


def configure_my_board():
	"""Install the launcher or upgrade the original shipped script in place."""
	if frappe.db.exists("Custom HTML Block", LAUNCHER):
		block = frappe.get_doc("Custom HTML Block", LAUNCHER)
		script = launcher_code(block.script)
		if sha256(script.encode()).hexdigest() != LEGACY_LAUNCHER_SOURCE:
			return
		updates = {"script": LAUNCHER_SCRIPT}
		if (block.html or "").strip() == "Загрузка...":
			updates["html"] = LAUNCHER_HTML
		block.db_set(updates)
	else:
		frappe.get_doc(
			doctype="Custom HTML Block", name=LAUNCHER, private=0, html=LAUNCHER_HTML, script=LAUNCHER_SCRIPT
		).insert()

	# The original shared launcher used the same destination from every Workspace.
	for name in sorted(launcher_workspaces()):
		if not frappe.db.exists("Workspace", name):
			continue
		workspace = frappe.get_doc("Workspace", name)
		if uses_launcher(workspace) and not kanban_shortcut(workspace):
			workspace.append("shortcuts", DEFAULT_SHORTCUT).db_insert()
			workspace.clear_cache()


def ensure_kanban_column_values_for_boards() -> list[str]:
	"""Ensure Kanban Column Value docs for defaults and board deadline Links.

	Unions TASK_DEFAULT_DEADLINE_COLUMNS with every non-empty
	custom_deadline_columns.column_value across Kanban Boards, then
	calls ensure_column_value for each. Idempotent; no explicit commit
	(Frappe owns install/migrate transactions).
	"""
	values: list[str] = []
	seen: set[str] = set()

	for value in TASK_DEFAULT_DEADLINE_COLUMNS:
		key = str(value or "").strip()
		if not key or key in seen:
			continue
		seen.add(key)
		values.append(key)

	rows = frappe.get_all(
		"Kanban Board Deadline Column",
		filters={"parenttype": "Kanban Board"},
		fields=["column_value"],
		limit_page_length=0,
	)
	for row in rows:
		key = str(row.get("column_value") or "").strip()
		if not key or key in seen:
			continue
		seen.add(key)
		values.append(key)

	ensured: list[str] = []
	for value in values:
		name = ensure_column_value(value)
		if name:
			ensured.append(name)
	return ensured


def after_install() -> None:
	ensure_kanban_column_values_for_boards()


def after_migrate() -> None:
	ensure_kanban_column_values_for_boards()
