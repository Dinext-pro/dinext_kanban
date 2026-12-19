"""Permission-aware membership and counts for the Kanban Desk view."""

from collections import Counter, defaultdict

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, getdate

from dinext_kanban.board_children import coerce_bool, tree_parent_field
from dinext_kanban.deadline import board_deadline_settings, deadline_classifier
from dinext_kanban.swimlane import (
	ACTIVE_ASSIGN_TODO_STATUS,
	_child_link_field,
	_link_titles,
	_select_options,
	resolve_swimlane_mode,
)

BATCH_SIZE = 500


def filters_list(value):
	value = frappe.parse_json(value) if isinstance(value, str) else value
	if isinstance(value, dict):
		return [
			[key, *v] if isinstance(v, (list, tuple)) else [key, "=", v]
			for key, v in value.items()
		]
	if value and not isinstance(value, (list, tuple)):
		frappe.throw(_("Invalid filters"))
	return list(value or [])


def batches(values):
	for index in range(0, len(values), BATCH_SIZE):
		yield values[index : index + BATCH_SIZE]


def active_columns(board):
	return [col.column_name for col in board.columns if col.status != "Archived"]


class BoardQuery:
	"""The same filters apply to the counted documents and to their pages."""

	def __init__(
		self, doctype, status, columns, filters=None, or_filters=None,
		*, grouping="", hide_children=False, board=None,
	):
		if not frappe.has_permission(doctype, "read"):
			frappe.throw(_("You cannot read this document type."), frappe.PermissionError)
		self.doctype = doctype
		self.meta = frappe.get_meta(doctype)
		self.status = status
		self.columns = list(dict.fromkeys(columns)) if columns is not None else None
		self.filters = filters_list(filters if filters is not None else board.get("filters") if board else None)
		self.or_filters = filters_list(or_filters)
		self.grouping = grouping or ""
		self.mode = resolve_swimlane_mode(self.grouping, self.meta)
		self.group_field = self.meta.get_field(self.grouping) if self.mode in ("field", "multi") else None
		permitted = self.meta.get_permitted_fieldnames(with_virtual_fields=False)
		if not self.meta.get_field(status):
			frappe.throw(_("Invalid Kanban status field."))
		if status not in permitted:
			frappe.throw(_("You cannot read the Kanban status field."), frappe.PermissionError)
		parent_field = tree_parent_field(doctype) if coerce_bool(hide_children) else None
		self.parent_field = parent_field if parent_field in permitted else None
		self.deadlines = board_deadline_settings(board or {})
		if self.mode == "deadlines" and not self.deadlines["deadline_field"]:
			self.deadlines["deadline_field"] = next(
				(field for field in ("exp_end_date", "due_date") if field in permitted), ""
			)
		if self.deadlines["deadline_field"] not in permitted:
			self.deadlines["deadline_field"] = ""
		self.project_field = "project" if "project" in permitted else None
		self.as_of = getdate()
		if self.mode == "multi":
			self.link_field, self.link_doctype = _child_link_field(self.group_field.options)

	def get_list(self, fields, extra=(), **kwargs):
		if self.columns == []:
			return []
		filters = [*self.filters, *extra]
		if self.columns is not None:
			filters.append([self.doctype, self.status, "in", self.columns])
		return frappe.get_list(
			self.doctype, fields=fields, filters=filters, or_filters=self.or_filters, **kwargs
		)

	def projection(self):
		fields = ["name", self.status, self.parent_field]
		if self.mode == "field":
			fields.append(self.grouping)
		if self.mode == "deadlines":
			fields.extend((self.deadlines["deadline_field"], self.project_field))
		return list(dict.fromkeys(field for field in fields if field))

	def membership(self, rows, deadline_bucket=None):
		"""Return the distinct lanes of each document in a projected batch."""
		if self.mode in ("assign", "multi"):
			mapping = defaultdict(set)
			for names in batches([row["name"] for row in rows]):
				if self.mode == "assign":
					table, parent, value = "ToDo", "reference_name", "allocated_to"
					filters = {
						"reference_type": self.doctype, parent: ("in", names),
						"status": ACTIVE_ASSIGN_TODO_STATUS,
					}
				else:
					table, parent, value = self.group_field.options, "parent", self.link_field
					filters = {
						"parenttype": self.doctype, "parentfield": self.grouping,
						parent: ("in", names),
					}
				for row in frappe.get_all(table, filters=filters, fields=[parent, value], distinct=True):
					if row.get(value):
						mapping[row[parent]].add(str(row[value]))
			return [mapping.get(row["name"]) or ("",) for row in rows]
		if self.mode == "field":
			return [(lane_key(row.get(self.grouping)),) for row in rows]
		if self.mode == "deadlines":
			bucket = deadline_bucket or self.deadline_bucket(rows)
			return [(bucket(row),) for row in rows]
		return [() for _ in rows]

	def deadline_bucket(self, rows):
		return deadline_classifier(
			(row.get(self.project_field) for row in rows if self.project_field),
			deadline_field=self.deadlines["deadline_field"],
			attention_days=self.deadlines["attention_days"],
			status_field=self.status,
			deadline_columns=self.deadlines["deadline_columns"],
			as_of=self.as_of,
		)

	def parents_on_board(self, rows):
		if not self.parent_field:
			return set()
		parents = list({row[self.parent_field] for row in rows if row.get(self.parent_field)})
		return {
			parent["name"]
			for names in batches(parents)
			for parent in self.get_list(["name"], [["name", "in", names]], distinct=True, limit_page_length=0)
		}

	def ordered_rows(self, fields, filters, limit, after=None):
		table = f"`tab{self.doctype}`"
		options = {"order_by": f"{table}.modified desc, {table}.name desc", "limit_page_length": limit}
		if not after:
			return self.get_list(fields, filters, **options)
		modified, name = after
		rows = self.get_list(
			fields, [*filters, ["modified", "=", modified], ["name", "<", name]], **options
		)
		if len(rows) < limit:
			options["limit_page_length"] = limit - len(rows)
			rows.extend(self.get_list(fields, [*filters, ["modified", "<", modified]], **options))
		return rows

	def page(self, fields, *, column=None, lane=None, start=0, page_length=20, cursor=None):
		"""Scan only the necessary ordered candidates, then load the chosen cards."""
		use_cursor = cursor is not None
		after = None
		if use_cursor and cursor != "first":
			token = frappe.parse_json(cursor) if isinstance(cursor, str) else cursor
			if not isinstance(token, (tuple, list)) or len(token) != 2 or not all(
				isinstance(item, str) and item for item in token
			):
				frappe.throw(_("Invalid Kanban page position."))
			after = (get_datetime(token[0]), token[1])

		limit = max(1, cint(page_length) or 20)
		skip = 0 if use_cursor else max(0, cint(start))
		filters = [[self.status, "=", column]] if column is not None else []
		if lane is not None and self.mode == "field":
			filters.append([self.grouping, "=", lane] if lane else [self.grouping, "is", "not set"])
		check_membership = lane is not None and self.mode in ("assign", "multi", "deadlines")
		needs_projection = self.parent_field or check_membership
		read_fields = self.projection() if needs_projection else list(fields)
		read_fields = list(dict.fromkeys([*read_fields, "name", "modified"]))
		deadline_bucket = self.deadline_bucket([]) if check_membership and self.mode == "deadlines" else None
		selected = []
		while len(selected) < limit + 1:
			batch_size = BATCH_SIZE if needs_projection else min(BATCH_SIZE, limit + 1 + skip)
			rows = self.ordered_rows(read_fields, filters, batch_size, after)
			if not rows:
				break
			# Flat filters can join child tables. Advance by document key and count
			# each matching parent once, including at the batch boundary.
			rows_by_name = {row["name"]: row for row in rows}
			unique = list(rows_by_name.values())
			parents = self.parents_on_board(unique)
			if check_membership:
				keys = self.membership(unique, deadline_bucket)
				unique = [row for row, memberships in zip(unique, keys, strict=True) if lane in memberships]
			for row in unique:
				if self.parent_field and row.get(self.parent_field) in parents:
					continue
				if skip:
					skip -= 1
					continue
				selected.append(row)
				if len(selected) == limit + 1:
					break
			last = rows[-1]
			after = (last["modified"], last["name"])
			if len(rows) < batch_size:
				break

		has_more = len(selected) > limit
		selected = selected[:limit]
		next_cursor = None
		if selected and has_more:
			next_cursor = [str(selected[-1]["modified"]), selected[-1]["name"]]
		if selected and needs_projection:
			by_name = {}
			for names in batches([row["name"] for row in selected]):
				cards = self.get_list(fields, [["name", "in", names]], distinct=True, limit_page_length=0)
				by_name.update((row["name"], row) for row in cards)
			selected = [by_name[row["name"]] for row in selected if row["name"] in by_name]
		return selected, next_cursor

	def totals(self):
		"""Return columns, cells and the lane keys, without loading card fields."""
		columns = Counter(dict.fromkeys(self.columns or (), 0))
		cells = defaultdict(Counter)
		lane_keys = set()
		if self.mode in ("off", "field") and not self.parent_field:
			group_by = list(dict.fromkeys(
				[self.status, self.grouping] if self.mode == "field" else [self.status]
			))
			# Use the board DocType's name even when Frappe joins a child-table filter.
			rows = self.get_list(
				[*group_by, f"count(distinct `tab{self.doctype}`.name) as total"],
				group_by=", ".join(f"`tab{self.doctype}`.`{field}`" for field in group_by),
				limit_page_length=0, order_by=None,
			)
			for row in rows:
				status, count = row[self.status], int(row["total"])
				columns[status] += count
				if self.mode == "field":
					key = lane_key(row.get(self.grouping))
					cells[key][status] += count
					lane_keys.add(key)
			return columns, cells, lane_keys

		rows = self.get_list(self.projection(), distinct=True, limit_page_length=0)
		board_names = {row["name"] for row in rows} if self.parent_field else set()
		deadline_bucket = self.deadline_bucket(rows) if self.mode == "deadlines" else None
		for batch in batches(rows):
			for row, keys in zip(batch, self.membership(batch, deadline_bucket), strict=True):
				lane_keys.update(keys)
				if self.parent_field and row.get(self.parent_field) in board_names:
					continue
				status = row[self.status]
				columns[status] += 1
				for key in keys:
					cells[key][status] += 1
		return columns, cells, lane_keys

	def lanes(self, keys):
		if self.mode == "off":
			return []
		if self.mode == "deadlines":
			return [
				{"key": "overdue", "label": _("Overdue")},
				{"key": "attention", "label": _("Deadline Approaching")},
				{"key": "planned", "label": _("On Track")},
				{"key": "none", "label": _("No Deadline")},
			]
		keys = sorted(set(keys) - {""})
		if self.mode == "field" and self.group_field.fieldtype == "Select":
			keys = _select_options(self.group_field)
			titles = {value: _(value, context=self.doctype) for value in keys}
		elif self.mode == "assign" or self.group_field.fieldtype == "User":
			titles = {
				row["name"]: row.get("full_name") for batch in batches(keys)
				for row in frappe.get_all("User", fields=["name", "full_name"], filters={"name": ["in", batch]})
			}
		elif self.mode == "multi" or self.group_field.fieldtype == "Link":
			doctype = self.link_doctype if self.mode == "multi" else self.group_field.options
			titles = {key: value for batch in batches(keys) for key, value in _link_titles(doctype, batch).items()}
		else:
			titles = {}
		return [
			{"key": key, "label": titles.get(key) or key} for key in dict.fromkeys(keys)
		] + [{"key": "", "label": _("Unassigned")}]


def lane_key(value):
	return "" if value in (None, "") else str(value)
