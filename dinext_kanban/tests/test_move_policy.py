from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from dinext_kanban.api import get_move_options, move_card, move_card_to_cell
from dinext_kanban.move_policy import BoardContext


BOARD_NAME = "Dinext Kanban ToDo Test Board"


def ensure_todo_kanban_board():
	if frappe.db.exists("Kanban Board", BOARD_NAME):
		return BOARD_NAME

	board = frappe.get_doc(
		{
			"doctype": "Kanban Board",
			"kanban_board_name": BOARD_NAME,
			"reference_doctype": "ToDo",
			"field_name": "status",
			"columns": [
				{"column_name": "Open"},
				{"column_name": "Closed"},
			],
		}
	).insert(ignore_permissions=True)
	return board.name


class TestMovePolicyAPI(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.board_name = ensure_todo_kanban_board()

	def insert_open_todo(self, description="Dinext Kanban policy test"):
		return frappe.get_doc(
			{
				"doctype": "ToDo",
				"description": description,
				"status": "Open",
			}
		).insert()

	def test_get_move_options_returns_destinations(self):
		todo = self.insert_open_todo()
		result = get_move_options(self.board_name, [todo.name])
		self.assertIn(todo.name, result)
		self.assertTrue(result[todo.name]["can_drag"])
		self.assertTrue(result[todo.name]["destinations"]["Closed"]["allowed"])

	def test_move_card_uses_board_context(self):
		todo = self.insert_open_todo()
		original_modified = todo.modified
		result = move_card(self.board_name, todo.name, "Closed", str(todo.modified))
		self.assertEqual(result["status"], "Closed")
		self.assertEqual(frappe.db.get_value("ToDo", todo.name, "status"), "Closed")
		self.assertGreater(frappe.utils.get_datetime(result["modified"]), frappe.utils.get_datetime(original_modified))

	def test_move_card_rejects_invalid_column(self):
		todo = self.insert_open_todo()
		with self.assertRaises(frappe.ValidationError):
			move_card(self.board_name, todo.name, "NotAStatus", str(todo.modified))
		self.assertEqual(frappe.db.get_value("ToDo", todo.name, "status"), "Open")

	def test_get_move_options_requires_doctype_read_permission(self):
		todo = self.insert_open_todo()
		# ToDo grants read to role All; patch denies only ToDo read so BoardContext
		# can still load the Kanban Board while the API deny-path is exercised.
		real_has_permission = frappe.has_permission

		def deny_todo_read(doctype, ptype="read", *args, **kwargs):
			if doctype == "ToDo" and ptype == "read":
				return False
			return real_has_permission(doctype, ptype, *args, **kwargs)

		with patch("frappe.has_permission", side_effect=deny_todo_read):
			with self.assertRaises(frappe.PermissionError):
				get_move_options(self.board_name, [todo.name])

	def test_board_context_detects_select_field(self):
		context = BoardContext(self.board_name)
		self.assertEqual(context.ref_doctype, "ToDo")
		self.assertEqual(context.field_name, "status")
		self.assertIn("Open", context.columns)

	def test_batch_limit_rejects_oversized_requests(self):
		names = [f"TODO-{index}" for index in range(60)]
		with self.assertRaises(frappe.ValidationError):
			get_move_options(self.board_name, names)


class TestKanbanMoveAccess(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		from dinext_kanban.tests.move_fixtures import make_records

		super().setUpClass()
		cls.data = frappe._dict(make_records())

	def test_reader_gets_no_dialog_and_cannot_write(self):
		d = self.data
		with self.set_user(d.reader):
			self.assertTrue(frappe.has_permission("Task", "read", doc=d.visible))
			self.assertFalse(frappe.has_permission("Task", "write", doc=d.visible))
			frappe.msgprint("Unrelated message")
			messages = list(frappe.local.message_log)
			result = get_move_options(d.board, [d.visible, d.hidden])
			self.assertEqual(frappe.local.message_log, messages)
			self.assertEqual(set(result), {d.visible})
			self.assertFalse(result[d.visible]["can_drag"])
			for direction in result[d.visible]["destinations"].values():
				self.assertFalse(direction["allowed"])
				self.assertEqual(direction["reason"], "no_permission")
				self.assertEqual(direction["actions"], [])
			before = frappe.db.get_value("Task", d.visible, ["status", "modified"])
			for move in (move_card, move_card_to_cell):
				with self.assertRaises(frappe.PermissionError):
					move(d.board, d.visible, "Working")
				self.assertEqual(frappe.db.get_value("Task", d.visible, ["status", "modified"]), before)
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("Task", d.hidden).check_permission("read")

	def test_board_read_is_required_even_for_writable_card(self):
		d = self.data
		with self.set_user(d.writer):
			self.assertTrue(frappe.has_permission("Task", "write", doc=d.visible))
			with self.assertRaises(frappe.PermissionError):
				get_move_options(d.private, [d.visible])
			for move in (move_card, move_card_to_cell):
				with self.assertRaises(frappe.PermissionError):
					move(d.private, d.visible, "Working")

	def test_late_read_denial_is_not_a_move_policy(self):
		d = self.data
		with self.set_user(d.reader), patch(
			"dinext_kanban.move_policy.get_card_move_policy", side_effect=frappe.PermissionError
		):
			with self.assertRaises(frappe.PermissionError):
				get_move_options(d.board, [d.visible])

	def test_writer_still_needs_a_valid_transition(self):
		d = self.data
		with self.set_user(d.writer):
			self.assertTrue(get_move_options(d.board, [d.visible])[d.visible]["can_drag"])
			status = frappe.db.get_value("Task", d.visible, "status")
			context = BoardContext(d.board)
			context.workflow = frappe._dict(
				workflow_state_field="status",
				states=[frappe._dict(state=status, allow_edit="System Manager")],
			)
			with patch("dinext_kanban.api.BoardContext", return_value=context):
				with self.assertRaises(frappe.ValidationError):
					move_card(d.board, d.visible, "Working")
			self.assertEqual(frappe.db.get_value("Task", d.visible, "status"), status)
			self.assertEqual(move_card(d.board, d.visible, "Working")["status"], "Working")
