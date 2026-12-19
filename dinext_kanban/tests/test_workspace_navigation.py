from unittest.mock import Mock, call, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from dinext_kanban import install, workspace_navigation as navigation
from dinext_kanban.tests.workspace_navigation_ui import launcher_workspace


class TestWorkspaceNavigation(FrappeTestCase):
	def test_resolves_first_native_kanban_shortcut_using_read_permissions(self):
		workspace = launcher_workspace("Kanban destination", "Selected board")
		workspace.append("shortcuts", {"type": "DocType", "doc_view": "Kanban", "link_to": "Task", "kanban_board": "Other board"})
		board = Mock(name="board", reference_doctype="ToDo", field_name="status")
		board.name = "Selected board"
		board.has_permission.side_effect = lambda permission: permission == "read"
		block = frappe._dict(roles=[])
		meta = Mock()
		meta.get_permitted_fieldnames.return_value = ["status"]

		with (
			patch.object(frappe, "has_permission", return_value=True) as can_read,
			patch.object(frappe, "get_cached_doc", side_effect=[block, board]) as get_doc,
			patch.object(frappe, "get_meta", return_value=meta),
			patch.object(frappe, "get_list", return_value=[{"name": board.name, "reference_doctype": "ToDo"}]) as get_list,
		):
			self.assertEqual(navigation._readable_destination(workspace), {"doctype": "ToDo", "board": board.name})
			self.assertEqual(can_read.call_args_list, [call("ToDo", "read"), call("Custom HTML Block", "read", doc=block)])
			board.has_permission.assert_called_once_with("read")
			get_doc.assert_called_with("Kanban Board", board.name)
			self.assertEqual(get_list.call_args.kwargs["filters"], {"name": board.name, "reference_doctype": "ToDo"})

	def test_missing_target_and_restricted_list_fields_are_hidden(self):
		workspace = launcher_workspace("Kanban destination", None)
		self.assertIsNone(navigation._readable_destination(workspace))
		workspace.shortcuts[0].kanban_board = "Shared board"
		board = Mock(reference_doctype="ToDo", field_name="status")
		board.name = "Shared board"
		meta = Mock()
		meta.get_permitted_fieldnames.return_value = ["status"]
		with (
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(frappe, "get_cached_doc", side_effect=[frappe._dict(roles=[]), board]),
			patch.object(frappe, "get_meta", return_value=meta),
			patch.object(frappe, "get_list", return_value=[{"name": board.name}]),
		):
			self.assertIsNone(navigation._readable_destination(workspace))

	def test_sidebar_guard_refuses_board_but_does_not_filter_other_workspaces(self):
		workspace = launcher_workspace("Missing Kanban destination", "Missing board")
		with (
			patch.object(navigation, "launcher_workspaces", return_value={workspace.title}),
			patch.object(navigation, "_is_managed_launcher", return_value=True),
			patch.object(frappe, "get_cached_doc", return_value=workspace),
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(navigation, "_readable_destination", side_effect=frappe.DoesNotExistError),
		):
			self.assertIs(navigation.target_access(frappe._dict(kind="Workspace", name=workspace.title), "open"), False)
			self.assertIsNone(navigation.target_access(frappe._dict(kind="Workspace", name="Unrelated"), "open"))

	def test_launcher_uses_the_updated_shortcut_on_the_next_request(self):
		workspace = launcher_workspace("Retargeted Kanban destination", "First board")
		page = {"name": workspace.title, "title": workspace.title, "public": 1}
		with (
			patch.object(frappe, "get_cached_value", return_value="System User"),
			patch.object(frappe, "override_whitelisted_method", return_value="frappe.desk.desktop.get_workspace_sidebar_items"),
			patch("frappe.desk.desktop.get_workspace_sidebar_items", return_value={"pages": [page]}),
			patch.object(navigation, "launcher_workspaces", return_value={workspace.title}),
			patch.object(navigation, "_is_managed_launcher", return_value=True),
			patch.object(frappe, "get_cached_doc", return_value=workspace),
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(navigation, "_readable_destination", side_effect=lambda doc: {"board": doc.shortcuts[0].kanban_board}),
		):
			self.assertEqual(navigation.get_workspace_board("retargeted-kanban-destination"), {"board": "First board"})
			workspace.shortcuts[0].kanban_board = "Second board"
			frappe.local.request_cache.clear()
			self.assertEqual(navigation.get_workspace_board("retargeted-kanban-destination"), {"board": "Second board"})

	def test_launcher_api_does_not_resolve_a_workspace_outside_desk_navigation(self):
		with (
			patch.object(frappe, "get_cached_value", return_value="System User"),
			patch.object(frappe, "override_whitelisted_method", return_value="frappe.desk.desktop.get_workspace_sidebar_items"),
			patch("frappe.desk.desktop.get_workspace_sidebar_items", return_value={"pages": []}),
			patch.object(navigation, "_destination") as destination,
		):
			self.assertIsNone(navigation.get_workspace_board("hidden-workspace"))
			destination.assert_not_called()

	def test_upgrade_preserves_site_configuration_and_seeds_the_shared_launcher(self):
		script = "// Site launcher"
		old_launcher = Mock(script=script, html="<span>Site loader</span>")
		workspace = launcher_workspace("Kanban destination", "Site board")
		renamed_workspace = launcher_workspace("Renamed Kanban workspace", None)
		renamed_workspace.shortcuts = []
		inserted_shortcut = Mock()
		with (
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(frappe, "get_doc", return_value=old_launcher),
		):
			install.configure_my_board()
			old_launcher.db_set.assert_not_called()
		with (
			patch.object(install, "LEGACY_LAUNCHER_SOURCE", install.sha256(script.encode()).hexdigest()),
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(install, "launcher_workspaces", return_value={workspace.title, renamed_workspace.title}),
			patch.object(frappe, "get_doc", side_effect=[old_launcher, workspace, renamed_workspace]),
			patch.object(renamed_workspace, "append", return_value=inserted_shortcut) as append,
			patch.object(renamed_workspace, "clear_cache"),
		):
			install.configure_my_board()
			old_launcher.db_set.assert_called_once_with({"script": navigation.LAUNCHER_SCRIPT})
			self.assertEqual([shortcut.kanban_board for shortcut in workspace.shortcuts], ["Site board"])
			append.assert_called_once_with("shortcuts", install.DEFAULT_SHORTCUT)
			inserted_shortcut.db_insert.assert_called_once_with()
