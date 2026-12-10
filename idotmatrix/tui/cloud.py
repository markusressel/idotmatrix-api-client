import asyncio
import logging
import shutil
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.widgets.data_table import CellDoesNotExist, RowDoesNotExist
from textual.widgets import DataTable, OptionList, Static
from textual.widgets.option_list import Option

from idotmatrix.tui import convert
from idotmatrix.tui.files import format_size
from idotmatrix.tui.pages import PageScreen
from idotmatrix.tui.preview import Fitted, PixelPreviewWidget, PreviewWidget
from idotmatrix.util import cloud_gallery, image_utils
from idotmatrix.util.cloud_gallery import CATEGORIES, CloudError, CloudItem, CloudPage

logging = logging.getLogger(__name__)

PREVIEW_DELAY_SECONDS = 0.15


class CloudTable(DataTable):
    """The list of animations: ← goes back to the categories, the page keys turn the pages of the gallery."""

    BINDINGS = [
        Binding("left", "screen.to_categories", "Categories", show=False),
        Binding("pagedown", "screen.turn(1)", "Next page", show=False),
        Binding("pageup", "screen.turn(-1)", "Previous page", show=False),
    ]


class CloudScreen(PageScreen):
    """The animations the vendor offers for the size of the display: show one on the display or save it."""

    page_id = "cloud"
    BINDINGS = [
        Binding("enter", "show", "Show"),
        Binding("s", "save", "Save"),
        Binding("n", "turn(1)", "Next page"),
        Binding("p", "turn(-1)", "Previous page"),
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
    CloudScreen #items { width: 1fr; height: 1fr; border: round $primary-darken-1; border-title-color: $primary;
                         padding: 0 1; background: transparent; }
    CloudScreen #cloud-preview-box { width: 1fr; height: 1fr; margin-left: 1; border: round $primary;
                                     border-title-color: $primary; padding: 0 1; }
    CloudScreen #cloud-preview { height: 1fr; min-height: 8; }
    CloudScreen #cloud-preview-warning { height: auto; display: none; color: $warning; text-style: bold;
                                         text-align: center; }
    CloudScreen #cloud-preview-warning.visible { display: block; }
    CloudScreen #items:focus { border: round $accent; }
    CloudScreen #cloud-lists { height: 1fr; }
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
        self._preview_timer = None
        self._previewed: int | None = None
        self._converted: dict[tuple[int, str], int] = {}  # the bytes to send of an animation, by the options

    def content(self) -> ComposeResult:
        with Horizontal(id="cloud"):
            categories = OptionList(*[Option(title, id=name) for name, title in CATEGORIES], id="categories")
            categories.border_title = "Gallery"
            yield categories
            with Vertical(id="right"):
                with Horizontal(id="cloud-lists"):
                    items = CloudTable(id="items", cursor_type="row", zebra_stripes=False)
                    items.border_title = "Animations"
                    yield items
                    with Vertical(id="cloud-preview-box") as box:
                        box.border_title = "On the display"
                        pixel_image = getattr(self.app, "_pixel_image", None)
                        if pixel_image is not None:
                            yield PixelPreviewWidget(pixel_image, id="cloud-preview")
                        else:
                            yield PreviewWidget(id="cloud-preview")
                        yield Static("", id="cloud-preview-warning")
                yield Static("", id="cloud-info")

    def on_mount(self) -> None:
        self.query_one("#categories", OptionList).highlighted = 0
        self.query_one("#items", CloudTable).focus()

    def on_screen_resume(self) -> None:
        if self._listing is None and not self._fetching:
            self._load()
        self._play_preview(True)

    def on_screen_suspend(self) -> None:
        self._play_preview(False)

    def _play_preview(self, playing: bool) -> None:
        """The animation runs only while the page is shown."""
        try:
            preview = self.query_one("#cloud-preview")
        except NoMatches:
            return
        preview.resume() if playing else preview.pause()

    @on(Fitted)
    def _fitted(self, event: Fitted) -> None:
        """Says when the preview is drawn with fewer pixels than the display has: it then lacks details."""
        event.stop()  # the warning of the files page is not for this preview
        try:
            warning = self.query_one("#cloud-preview-warning", Static)
        except NoMatches:
            return
        (shown_width, shown_height), (actual_width, actual_height) = event.shown, event.actual
        too_small = actual_width > shown_width > 0
        warning.set_class(too_small, "visible")
        if too_small:
            warning.update(f"⚠ too small: drawn at {shown_width}x{shown_height} of {actual_width}x{actual_height} "
                           "pixels, enlarge the terminal for an exact picture")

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
        items = self.query_one("#items", CloudTable)
        items.clear(columns=True)
        items.add_column("", width=1, key="cached")
        items.add_column("ID", width=8, key="id")
        items.add_column("Screen", width=6, key="screen")
        items.add_column("File", width=7, key="file")
        items.add_column("Upload", width=7, key="upload")
        items.add_column("Added", width=10, key="uploaded")
        folder = self._cache_folder()
        for item in result.items:
            file, upload = self._sizes(item, folder)
            items.add_row(self._mark(item, folder), f"#{item.file_id}", f"{item.width}x{item.height}", file, upload,
                          item.uploaded[:10], key=str(item.file_id))
        title = next((title for name, title in CATEGORIES if name == self._current_category), self._current_category)
        items.border_title = f"{title}  page {result.page}/{result.total_pages}  ({result.total_count})"
        if result.items:
            items.move_cursor(row=0)
            width, height = self._display_size
            generic = cloud_gallery.category_name(self._current_category, width, height) == cloud_gallery.GENERIC_CATEGORY
            note = f"  No list for {width}x{height}, this is the generic one." if generic else ""
            self._info(f"Enter shows the animation on the display, s saves it into the folder of the files.{note}")
        else:
            self._info("Nothing here for this size of display.")

    @staticmethod
    def _mark(item: CloudItem, folder: Path) -> str:
        """● for an animation that is downloaded already."""
        return "●" if (folder / item.file_name).is_file() else ""

    def _sizes(self, item: CloudItem, folder: Path) -> tuple[str, str]:
        """The size of the file and the time it takes to send it. The server does not tell the size, so both are only
        known for downloaded animations: the time is exact once the animation was converted for the preview (with the
        options of that moment), before that it is estimated from the file (~)."""
        try:
            size = (folder / item.file_name).stat().st_size
        except OSError:
            return "", ""
        converted = self._converted.get((item.file_id, self.app.session.options.summary()))
        if converted is not None:
            return format_size(size), f"{converted / 1024 * convert.UPLOAD_SECONDS_PER_KB:.0f} s"
        return format_size(size), f"~{size / 1024 * convert.UPLOAD_SECONDS_PER_KB:.0f} s"

    def _refresh_mark(self, item: CloudItem) -> None:
        folder = self._cache_folder()
        file, upload = self._sizes(item, folder)
        try:
            table = self.query_one("#items", CloudTable)
            for column, value in (("cached", self._mark(item, folder)), ("file", file), ("upload", upload)):
                table.update_cell(str(item.file_id), column, value)
        except (NoMatches, CellDoesNotExist, RowDoesNotExist):
            return

    def _selected(self) -> CloudItem | None:
        if self._listing is None:
            return None
        highlighted = self.query_one("#items", CloudTable).cursor_row
        if highlighted is None or not 0 <= highlighted < len(self._listing.items):
            return None
        return self._listing.items[highlighted]

    def _cache_folder(self):
        """Where downloads are kept: below the size of the display and the category, f.e. `cloud/64x64/Daily`."""
        width, height = self._display_size
        title = next((title for name, title in CATEGORIES if name == self._current_category), "other")
        return self.app.config_dir / "cloud" / f"{width}x{height}" / title

    def _as_is(self, path: Path, data: bytes) -> bool:
        """Whether an animation of the gallery is sent as it is, like the official app does: it is made for the
        display and the smallest that way. Not with a label, a size limit it exceeds, or if it does not fit."""
        options = self.app.session.options
        if options.overlay_for(path) is not None:
            return False
        if options.max_size_kb is not None and len(data) > options.max_size_kb * 1024:
            return False
        return image_utils.gif_unfit_reason(data, self._display_size) is None

    # the preview of the highlighted animation: only for downloaded ones, a request per highlight would be too much

    def _schedule_preview(self) -> None:
        if self._preview_timer is not None:
            self._preview_timer.stop()
        self._preview_timer = self.set_timer(PREVIEW_DELAY_SECONDS, self._start_preview)

    def _start_preview(self) -> None:
        item = self._selected()
        widget = self.query_one("#cloud-preview")
        self._previewed = item.file_id if item else None
        if item is None:
            widget.show_message("")
            return
        path = cloud_gallery.cached(item, self._cache_folder())
        if path is None:
            widget.show_message("not downloaded yet\n\nEnter downloads it\nand shows it on the display")
            return
        widget.show_message("converting…")
        options = self.app.session.options
        size = self._display_size
        self.run_worker(lambda: self._convert(item, path, size, options), thread=True, exclusive=True,
                        group="cloud-preview")

    def _convert(self, item: CloudItem, path: Path, size: tuple[int, int], options) -> None:
        try:
            data = path.read_bytes()
            if self._as_is(path, data):
                preview = convert.decode_gif(data)
            else:
                preview = convert.convert(path, size, options)
        except Exception as e:
            logging.exception(f"could not convert {path}")
            self.app.call_from_thread(self._show_preview_error, item, e)
            return
        self.app.call_from_thread(self._show_preview, item, preview)

    def _show_preview(self, item: CloudItem, preview) -> None:
        if item.file_id != self._previewed:
            return
        self._converted[(item.file_id, self.app.session.options.summary())] = preview.size_bytes
        self._refresh_mark(item)
        try:
            self.query_one("#cloud-preview").show_frames(preview.frames, preview.durations)
        except NoMatches:
            return
        self._info(f"{len(preview.frames)} frames, {preview.size_bytes / 1024:.0f} KB to send, "
                   f"about {preview.upload_seconds:.0f} s")

    def _show_preview_error(self, item: CloudItem, error: Exception) -> None:
        if item.file_id == self._previewed:
            try:
                self.query_one("#cloud-preview").show_message(f"cannot be shown: {error}")
            except NoMatches:
                return

    @on(DataTable.RowHighlighted, "#items")
    def _item_highlighted(self) -> None:
        self._schedule_preview()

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

    @on(DataTable.RowSelected, "#items")
    def _item_selected(self) -> None:
        self.action_show()

    def action_to_categories(self) -> None:
        self.query_one("#categories", OptionList).focus()

    def action_to_items(self) -> None:
        self.query_one("#items", CloudTable).focus()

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
            self._schedule_preview()
            self._refresh_mark(item)
            data = await asyncio.to_thread(path.read_bytes)
            if self._as_is(path, data):
                await app.client.gif.upload_gif_data(data, progress=app._upload_progress(f"Showing {item.file_name}"))
                app.notify(f"Showing {item.file_name} as it is")
            else:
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
            self._schedule_preview()
            self._refresh_mark(item)
            app.notify(f"Saved {target}")

        self.run_worker(save(), name="cloud-save", group="cloud-save")
