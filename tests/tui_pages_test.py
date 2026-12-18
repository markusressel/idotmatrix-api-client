import re
import unittest
from unittest.mock import AsyncMock, MagicMock

from PIL import Image

from tests import TestBase
from tests.tui_test import HAS_TEXTUAL, AppHelpers

from idotmatrix.screensize import ScreenSize
from idotmatrix.tui.canvas import PixelCanvas
from idotmatrix.tui.settings import Options, Session

if HAS_TEXTUAL:
    from idotmatrix.tui.features import FEATURES
    from idotmatrix.tui.forms import Feature, Field

RED = (255, 0, 0)
BLUE = (0, 0, 255)
BLACK = (0, 0, 0)


class TestPixelCanvas(TestBase):

    def test_a_change_is_remembered_once_until_it_is_taken(self):
        canvas = PixelCanvas(8)

        canvas.set(1, 2, RED)
        canvas.set(1, 2, RED)
        canvas.set(3, 3, BLUE)

        self.assertEqual({(1, 2): RED, (3, 3): BLUE}, canvas.take_dirty())
        self.assertEqual({}, canvas.take_dirty())

    def test_a_line_and_a_box(self):
        canvas = PixelCanvas(8)

        canvas.line(0, 0, 3, 3, RED)
        canvas.rectangle(4, 4, 6, 6, BLUE)

        self.assertTrue(all(canvas.get(i, i) == RED for i in range(4)))
        self.assertEqual(BLUE, canvas.get(5, 4))
        self.assertEqual(BLACK, canvas.get(5, 5))  # only the outline

    def test_fill_stops_at_other_colors(self):
        canvas = PixelCanvas(4)
        canvas.line(2, 0, 2, 3, BLUE)

        canvas.fill(0, 0, RED)

        self.assertEqual(RED, canvas.get(1, 3))
        self.assertEqual(BLACK, canvas.get(3, 0))

    def test_undo_and_redo_restore_the_picture_and_mark_it_for_sending(self):
        canvas = PixelCanvas(4)
        canvas.begin()
        canvas.set(0, 0, RED)
        canvas.take_dirty()

        self.assertTrue(canvas.undo())
        self.assertEqual(BLACK, canvas.get(0, 0))
        self.assertEqual({(0, 0): BLACK}, canvas.take_dirty())
        self.assertTrue(canvas.redo())
        self.assertEqual(RED, canvas.get(0, 0))
        self.assertFalse(canvas.redo())

    def test_a_picture_is_scaled_without_smoothing(self):
        canvas = PixelCanvas(4)
        image = Image.new("RGB", (2, 2), RED)
        image.putpixel((1, 1), BLUE)

        canvas.load(image)

        self.assertEqual(BLUE, canvas.get(3, 3))
        self.assertEqual(BLUE, canvas.get(2, 2))
        self.assertEqual(RED, canvas.get(1, 1))

    def test_a_canvas_that_is_wider_than_high(self):
        # GIVEN
        canvas = PixelCanvas((48, 24))
        image = Image.new("RGB", (2, 2), RED)
        image.putpixel((1, 1), BLUE)

        # WHEN
        canvas.load(image)

        # THEN
        self.assertEqual((48, 24), canvas.size)
        self.assertTrue(canvas.inside(47, 23))
        self.assertFalse(canvas.inside(23, 24))
        self.assertEqual(BLUE, canvas.get(24, 12))
        self.assertEqual(RED, canvas.get(23, 11))
        self.assertEqual(48 * 24, len(canvas.everything()))
        self.assertEqual((48, 24), canvas.to_image().size)


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestFeatures(TestBase):

    def test_every_feature_accepts_its_defaults(self):
        for feature in FEATURES:
            with self.subTest(feature=feature.id):
                feature.check(feature.defaults())

    def test_delete_data_asks_about_what_it_deletes(self):
        # GIVEN the button "Delete data" of the Device form, which deletes the 12 slots and nothing else
        device = next(feature for feature in FEATURES if feature.id == "device")
        delete = next(action for action in device.actions if action.label == "Delete data")

        # WHEN its question is read
        # THEN it speaks of the slots and promises no reset
        self.assertIn("slots", delete.confirm)
        self.assertNotIn("reset", delete.confirm.lower())

    def test_the_help_of_the_scoreboard_tells_the_limit_of_the_24x48(self):
        # GIVEN the scoreboard, whose form stops at 99 on the 24x48
        scoreboard = next(feature for feature in FEATURES if feature.id == "scoreboard")

        # WHEN its help is read
        # THEN it does not promise 999 on every display
        self.assertIn("99 on the 24x48", scoreboard.help)

    def test_saved_values_are_used_if_they_still_fit(self):
        feature = Feature("f", "F", "", fields=(Field("n", "N", "int", 5, low=0, high=9),
                                                Field("c", "C", "choice", 1, choices=(("a", 1), ("b", 2)))))

        values = feature.restore({"n": 7, "c": 3})

        self.assertEqual({"n": "7", "c": 1}, values)

    def test_wrong_input_is_explained(self):
        feature = Feature("f", "F", "", fields=(
            Field("n", "Minutes", "int", 5, low=0, high=59), Field("c", "Color", "color", "#fff"),
            Field("t", "From", "time", "22:00")))

        for key, value, message in (("n", "99", "from 0 to 59"), ("n", "x", "number"), ("c", "nope", "not a color"),
                                    ("t", "25:00", "hours and minutes")):
            with self.subTest(key=key, value=value):
                raw = feature.defaults() | {key: value}
                with self.assertRaises(ValueError) as error:
                    feature.check(raw)
                self.assertIn(message, str(error.exception))


