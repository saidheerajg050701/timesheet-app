"""Which project or task a line of a file means (Change 20, D-221; Change 22, D-230): the one
rule the projects file and the tasks file share.

A line finds an existing one by its code, or — when the line has no code — by its name. A new
code adds one with it, or gives the code to the one item of that name still without a code (Code
pending): how HR fills codes in bulk. A name or a code may come once per file. Merged items are
never found (they have no code and are closed).
"""

from apps.projects.services.codes import normalize


class Lookup:
    """`items`: every unmerged project (or task); `codes`: codes.PROJECTS or codes.TASKS;
    `review`: where HR sets the codes of Code pending ones."""

    def __init__(self, items, codes, review):
        self.codes, self.noun, self.review = codes, codes.noun, review
        self.by_code = {item.code: item for item in items if item.code}
        self.by_name = {}
        for item in items:
            self.by_name.setdefault(item.name.casefold(), []).append(item)
        self.seen = {}

    def find(self, cells, name, code):
        """(the existing item or None, the new code or None) for this line; problems go to
        `cells`."""
        code = normalize(code)
        same_name = self.by_name.get(name.casefold(), [])
        item, new_code = None, None
        if code:
            item = self.by_code.get(code)
            if item is None:
                new_code = code
                if problem := self.codes.format_problem(code):
                    cells.refuse(problem[0].lower() + problem[1:])
                item = self._pending_of_that_name(cells, name, same_name)
            elif other := next((i for i in same_name if i.pk != item.pk), None):
                cells.refuse(f'the name "{name}" already belongs to {other.reference}.')
        elif len(same_name) > 1:
            names = " and ".join(i.reference for i in same_name)
            cells.refuse(f'{names} are both called "{name}": add the code column to say which.')
        elif same_name:
            item = same_name[0]
        for key in {name.casefold(), code} - {""}:
            if self.seen.get(key, cells.line) != cells.line:
                cells.refuse(f'{self.noun} "{name}" repeats line {self.seen[key]}.')
                break
            self.seen[key] = cells.line
        return item, new_code

    def _pending_of_that_name(self, cells, name, same_name):
        """For a new code: the one item of this name still without a code, which gets it; None
        adds a new one. Refused when the name belongs to one with another code."""
        if coded := [i for i in same_name if i.code]:
            cells.refuse(f'the name "{name}" already belongs to {coded[0].reference}.')
            return None
        if len(same_name) > 1:
            cells.refuse(
                f'{len(same_name)} {self.noun}s called "{name}" have no code yet: set it in '
                f"{self.review}."
            )
            return None
        return same_name[0] if same_name else None
