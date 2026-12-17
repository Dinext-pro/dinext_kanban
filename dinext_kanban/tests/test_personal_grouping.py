from unittest.mock import patch

import frappe
import frappe.share
from frappe.model.utils.user_settings import get_user_settings, update_user_settings
from frappe.tests.utils import FrappeTestCase

from dinext_kanban import api
from dinext_kanban.tests.move_fixtures import make_records


class TestPersonalGrouping(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.data = frappe._dict(make_records())
		cls.other = frappe.get_doc({
			"doctype": "Kanban Board",
			"kanban_board_name": cls.data.prefix + " second",
			"reference_doctype": "ToDo",
			"field_name": "status",
			"custom_swimlane_field": "__assign",
			"columns": [{"column_name": "Open"}, {"column_name": "Closed"}],
		}).insert().name
		todo = frappe.get_doc({"doctype": "ToDo", "description": cls.data.prefix}).insert()
		for key in ("reader", "writer"):
			frappe.share.add_docshare("Kanban Board", cls.other, user=cls.data[key], notify=0)
			frappe.share.add_docshare("ToDo", todo.name, user=cls.data[key], notify=0)

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("grouping_test")
		self.addCleanup(frappe.db.rollback, save_point="grouping_test")
		for user in (self.data.reader, self.data.writer):
			self.addCleanup(frappe.cache.hdel, "_user_settings", f"Kanban Board::{user}")

	def test_users_boards_and_explicit_empty_are_independent(self):
		d = self.data
		before = frappe.db.get_value("Kanban Board", d.board, ["modified", "custom_swimlane_field"])
		with self.set_user(d.reader):
			self.assertFalse(frappe.has_permission("Kanban Board", "write", doc=d.board))
			update_user_settings("Kanban Board", {"page_length": 42})
			self.assertEqual(api.get_personal_grouping(d.board)["field"], "")
			api.set_personal_grouping(d.board, "priority")
			self.assertEqual(api.get_personal_grouping(self.other)["field"], "__assign")
			api.set_personal_grouping(self.other, "priority")
			self.assertEqual(api.get_personal_grouping(self.other)["field"], "priority")
		with self.set_user(d.writer):
			self.assertEqual(api.get_personal_grouping(d.board)["field"], "")
			api.set_personal_grouping(d.board, "")
			self.assertEqual(api.get_personal_grouping(self.other)["field"], "__assign")
		self.assertEqual(frappe.db.get_value("Kanban Board", d.board, ["modified", "custom_swimlane_field"]), before)
		# A board save invalidates User Settings before the deferred sync may run.
		frappe.db.set_value("Kanban Board", d.board, "custom_swimlane_field", "__assign")
		for user, expected in ((d.writer, ""), (d.reader, "priority")):
			with self.set_user(user):
				frappe.cache.hdel("_user_settings", f"Kanban Board::{user}")
				self.assertEqual(api.get_personal_grouping(d.board)["field"], expected)
		with self.set_user(d.reader):
			self.assertEqual(frappe.parse_json(get_user_settings("Kanban Board"))["page_length"], 42)

	def test_revalidate_untrusted_stored_fields_and_fallback(self):
		d = self.data
		frappe.db.set_value("Kanban Board", d.board, "custom_swimlane_field", "__assign")
		with self.set_user(d.reader):
			api.set_personal_grouping(d.board, "priority")
			meta = frappe.get_meta("Task")
			with patch.object(meta, "get_permitted_fieldnames", return_value=["status"]):
				view = api.get_personal_grouping(d.board)
				self.assertEqual(view["field"], "__assign")
				self.assertNotIn("priority", {row["value"] for row in view["options"]})
				with self.assertRaises(frappe.ValidationError):
					api.set_personal_grouping(d.board, "priority")
				with self.assertRaises(frappe.PermissionError):
					api.get_swimlane_lanes("Task", "priority", board_name=d.board)
			for bad in ("status", "__deadlines", "removed_field"):
				with self.assertRaises(frappe.ValidationError):
					api.set_personal_grouping(d.board, bad)
			self.assertEqual(api.get_personal_grouping(d.board)["field"], "priority")
			update_user_settings("Kanban Board", {f"dinext_grouping:{d.board}": "removed_field"})
			self.assertEqual(api.get_personal_grouping(d.board)["field"], "__assign")
			frappe.db.set_value("Kanban Board", d.board, "custom_swimlane_field", "also_removed")
			self.assertEqual(api.get_personal_grouping(d.board)["field"], "")

	def test_private_board_and_shared_setting_are_protected(self):
		d = self.data
		with self.set_user(d.reader):
			with self.assertRaises(frappe.PermissionError):
				api.get_personal_grouping(d.private)
			with self.assertRaises(frappe.PermissionError):
				api.set_personal_grouping(d.private, "priority")
			with self.assertRaises(frappe.PermissionError):
				api.set_swimlane_field(d.board, "priority")
			with self.assertRaises(frappe.PermissionError):
				api.get_swimlane_field_options("Task", board_name=d.private)

	def test_lane_queries_check_board_access_before_loading_rows_or_totals(self):
		d = self.data
		with self.set_user(d.reader):
			for method, args in (
				(api.get_swimlane_lanes, ("Task", "priority")),
				(api.get_cell_totals, ("Task", "status", ["Open"], "priority", ["Low"])),
				(api.get_swimlane_column_page, ("Task", "status", "Open", "priority", "Low")),
				(api.get_swimlane_lane_page, ("Task", "status", "priority", "Low")),
			):
				with self.subTest(method=method.__name__), self.assertRaises(frappe.PermissionError):
					method(*args, board_name=d.private, filters=[["Task", "name", "=", d.visible]])

	def test_new_board_form_uses_explicit_options_before_it_has_a_name(self):
		options = api.get_swimlane_field_options(
			"Task", board_name="new-kanban-board", column_field="", include_deadlines=False
		)
		self.assertIn("priority", {row["value"] for row in options})

	def test_only_authorized_moves_follow_the_personal_field(self):
		d = self.data
		before = frappe.db.get_value("Task", d.visible, "priority")
		target = "High" if before != "High" else "Low"
		args = {"from_lane": before, "to_lane": target}
		with self.set_user(d.reader):
			api.set_personal_grouping(d.board, "priority")
			with self.assertRaises(frappe.PermissionError):
				api.move_card_to_cell(d.board, d.visible, **args)
		with self.set_user(d.writer):
			api.set_personal_grouping(d.board, "priority")
			with self.assertRaises(frappe.PermissionError):
				api.move_card_to_cell(d.board, d.hidden, **args)
			self.assertEqual(api.move_card_to_cell(d.board, d.visible, **args)["priority"], target)
			api.set_personal_grouping(d.board, "")
			with self.assertRaises(frappe.ValidationError):
				api.move_card_to_cell(d.board, d.visible, from_lane=target, to_lane=before)
			self.assertEqual(frappe.db.get_value("Task", d.visible, "priority"), target)