class TestSessionOptions(TestBase):

    def test_the_new_options_are_kept_and_bad_ones_are_dropped(self):
        options = Options(image_format="raw", palette="on", shared_palette=True, max_color_error=9.5,
                          background="#112233")
        broken = Options(image_format="jpeg", palette="maybe", shared_palette="yes", max_color_error=500,
                         background="nonsense")

        self.assertEqual(("raw", "on", True, 9.5, "#112233"), (
            options.image_format, options.palette, options.shared_palette, options.max_color_error,
            options.background))
        self.assertEqual(("png", "auto", False, 5.0, "#000000"), (
            broken.image_format, broken.palette, broken.shared_palette, broken.max_color_error, broken.background))
        self.assertFalse(options.png)
        self.assertTrue(options.palletize_for(False))
        self.assertFalse(Options().palletize_for(False))
        self.assertTrue(Options().palletize_for(True))

    def test_the_values_of_the_controls_are_saved(self):
        import tempfile
        from pathlib import Path
        session = Session()
        session.controls["clock"] = {"style": 3}
        session.draw_color = "#00ff00"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.json"
            session.save(path)

            loaded = Session.load(path)

        self.assertEqual({"clock": {"style": 3}}, loaded.controls)
        self.assertEqual("#00ff00", loaded.draw_color)


