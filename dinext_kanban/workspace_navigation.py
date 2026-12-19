"""Resolve the native shortcut used by the personal Kanban workspace."""

import frappe
from frappe.desk.utils import slug
from frappe.utils import cint
from frappe.utils.caching import request_cache

LAUNCHER = "My Kanban"
LAUNCHER_HTML = '<span data-kanban-loading role="status"></span>'
LAUNCHER_SCRIPT = """(async () => {
    const route = [...frappe.get_route()];
    const [view, section, private_name] = route;
    if (view !== "Workspaces") return;
    const private_workspace = section === "private";
    const status = root_element.querySelector("[data-kanban-loading]");
    if (status) status.textContent = __("Loading...");
    const target = await frappe.xcall("dinext_kanban.workspace_navigation.get_workspace_board", {
        workspace: private_workspace ? private_name : section,
        private_workspace: Number(private_workspace),
    }).finally(() => {
        if (status) status.textContent = "";
    });
    if (!target || JSON.stringify(frappe.get_route()) !== JSON.stringify(route)) return;
    frappe.route_options = {
        modified: [">=", frappe.datetime.add_months(frappe.datetime.now_date(), -3)],
        _assign: ["like", "%" + frappe.session.user + "%"],
    };
    if (frappe.get_prev_route()?.length) {
        history.replaceState(null, null, frappe.router.make_url(frappe.get_prev_route()));
    }
    frappe.set_route("List", target.doctype, "Kanban", target.board);
})();"""


def launcher_code(script):
	return (script or "").replace("\r\n", "\n").strip()


def kanban_shortcut(workspace):
	return next(
		(item for item in workspace.shortcuts if item.type == "DocType" and item.doc_view == "Kanban"),
		None,
	)


def uses_launcher(workspace):
	try:
		content = frappe.parse_json(workspace.content) or ()
	except ValueError:
		return False
	return any(
		block.get("type") == "custom_block" and block.get("data", {}).get("custom_block_name") == LAUNCHER
		for block in content
	)


@request_cache
def launcher_workspaces():
	# These rows describe the application launcher, not the data visible to a viewer.
	return frozenset(
		frappe.get_all(
			"Workspace Custom Block",
			filters={"custom_block_name": LAUNCHER, "parenttype": "Workspace", "parentfield": "custom_blocks"},
			pluck="parent",
		)
	)


@request_cache
def _is_managed_launcher():
	return launcher_code(frappe.db.get_value("Custom HTML Block", LAUNCHER, "script")) == LAUNCHER_SCRIPT


def _readable_destination(workspace):
	shortcut = kanban_shortcut(workspace)
	if not shortcut or not shortcut.kanban_board or not shortcut.link_to:
		return None
	doctype = shortcut.link_to
	if not frappe.has_permission(doctype, "read"):
		return None

	launcher = frappe.get_cached_doc("Custom HTML Block", LAUNCHER)
	roles = {row.role for row in launcher.roles}
	if (
		not frappe.has_permission("Custom HTML Block", "read", doc=launcher)
		or (roles and roles.isdisjoint(frappe.get_roles()))
	):
		return None

	board = frappe.get_cached_doc("Kanban Board", shortcut.kanban_board)
	if board.reference_doctype != doctype or not board.has_permission("read"):
		return None
	if board.field_name not in frappe.get_meta(doctype).get_permitted_fieldnames(with_virtual_fields=False):
		return None

	# Desk's board switcher uses a permission-aware list, including field permissions.
	rows = frappe.get_list(
		"Kanban Board",
		filters={"name": board.name, "reference_doctype": doctype},
		fields=["name", "reference_doctype"],
		limit_page_length=1,
	)
	if not rows or rows[0].get("reference_doctype") != doctype:
		return None
	return {"doctype": doctype, "board": board.name}


@request_cache
def _destination(workspace_name):
	"""Return (managed, route) for an already identified Workspace."""
	if workspace_name not in launcher_workspaces() or not _is_managed_launcher():
		return False, None
	message_count = len(frappe.local.message_log)
	previous_error = frappe.flags.error_message
	try:
		workspace = frappe.get_cached_doc("Workspace", workspace_name)
		if not uses_launcher(workspace):
			return False, None
		if not frappe.has_permission("Workspace", "read", doc=workspace):
			return True, None
		return True, _readable_destination(workspace)
	except (frappe.DoesNotExistError, frappe.PermissionError):
		del frappe.local.message_log[message_count:]
		frappe.flags.error_message = previous_error
		return True, None


def target_access(target, check):
	if check == "open" and target.kind == "Workspace":
		managed, route = _destination(target.name)
		if managed:
			return route is not None
	return None


@frappe.whitelist()
@frappe.read_only()
def get_workspace_board(workspace: str, private_workspace: int = 0):
	"""Return the destination of a Workspace visible to the current Desk user."""
	if not workspace or frappe.get_cached_value("User", frappe.session.user, "user_type") != "System User":
		return None
	desk = frappe.override_whitelisted_method("frappe.desk.desktop.get_workspace_sidebar_items")
	for page in frappe.get_attr(desk)()["pages"]:
		public = bool(cint(page.get("public")))
		if public == bool(cint(private_workspace)):
			continue
		name, title = page["name"], page.get("title") or ""
		if workspace not in (name, title, slug(name), slug(title)):
			continue
		if not public and page.get("for_user") != frappe.session.user:
			continue
		return _destination(name)[1]
	return None
