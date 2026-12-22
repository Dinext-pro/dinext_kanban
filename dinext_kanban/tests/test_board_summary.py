from unittest.mock import patch

import frappe
import frappe.share
from frappe.tests.utils import FrappeTestCase

from dinext_kanban import api
from dinext_kanban.tests.move_fixtures import make_records


class TestBoardSummary(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.fixture = frappe._dict(make_records())
		d = cls.fixture
		board = frappe.get_doc("Kanban Board", d.board)
		board.custom_swimlane_field = "__assign"
		board.save()
		frappe.db.set_value("Task", d.visible, "is_group", 1)
		child = frappe.get_doc({
			"doctype": "Task",
			"subject": d.prefix + " child",
			"parent_task": d.visible,
			"status": "Working",
			"priority": "High",
		}).insert()
		cls.child = child.name
		frappe.share.add_docshare("Task", child.name, user=d.reader, notify=0)
		for docname, user, status in (
			(d.visible, d.reader, "Open"),
			(d.visible, d.writer, "Open"),
			(d.visible, d.writer, "Open"),
			(d.hidden, d.writer, "Open"),
			(child.name, d.reader, "Closed"),
		):
			frappe.get_doc({
				"doctype": "ToDo",
				"description": d.prefix,
				"reference_type": "Task",
				"reference_name": docname,
				"allocated_to": user,
				"status": status,
			}).insert()

	@property
	def filters(self):
		return [
			["Task", "subject", "like", self.fixture.prefix + "%"],
			["Task", "name", "!=", self.fixture.hidden],
		]

	def test_counts_unique_documents_per_column_and_per_lane(self):
		d = self.fixture
		summary = api.get_board_summary(d.board, filters=self.filters)
		self.assertEqual(summary["column_totals"], {"Open": 1, "Working": 1})
		self.assertEqual(summary["lane_totals"], {d.reader: 1, d.writer: 1, "": 1})
		self.assertEqual(summary["cell_totals"], {
			d.reader: {"Open": 1}, d.writer: {"Open": 1}, "": {"Working": 1},
		})

	def test_hides_only_children_of_visible_parents_with_current_filters(self):
		d = self.fixture
		hidden = api.get_board_summary(d.board, filters=self.filters, hide_board_children=True)
		self.assertEqual(hidden["column_totals"], {"Open": 1, "Working": 0})
		child_only = api.get_board_summary(
			d.board, filters=self.filters,
			or_filters=[["Task", "name", "=", self.child], ["Task", "name", "=", d.hidden]],
			hide_board_children=True,
		)
		self.assertEqual(child_only["column_totals"], {"Open": 0, "Working": 1})
		self.assertEqual(child_only["cell_totals"], {"": {"Working": 1}})
		with self.set_user(d.reader):
			with self.assertRaises(frappe.PermissionError):
				api.get_board_summary(d.private, filters=self.filters)
			with self.assertRaises(frappe.PermissionError):
				api.get_column_page("Task", "status", "Open", board_name=d.private, cursor="first")

	def test_assignment_totals_do_not_fetch_task_names_per_cell(self):
		d = self.fixture
		keys = [d.reader, d.writer, "", *(f"absent-{i}" for i in range(50))]
		with patch.object(frappe, "get_list", wraps=frappe.get_list) as get_list:
			result = api.get_cell_totals(
				"Task", "status", ["Open", "Working"], "__assign", keys,
				filters=self.filters, board_name=d.board,
			)
		self.assertEqual(result[d.writer], {"Open": 1, "Working": 0})
		self.assertEqual(result["absent-49"], {"Open": 0, "Working": 0})
		self.assertLessEqual(sum(call.args[0] == "Task" for call in get_list.call_args_list), 2)

	def test_flats_and_cursor_agree_after_child_visibility_and_timestamp_ties(self):
		d = self.fixture
		board = frappe.get_doc("Kanban Board", d.board)
		frappe.db.savepoint("flat_cursor_board")
		self.addCleanup(frappe.db.rollback, save_point="flat_cursor_board")
		self.addCleanup(frappe.clear_document_cache, "Kanban Board", d.board)
		board.custom_swimlane_field = ""
		board.save()
		frappe.db.set_value("Task", self.child, "status", "Open", update_modified=False)
		for name in (d.visible, self.child):
			frappe.db.set_value("Task", name, "modified", "2026-01-01 12:00:00", update_modified=False)
		summary = api.get_board_summary(d.board, filters=self.filters)
		self.assertEqual(summary["column_totals"], {"Open": 2, "Working": 0})
		args = dict(board_name=d.board, filters=self.filters, page_length=1)
		first = api.get_column_page("Task", "status", "Open", cursor="first", **args)
		second = api.get_column_page("Task", "status", "Open", cursor=first["next_cursor"], **args)
		index = first["keys"].index("name")
		self.assertEqual([first["values"][0][index], second["values"][0][index]], sorted(
			[d.visible, self.child], reverse=True,
		))
		self.assertIsNone(second["next_cursor"])
		hidden = api.get_column_page(
			"Task", "status", "Open", cursor="first", hide_board_children=True, **args
		)
		self.assertEqual([row[index] for row in hidden["values"]], [d.visible])
		self.assertIsNone(hidden["next_cursor"])