def _device_client(client):
    for name in ("clock", "text", "color", "effect", "common", "countdown", "chronograph", "scoreboard", "eco",
                 "music_sync", "system", "graffiti"):
        setattr(client, name, MagicMock())
    for module, methods in {
        "clock": ("show",), "text": ("show_text",), "color": ("show_color",), "effect": ("show",),
        "common": ("set_brightness", "turn_on", "turn_off", "set_screen_flipped", "set_time", "get_device_info",
                   "reset"),
        "countdown": ("start", "pause", "restart", "stop"),
        "chronograph": ("start_from_zero", "pause", "resume", "reset"), "scoreboard": ("show",), "eco": ("set_mode",),
        "music_sync": ("set_mic_type",), "system": ("delete_device_data",), "graffiti": ("set_pixels",),
    }.items():
        for method in methods:
            setattr(getattr(client, module), method, AsyncMock())
    client.scoreboard.max_count = 999
    client.image.set_mode = AsyncMock()
    client.image.show_image_pixeldata = AsyncMock()


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestPages(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def test_the_function_keys_switch_between_the_pages(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)

            await pilot.press("f2")
            self.assertEqual("controls", app.screen.page_id)
            await pilot.press("f3")
            self.assertEqual("draw", app.screen.page_id)
            await pilot.press("f2")
            self.assertEqual("controls", app.screen.page_id)
            await pilot.press("f1")
            self.assertIs(app.main_screen, app.screen)

    async def test_ctrl_p_and_the_colon_open_the_command_palette(self):
        from textual.command import CommandPalette
        for key in ("ctrl+p", "colon"):
            with self.subTest(key=key):
                app = self._app()
                async with app.run_test(size=(120, 40)) as pilot:
                    await self._settle(pilot)

                    # WHEN
                    await pilot.press(key)
                    await pilot.pause()

                    # THEN
                    self.assertIsInstance(app.screen, CommandPalette)

    async def test_the_keys_of_the_files_do_nothing_on_the_other_pages(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f2")

            await pilot.press("s", "o")

            self.assertEqual("controls", app.screen.page_id)
            self.client.materials.store.assert_not_awaited()

    async def test_a_button_runs_its_feature_with_the_checked_values(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f2")
            await pilot.pause()

            await pilot.click("#clock-action0")
            await self._until(pilot, lambda: self.client.clock.show.await_count)

            self.client.clock.show.assert_awaited_once_with(
                style=0, show_date=True, hour24=True, color=(255, 255, 255))
            self.assertEqual(0, app.session.controls["clock"]["style"])

    async def test_a_wrong_value_is_reported_and_nothing_is_sent(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f2", "down", "down", "down", "down")  # countdown
            await pilot.pause()
            app.screen.query_one("#countdown").query_one("Input").value = "99:99"

            await pilot.click("#countdown-action0")
            await pilot.pause()

            self.client.countdown.start.assert_not_awaited()
            from idotmatrix.tui.widgets import ErrorLabel
            self.assertIn("minutes:seconds", str(app.screen.query_one("#countdown").query_one(ErrorLabel).render()))

    async def test_drawing_sends_the_pixels_to_the_display_in_the_draw_mode(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()

            await pilot.press("1", "space")
            await self._until(pilot, lambda: self.client.graffiti.set_pixels.await_count > 1)

            self.client.image.set_mode.assert_awaited_once()
            sent = {}
            for call in self.client.graffiti.set_pixels.await_args_list:
                sent.setdefault(call.args[0], []).extend(call.args[1])
            self.assertIn((32, 32), sent[(255, 0, 0)])  # the cursor starts in the middle
            self.assertEqual(64 * 64 - 1, len(sent[(0, 0, 0)]))

    async def test_quitting_on_the_draw_page_keeps_the_drawing(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()

            # GIVEN a pixel painted on the Draw page
            await pilot.press("1", "space")
            await pilot.pause()

            # WHEN the terminal UI quits from the Draw page
            await pilot.press("q")
            await pilot.pause()

        # THEN the drawing is saved for the next run
        with Image.open(self.session_path.parent / "canvas.png") as saved:
            self.assertEqual(RED, saved.convert("RGB").getpixel((32, 32)))

    async def test_a_display_of_another_size_scales_the_drawing_instead_of_dropping_it(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()
            # GIVEN a drawing on a 64x64 canvas that fills it with red
            await pilot.press("1", "f")
            await pilot.pause()
            await pilot.press("f1")
            await pilot.pause()

            # WHEN the terminal UI learns another size of the display and the Draw page is opened again
            app.canvas_size = (48, 24)
            await pilot.press("f3")
            await pilot.pause()

            # THEN the drawing is scaled to the new size, not replaced by a blank canvas
            self.assertEqual((48, 24), app.screen.canvas.size)
            self.assertEqual(RED, app.screen.canvas.get(0, 0))
            await pilot.press("f1")
            await pilot.pause()

        with Image.open(self.session_path.parent / "canvas.png") as saved:
            self.assertEqual(RED, saved.convert("RGB").getpixel((0, 0)))

    async def test_a_relative_path_to_save_the_drawing_starts_at_the_folder_of_the_files(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()

            # WHEN the drawing is saved under a relative path
            await pilot.press("w")
            await pilot.pause()
            app.screen.query_one("#text").value = "art/mine"
            (self.folder / "art").mkdir()
            await pilot.click("#ok")
            await pilot.pause()

            # THEN it is in the folder of the files page, like o opens it
            self.assertTrue((self.folder / "art" / "mine.png").is_file())

    async def test_the_canvas_has_the_shape_of_a_24x48_display(self):
        # GIVEN a display that is 48 pixels wide and 24 high
        self.client.screen_size = ScreenSize.SIZE_24x48
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()

            # WHEN
            await pilot.press("1", "space")
            await self._until(pilot, lambda: self.client.graffiti.set_pixels.await_count > 1)

            # THEN
            self.assertEqual("Canvas 48x24", app.screen.query_one("#canvas-box").border_title)
            sent = {}
            for call in self.client.graffiti.set_pixels.await_args_list:
                sent.setdefault(call.args[0], []).extend(call.args[1])
            self.assertIn((24, 12), sent[(255, 0, 0)])  # the cursor starts in the middle
            self.assertEqual(48 * 24 - 1, len(sent[(0, 0, 0)]))


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestWidgets(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def _open_feature(self, pilot, app, downs: int):
        await self._settle(pilot)
        await pilot.press("f2", *["down"] * downs, "enter")
        await pilot.pause()

    async def test_arrows_change_a_number_and_up_down_move_between_fields(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._open_feature(pilot, app, 1)  # text: the text field has the focus

            await pilot.press("down", "right", "right", "pageup")  # the font size: 16 + 2 + 10

            from idotmatrix.tui.widgets import NumberField
            self.assertEqual("28", app.screen.query_one("#text").query_one(NumberField).raw)
            await pilot.press("5")
            self.assertEqual("5", app.screen.query_one("#text").query_one(NumberField).raw)

    async def test_enter_in_the_text_shows_it_on_the_display(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._open_feature(pilot, app, 1)

            await pilot.press("enter")
            await self._until(pilot, lambda: self.client.text.show_text.await_count)

            self.assertEqual("Hello", self.client.text.show_text.await_args.args[0])

    async def test_a_toggle_applies_the_clock_at_once(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._open_feature(pilot, app, 0)

            await pilot.press("down", "space")  # the date
            await self._until(pilot, lambda: self.client.clock.show.await_count)

            self.assertFalse(self.client.clock.show.await_args.kwargs["show_date"])

    async def test_the_color_names_of_html_are_accepted(self):
        from idotmatrix.tui.widgets import try_color
        self.assertEqual((255, 99, 71), try_color("tomato"))
        self.assertEqual((255, 99, 71), try_color("#ff6347"))
        self.assertIsNone(try_color("nonsense"))

    async def test_the_scoreboard_counts_and_sends(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._open_feature(pilot, app, 6)  # scoreboard

            await pilot.press("up", "up", "right", "up")
            await self._until(pilot, lambda: self.client.scoreboard.show.await_args
                              and self.client.scoreboard.show.await_args.args == (2, 1))

    async def test_the_brightness_and_the_power_are_on_every_page(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3", "f5", "f5")
            await self._until(pilot, lambda: self.client.common.set_brightness.await_count)
            await pilot.press("f7")
            await self._until(pilot, lambda: self.client.common.turn_off.await_count)

            self.assertEqual(90, self.client.common.set_brightness.await_args.args[0])

    async def test_a_click_on_a_page_in_the_title_shows_it(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)

            await pilot.click("#tab-controls")

            self.assertEqual("controls", app.screen.page_id)

    async def test_a_click_on_a_color_of_the_palette_uses_it(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()

            await pilot.click("#palette", offset=(7, 0))  # the third color

            self.assertEqual((255, 255, 0), app.screen.color)


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestScoreboardMouse(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def test_the_right_button_resets_the_counter_that_is_clicked(self):
        from idotmatrix.tui.scoreboard import Counter
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f2", *["down"] * 6, "enter", "up", "up", "right", "up", "up", "up")
            counters = list(app.screen.query(Counter))
            self.assertEqual([2, 3], [counter.count for counter in counters])

            await pilot.click(counters[1], button=3)

            self.assertEqual([2, 0], [counter.count for counter in counters])
            await self._until(pilot, lambda: self.client.scoreboard.show.await_args
                              and self.client.scoreboard.show.await_args.args == (2, 0))


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestButtonGroups(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def test_the_buttons_of_the_device_are_in_rows_and_up_down_move_between_the_rows(self):
        from textual.widgets import Button
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f2", *["down"] * 9, "enter")  # device
            await pilot.pause()
            form = app.screen.query_one("#device")

            rows = form._button_rows()
            self.assertEqual([2, 2, 2], [len(row) for row in rows])
            self.assertIs(app.focused, rows[0][0])
            await pilot.press("right")
            self.assertIs(app.focused, rows[0][1])
            await pilot.press("down")
            self.assertIs(app.focused, rows[1][1])
            await pilot.press("down", "up", "up", "up")
            self.assertIs(app.focused, rows[0][1])
            self.assertEqual(6, len(list(form.query(Button))))


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestDrawKeys(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def test_the_arrows_move_the_cursor_and_do_not_touch_the_brightness(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()
            before = app.screen._widget.cursor

            await pilot.press("left", "left", "up")

            self.assertEqual((before[0] - 2, before[1] - 1), app.screen._widget.cursor)
            self.assertEqual(100, app.session.brightness)

    async def test_only_the_rows_with_changes_are_drawn_again(self):
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()
            widget = app.screen._widget
            widget.render_line(0)
            widget.render_line(1)
            kept = widget._strips[0]

            widget.canvas.set(3, 2, (255, 0, 0))  # pixel row 2 is in the cell row 1 (or 2 if the pixels are wide)
            widget.update_rows()

            self.assertIs(kept, widget._strips.get(0))


@unittest.skipUnless(HAS_TEXTUAL, "needs textual")
class TestCanvasPointer(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)

    async def test_every_row_is_reachable_with_the_mouse_in_half_blocks(self):
        from types import SimpleNamespace
        app = self._app()
        async with app.run_test(size=(100, 40)) as pilot:  # too small for wide pixels of a 64x64 canvas
            await self._settle(pilot)
            await pilot.press("f3")
            await pilot.pause()
            widget = app.screen._widget
            self.assertFalse(widget.wide)

            # a terminal that reports whole cells: both pixels of the cell
            self.assertEqual(((5, 6), (5, 7)), widget._pixels(SimpleNamespace(x=5, y=3, pointer_y=3.0)))
            # a terminal that reports pixels: the half of the cell that was hit
            self.assertEqual(((5, 6),), widget._pixels(SimpleNamespace(x=5, y=3, pointer_y=3.25)))
            self.assertEqual(((5, 7),), widget._pixels(SimpleNamespace(x=5, y=3, pointer_y=3.75)))
            # and it stays exact once such a terminal was seen
            self.assertEqual(((5, 6),), widget._pixels(SimpleNamespace(x=5, y=3, pointer_y=3.0)))


@unittest.skipUnless(HAS_TEXTUAL, "textual is not installed")
class TestCloudPage(AppHelpers, TestBase):

    def setUp(self):
        super().setUp()
        _device_client(self.client)
        # the highlighted animation is downloaded by itself: no test may reach the network
        from unittest.mock import patch
        from idotmatrix.util.cloud_gallery import CloudError
        no_network = patch("idotmatrix.util.cloud_gallery.download", side_effect=CloudError("no network in tests"))
        no_network.start()
        self.addCleanup(no_network.stop)
        # nor the list: a test that needs one patches it with its own
        no_list = patch("idotmatrix.util.cloud_gallery.list_items", side_effect=CloudError("no network in tests"))
        self.list_items = no_list.start()
        self.addCleanup(no_list.stop)

    def _page(self, count=3):
        from idotmatrix.util.cloud_gallery import CloudItem, CloudPage
        items = [CloudItem(100 + i, f"https://images.example/{i}", "gif", 64, 64, "日常_IDM", "2024-06-12 10:00:00")
                 for i in range(count)]
        return CloudPage(items=items, page=1, total_pages=2, total_count=count + 5)

    async def test_escape_on_the_other_pages_cancels_the_upload_and_keeps_the_marks_and_the_filter(self):
        import asyncio
        from unittest.mock import patch

        async def hang(*args, **kwargs):
            await asyncio.sleep(60)

        self.client.image.show_image_file.side_effect = hang
        self.client.gif.upload_gif_file.side_effect = hang
        for page in ("f2", "f3", "f8"):
            with self.subTest(page=page), patch("idotmatrix.util.cloud_gallery.list_items",
                                                return_value=self._page()):
                app = self._app()
                async with app.run_test(size=(120, 40)) as pilot:
                    await self._settle(pilot)
                    # GIVEN a marked file, an open filter and an upload that runs
                    await pilot.press("space")
                    await pilot.press("slash", "b", "enter")
                    await pilot.press("enter")
                    await self._until(pilot, lambda: app.busy)
                    marked = list(app.marked)
                    self.assertTrue(marked)
                    await pilot.press(page)
                    await pilot.pause()

                    # WHEN esc is pressed on another page
                    await pilot.press("escape")
                    await self._until(pilot, lambda: not app.busy)

                    # THEN the upload is cancelled, and the marks and the filter of the files page stay
                    self.assertEqual(marked, app.marked)
                    self.assertTrue(app.main_screen.query_one("#filter").has_class("visible"))

    async def test_the_cloud_page_lists_the_animations_for_the_size_of_the_display(self):
        from unittest.mock import patch
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)

            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items:
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)

            self.assertEqual("cloud", app.screen.page_id)
            self.assertEqual(("日常", 64, 64, 1), list_items.call_args.args)
            self.assertEqual(3, app.screen.query_one("#items").row_count)

    async def test_enter_downloads_the_animation_and_shows_it(self):
        from unittest.mock import patch
        app = self._app()
        shown, folders = [], []

        async def show(path):
            shown.append(path.name)

        def fake_download(item, folder):
            # a GIF of another size: it is converted, not sent as it is
            folders.append(folder)
            folder.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (16, 16)).save(folder / item.file_name)
            return folder / item.file_name

        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            app._show = show
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items, \
                    patch("idotmatrix.util.cloud_gallery.download", side_effect=fake_download):
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)
                await pilot.press("enter")
                await self._until(pilot, lambda: shown)

            self.assertEqual(["cloud-100.gif"], shown)
            self.assertEqual(["cloud", "64x64", "Daily"], list(folders[0].parts[-3:]))

    async def test_an_error_of_the_server_is_shown_instead_of_the_list(self):
        from unittest.mock import patch
        from idotmatrix.util.cloud_gallery import CloudError
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)

            with patch("idotmatrix.util.cloud_gallery.list_items", side_effect=CloudError("no route")) as list_items:
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)

            self.assertEqual(0, app.screen.query_one("#items").row_count)
            self.assertIn("no route", str(app.screen.query_one("#cloud-info").render()))

    async def test_the_highlighted_animation_is_downloaded_and_previewed_without_enter(self):
        from unittest.mock import patch
        app = self._app()
        downloaded = []

        def fake_download(item, folder):
            downloaded.append(item.file_id)
            folder.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (16, 16), (255, 0, 0)).save(folder / item.file_name)
            return folder / item.file_name

        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items, \
                    patch("idotmatrix.util.cloud_gallery.download", side_effect=fake_download):
                # WHEN the page opens, with the first animation highlighted
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._until(pilot, lambda: "frames" in str(app.screen.query_one("#cloud-info").render()))

            # THEN only that one is downloaded, and it is previewed and its size is shown
            self.assertEqual([100], downloaded)
            self.assertNotEqual("", app.screen.query_one("#items").get_cell("100", "size"))

    async def test_the_preview_counts_down_while_the_server_needs_a_pause(self):
        import time
        from unittest.mock import patch
        from idotmatrix.util.cloud_gallery import CloudError
        app = self._app()
        free_at = time.monotonic() + 5  # the server gets the next request in 5 s, later in the test right away
        downloaded = []

        def fake_download(item, folder):
            downloaded.append(item.file_id)
            raise CloudError("stop here")

        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items, \
                    patch("idotmatrix.util.cloud_gallery.seconds_until_next_request",
                          side_effect=lambda: max(0.0, free_at - time.monotonic())), \
                    patch("idotmatrix.util.cloud_gallery.download", side_effect=fake_download):
                free_at = time.monotonic() + 5
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                preview = app.screen.query_one("#cloud-preview")

                # THEN the preview counts down
                await self._until(pilot, lambda: re.search(r"downloading in [1-5]\.\d s", str(preview.render())))

                # WHEN another animation is highlighted while it waits, and the server is free again
                await pilot.press("down")
                free_at = time.monotonic()
                await self._until(pilot, lambda: downloaded)
                await pilot.pause(0.3)

            # THEN only the one that is highlighted now is downloaded
            self.assertEqual([101], downloaded)

    async def test_a_failed_download_is_shown_in_the_preview(self):
        app = self._app()
        from unittest.mock import patch
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items:
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                preview = app.screen.query_one("#cloud-preview")
                await self._until(pilot, lambda: "could not download" in str(preview.render()))

            self.assertIn("no network in tests", str(preview.render()))

    async def test_a_display_without_lists_of_its_own_gets_one_category(self):
        from unittest.mock import patch
        # GIVEN a display the server has no lists for
        self.client.screen_size = ScreenSize.SIZE_24x48
        app = self._app()
        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)

            # WHEN the cloud page is opened
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items:
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)

            # THEN it shows the generic list once, not as five categories that are all the same
            categories = app.screen.query_one("#categories")
            self.assertEqual(["All"], [str(categories.get_option_at_index(i).prompt)
                                       for i in range(categories.option_count)])
            self.assertEqual(["cloud", "48x24", "All"], list(app.screen._cache_folder().parts[-3:]))

    async def test_save_asks_before_it_replaces_a_file_and_lists_the_saved_file(self):
        from unittest.mock import patch
        from textual.widgets import Button
        from idotmatrix.tui.dialogs import ConfirmDialog
        app = self._app()

        def fake_download(item, folder):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / item.file_name).write_bytes(b"from the cloud")
            return folder / item.file_name

        async with app.run_test(size=(120, 40)) as pilot:
            await self._settle(pilot)
            table = app.main_screen.query_one("#files")
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=self._page()) as list_items, \
                    patch("idotmatrix.util.cloud_gallery.download", side_effect=fake_download):
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)
                await pilot.press("right")
                await pilot.pause()

                # WHEN an animation is saved that is not in the files folder yet
                await pilot.press("s")
                await self._until(pilot, lambda: (self.folder / "cloud-100.gif").exists())
                await self._settle(pilot)

                # THEN the files page lists it
                self.assertIn(str(self.folder / "cloud-100.gif"), [key.value for key in table.rows])

                # GIVEN a file of the same name that was changed since
                (self.folder / "cloud-100.gif").write_bytes(b"my own")

                # WHEN it is saved again
                await pilot.press("s")
                await self._until(pilot, lambda: isinstance(app.screen, ConfirmDialog))

                # THEN the file is only replaced after the question was answered with OK
                self.assertEqual(b"my own", (self.folder / "cloud-100.gif").read_bytes())
                await pilot.press("escape")
                await self._settle(pilot)
                self.assertEqual(b"my own", (self.folder / "cloud-100.gif").read_bytes())

                await pilot.press("s")
                await self._until(pilot, lambda: isinstance(app.screen, ConfirmDialog))
                # press the button itself: a click can come before the dialog is laid out and hit nothing
                app.screen.query_one("#ok", Button).press()
                await self._until(pilot, lambda: (self.folder / "cloud-100.gif").read_bytes() == b"from the cloud")

    async def test_a_downloaded_animation_is_previewed_and_marked(self):
        from unittest.mock import patch
        app = self._app()
        page = self._page()
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            # GIVEN the first animation is in the cache
            folder = app.config_dir / "cloud" / "64x64" / "Daily"
            folder.mkdir(parents=True)
            frames = [Image.new("RGB", (64, 64), (i * 60, 0, 0)) for i in range(3)]
            frames[0].save(folder / page.items[0].file_name, save_all=True, append_images=frames[1:], duration=100)

            # WHEN the page is opened
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=page) as list_items:
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)
            await self._until(pilot, lambda: "3 frames" in str(app.screen.query_one("#cloud-info").render()))

            # THEN its size and upload time are shown like on the files page, the others are not known yet
            table = app.screen.query_one("#items")
            first, second = str(page.items[0].file_id), str(page.items[1].file_id)
            self.assertRegex(table.get_cell(first, "size"), r"^\d+ (B|KB)$")
            self.assertRegex(table.get_cell(first, "upload"), r"^\d+(\.\d)? s$")
            self.assertEqual(("", ""), (table.get_cell(second, "size"), table.get_cell(second, "upload")))
            self.assertEqual("cloud-100.gif", table.get_cell(first, "name"))

    async def test_the_progress_of_an_upload_is_shown_on_every_page(self):
        app = self._app()
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            await pilot.press("f8")
            await pilot.pause()

            # WHEN an upload is running while a page is open
            app._set_activity("Showing cloud-1.gif  3/10", 3, 10)
            await pilot.pause()

            # THEN the page shows the text and the bar
            page = app.screen
            self.assertIn("3/10", str(page.query_one("#activity-text").render()))
            self.assertTrue(page.query_one("#progress").display)

            # AND a page that is opened later shows it too, and it is gone when the upload ends
            await pilot.press("f2")
            await pilot.pause()
            self.assertTrue(app.screen.query_one("#progress").display)
            app._set_activity("")
            await pilot.pause()
            self.assertFalse(app.screen.query_one("#progress").display)

    async def test_the_cloud_preview_warns_when_it_is_drawn_with_fewer_pixels(self):
        from idotmatrix.tui.preview import Fitted
        app = self._app()
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            # GIVEN the cloud page, done loading: no list arrives later and starts a preview, which would replace
            # the warning
            await pilot.press("f8")
            await self._until(pilot, lambda: self.list_items.called)
            await self._settle(pilot)
            page = app.screen

            # WHEN the preview is drawn with fewer pixels than the display has
            page.query_one("#cloud-preview").post_message(Fitted((32, 32), (64, 64)))

            # THEN the warning shows up, once the message reached the page
            warning = page.query_one("#cloud-preview-warning")
            await self._until(pilot, lambda: warning.has_class("visible"))
            self.assertIn("32x32 of 64x64", str(warning.render()))


    async def test_an_animation_made_for_the_display_is_sent_as_it_is(self):
        from unittest.mock import patch
        from idotmatrix.modules.gif import GifModule
        app = self._app()
        page = self._page()
        frames = [Image.new("RGB", (64, 64), (0, 0, 80)) for _ in range(3)]
        for i, frame in enumerate(frames):
            frame.paste((255, 255, 0), (i * 8, 10, i * 8 + 4, 14))
        data = GifModule._save_gif(frames, [100] * 3, 256)

        def fake_download(item, folder):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / item.file_name).write_bytes(data)
            return folder / item.file_name

        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            self.client.gif.upload_gif_data = AsyncMock()
            with patch("idotmatrix.util.cloud_gallery.list_items", return_value=page) as list_items, \
                    patch("idotmatrix.util.cloud_gallery.download", side_effect=fake_download):
                await pilot.press("f8")
                await self._until(pilot, lambda: list_items.called)
                await self._settle(pilot)
                await pilot.press("enter")
                await self._until(pilot, lambda: self.client.gif.upload_gif_data.await_count)

            self.assertEqual(data, self.client.gif.upload_gif_data.await_args.args[0])
            self.client.gif.upload_gif_file.assert_not_awaited()


@unittest.skipUnless(HAS_TEXTUAL, "textual is not installed")
class TestUploadColumn(AppHelpers, TestBase):

    async def test_the_files_show_the_upload_time_once_they_are_converted(self):
        app = self._app()
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            table = app.main_screen.query_one("#files")
            self.assertEqual(["", "Name", "Size", "Upload"], [str(column.label) for column in table.columns.values()])
            first = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

            # WHEN the highlighted file was converted for the preview
            await self._until(pilot, lambda: table.get_cell(first, "upload") != "")

            # THEN its upload time is shown, and stays when the folder is shown again
            self.assertRegex(table.get_cell(first, "upload"), r"^\d+(\.\d)? s$")
            app.reload()
            await pilot.pause()
            self.assertRegex(table.get_cell(first, "upload"), r"^\d+(\.\d)? s$")

    async def test_the_upload_time_is_dropped_when_any_option_of_the_conversion_changes(self):
        from dataclasses import replace
        changes = {"palette": "on", "shared_palette": True, "max_color_error": 20.0, "background": "#ffffff",
                   "label_position": "top-left", "colors": "16"}
        app = self._app()
        async with app.run_test(size=(140, 40)) as pilot:
            await self._settle(pilot)
            # GIVEN a file whose upload time is known with the current options
            path = app.selected_path()
            await self._until(pilot, lambda: app._known_upload_seconds(path) is not None)
            options = app.session.options

            for name, value in changes.items():
                with self.subTest(option=name):
                    # WHEN one option of the conversion is changed
                    app.session.options = replace(options, **{name: value})

                    # THEN the time of the old options is not shown for the new ones
                    self.assertIsNone(app._known_upload_seconds(path))
