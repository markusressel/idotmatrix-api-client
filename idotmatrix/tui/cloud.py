import asyncio
import logging
import shutil

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from idotmatrix.tui.pages import PageScreen
from idotmatrix.util import cloud_gallery
from idotmatrix.util.cloud_gallery import CATEGORIES, CloudError, CloudItem, CloudPage

logging = logging.getLogger(__name__)


class CloudScreen(PageScreen):
    """The animations the vendor offers for the size of the display: show one on the display or save it."""

    page_id = "cloud"
    BINDINGS = [
        Binding("enter", "show", "Show"),
        Binding("s", "save", "Save"),
        Binding("n,pagedown", "turn(1)", "Next page"),
        Binding("p,pageup", "turn(-1)", "Previous page"),
        Binding("left", "to_categories", "Categories", show=False),
        Binding("right", "to_items", "Animations", show=False),
        Binding("r", "reload", "Reload", show=False),
    ]
    DEFAULT_CSS = """
    CloudScreen #cloud { height: 1fr; padding: 0 1; }
    CloudScreen #categories { width: 22; height: 1fr; border: round $primary; border-title-color: $primary;
                              padding: 0 1; background: transparent; }
    CloudScreen #categories:focus { border: round $accent; }
    CloudScreen #right { width: 1fr; margin-left: 1; }
    CloudScreen #items { height: 1fr; border: round $primary-darken-1; border-title-color: $primary; padding: 0 1;
                         background: transparent; }
    CloudScreen #items:focus { border: round $accent; }
    CloudScreen #cloud-info { height: auto; padding: 0 1; color: $text-muted; }
    """

    def __init__(self) -> None:
        super().__init__()
        self._cache: dict[tuple[str, int, int, int], CloudPage] = {}
        self._current_category = CATEGORIES[0][0]
        self._page_number = 1
        self._listing: CloudPage | None = None
        self._fetching = False
        self._fetching_key: tuple[str, int, int, int] | None = None

    def content(self) -> ComposeResult:
        with Horizontal(id="cloud"):
            categories = OptionList(*[Option(title, id=name) for name, title in CATEGORIES], id="categories")
            categories.border_title = "Gallery"
            yield categories
            with Vertical(id="right"):
                items = OptionList(id="items")
                items.border_title = "Animations"
                yield items
                yield Static("", id="cloud-info")

    def on_mount(self) -> None:
        self.query_one("#categories", OptionList).highlighted = 0
        self.query_one("#items", OptionList).focus()

    def on_screen_resume(self) -> None:
        if self._listing is None and not self._fetching:
            self._load()

    # what is shown

    @property
    def _display_size(self) -> tuple[int, int]:
        return tuple(self.app.canvas_size)

    def _info(self, text: str) -> None:
        self.query_one("#cloud-info", Static).update(text)

    def _load(self) -> None:
        width, height = self._display_size
        key = (self._current_category, width, height, self._page_number)
        if key in self._cache:
            self._show_page(self._cache[key])
            return
        if self._fetching and self._fetching_key == key:
            return
        self._fetching, self._fetching_key = True, key
        self._info("Loading ...")
        self.run_worker(self._fetch(key), name="cloud", exclusive=True, group="cloud")

    async def _fetch(self, key: tuple[str, int, int, int]) -> None:
        category, width, height, page = key
        try:
            result = await asyncio.to_thread(cloud_gallery.list_items, category, width, height, page)
        except CloudError as e:
            logging.warning("could not load the gallery: %s", e)
            self._fetching = False
            self._info(f"Could not load the list: {e}  (r to try again)")
            return
        self._fetching = False
        self._cache[key] = result
        self._show_page(result)

    def _show_page(self, result: CloudPage) -> None:
        self._listing = result
        items = self.query_one("#items", OptionList)
        items.clear_options()
        items.add_options([Option(self._label(item), id=str(item.file_id)) for item in result.items])
        title = next((title for name, title in CATEGORIES if name == self._current_category), self._current_category)
        items.border_title = f"{title}  page {result.page}/{result.total_pages}  ({result.total_count})"
        if result.items:
            items.highlighted = 0
            width, height = self._display_size
            generic = cloud_gallery.category_name(self._current_category, width, height) == cloud_gallery.GENERIC_CATEGORY
            note = f"  No list for {width}x{height}, this is the generic one." if generic else ""
            self._info(f"Enter shows the animation on the display, s saves it into the folder of the files.{note}")
        else:
            self._info("Nothing here for this size of display.")

    @staticmethod
    def _label(item: CloudItem) -> str:
        return f"#{item.file_id}  {item.width}x{item.height}  {item.uploaded[:10]}"

    def _selected(self) -> CloudItem | None:
        if self._listing is None:
            return None
        highlighted = self.query_one("#items", OptionList).highlighted
        if highlighted is None or highlighted >= len(self._listing.items):
            return None
        return self._listing.items[highlighted]

    def _cache_folder(self):
        """Where downloads are kept: below the size of the display and the category, f.e. `cloud/64x64/Daily`."""
        width, height = self._display_size
        title = next((title for name, title in CATEGORIES if name == self._current_category), "other")
        return self.app.config_dir / "cloud" / f"{width}x{height}" / title

    # the keys

    @on(OptionList.OptionHighlighted, "#categories")
    def _category_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option.id == self._current_category and self._listing is not None:
            return
        self._current_category, self._page_number, self._listing = event.option.id, 1, None
        if self.is_current:
            self._load()

    @on(OptionList.OptionSelected, "#categories")
    def _category_selected(self) -> None:
        self.action_to_items()

    @on(OptionList.OptionSelected, "#items")
    def _item_selected(self) -> None:
        self.action_show()

    def action_to_categories(self) -> None:
        self.query_one("#categories", OptionList).focus()

    def action_to_items(self) -> None:
        self.query_one("#items", OptionList).focus()

    def action_reload(self) -> None:
        self._cache.clear()
        self._listing = None
        self._load()

    def action_turn(self, step: int) -> None:
        if self._listing is None or self._fetching:
            return
        page = self._page_number + step
        if page < 1 or page > self._listing.total_pages:
            return
        self._page_number, self._listing = page, None
        self._load()

    def action_show(self) -> None:
        item = self._selected()
        if item is None:
            return
        app, folder = self.app, self._cache_folder()

        async def show() -> None:
            try:
                path = await asyncio.to_thread(cloud_gallery.download, item, folder)
            except CloudError as e:
                app.notify(str(e), severity="error", timeout=10)
                return
            await app._show(path)

        app.run_device(f"Showing {item.file_name}", show)

    def action_save(self) -> None:
        item = self._selected()
        if item is None:
            return
        app, folder = self.app, self._cache_folder()

        async def save() -> None:
            try:
                path = await asyncio.to_thread(cloud_gallery.download, item, folder)
            except CloudError as e:
                app.notify(str(e), severity="error", timeout=10)
                return
            target = app.folder / item.file_name
            try:
                await asyncio.to_thread(shutil.copyfile, path, target)
            except OSError as e:
                app.notify(f"Could not save {target}: {e}", severity="error", timeout=10)
                return
            app.notify(f"Saved {target}")

        self.run_worker(save(), name="cloud-save", group="cloud-save")
