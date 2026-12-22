"""Default navigation and personal lists contributed to Dinext."""

CARDS = (
    {
        "section": "My Work",
        "element_type": "Workspace",
        "target": "Моя доска",
        "label": "My Board",
        "description": "Personal Kanban workspace with the My Kanban board for tracking your work visually.",
        "icon": "kanban",
    },
)

SECTIONS = ({"section": "My Work", "list_limit": 5, "card_columns": 3},)

LISTS = (
    {
        "section": "My Work",
        "document_type": "Task",
        "show_quick_create": 1,
        "show_assigned": 1,
        "show_liked": 0,
        "show_attention": 1,
        "attention_filter": [
            ["Task", "status", "=", "Overdue", False],
            ["Task", "type", "!=", "Issue", False],
        ],
        "list_filter": [
            ["Task", "type", "!=", "Issue", False],
            ["Task", "status", "not in", ["Completed", "Cancelled"], False],
        ],
    },
)


def provide():
    return {
        "priority": 60,
        "sources": {
            "Dinext": {
                "items": CARDS,
                "sections": SECTIONS,
                "lists": LISTS,
                "fallback": True,
            }
        },
    }
