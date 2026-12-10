from dataclasses import dataclass

from textual.widgets import DataTable

from idotmatrix.tui.files import fit_name, format_size

NAME_COLUMN_MIN_WIDTH = 4
SIZE_COLUMN_WIDTH = 8
UPLOAD_COLUMN_WIDTH = 6
# the width of the cell padding of the four columns, and the mark column
TABLE_FIXED_WIDTH = 1 + 8 + SIZE_COLUMN_WIDTH + UPLOAD_COLUMN_WIDTH
DEFAULT_TABLE_WIDTH = 60


@dataclass(frozen=True)
class MediaRow:
    """A row of a `MediaTable`: the size of the file and the seconds it takes to send are empty when not known."""
    key: str
    name: str
    size: int | None = None
    upload_seconds: float | None = None
    mark: str = ""


def format_upload(seconds: float | None) -> str:
    if seconds is None:
        return ""
    return f"{seconds:.1f} s" if seconds < 10 else f"{seconds:.0f} s"


class MediaTable(DataTable):
    """
    The list of pictures and animations, the same on every page that has one (the files, the cloud gallery): a mark,
    the name, the size of the file, and how long it takes to send it to the display.
    """

    def fill(self, rows: list[MediaRow]) -> int:
        """Shows the rows, the name as wide as the table allows. Returns the width of the name column."""
        width = self.size.width - self.scrollbar_size_vertical or DEFAULT_TABLE_WIDTH
        name_width = max(width - TABLE_FIXED_WIDTH, NAME_COLUMN_MIN_WIDTH)
        self.clear(columns=True)
        self.add_column("", width=1, key="mark")
        self.add_column("Name", width=name_width, key="name")
        self.add_column("Size", width=SIZE_COLUMN_WIDTH, key="size")
        self.add_column("Upload", width=UPLOAD_COLUMN_WIDTH, key="upload")
        for row in rows:
            self.add_row(row.mark, fit_name(row.name, name_width), "" if row.size is None else format_size(row.size),
                         format_upload(row.upload_seconds), key=row.key)
        return width

    def set_size(self, key: str, size: int | None) -> None:
        self._set(key, "size", "" if size is None else format_size(size))

    def set_upload(self, key: str, seconds: float | None) -> None:
        self._set(key, "upload", format_upload(seconds))

    def set_mark(self, key: str, mark: str) -> None:
        self._set(key, "mark", mark)

    def _set(self, key: str, column: str, value: str) -> None:
        if key in self.rows:
            self.update_cell(key, column, value)
