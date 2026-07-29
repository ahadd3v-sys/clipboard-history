"""The Win+V-style popup window listing clipboard history."""
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from . import paste
from .db import MAX_TEXT_PREVIEW

THUMB_W, THUMB_H = 64, 44
WINDOW_WIDTH = 380
WINDOW_MAX_HEIGHT = 520
PANEL_MARGIN = 8   # gap between the popup and the screen/panel edge

# Themed symbolic icons rather than emoji: emoji render in whatever colour and
# metrics the font decides, which does not match the rest of the UI or follow
# light/dark themes. Each entry falls back to the next if a theme lacks it.
PIN_ICONS = ("view-pin-symbolic", "bookmark-new-symbolic", "starred-symbolic")
DELETE_ICONS = ("window-close-symbolic", "edit-delete-symbolic", "list-remove-symbolic")
ICON_SIZE = Gtk.IconSize.MENU


def _icon(names):
    theme = Gtk.IconTheme.get_default()
    for name in names:
        if theme.has_icon(name):
            return Gtk.Image.new_from_icon_name(name, ICON_SIZE)
    return Gtk.Image.new_from_icon_name("image-missing", ICON_SIZE)


def _preview_text(text):
    single_line = " ".join(text.split())
    if len(single_line) > MAX_TEXT_PREVIEW:
        single_line = single_line[:MAX_TEXT_PREVIEW] + "…"
    return single_line


class PopupWindow(Gtk.Window):
    def __init__(self, store):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.store = store
        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self._return_window_id = None
        self._have_grab = False
        # Decoding a full-size screenshot on every popup open is slow; the
        # scaled pixbufs are small, so keep them keyed by image path.
        self._thumb_cache = {}

        self.set_title("Clipboard History")
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        # UTILITY (not POPUP_MENU): POPUP_MENU windows are not given keyboard
        # focus by the WM, which made arrow-key navigation and Escape dead.
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_default_size(WINDOW_WIDTH, -1)
        self.set_resizable(False)
        self.get_style_context().add_class("clipboard-popup")

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("key-press-event", self._on_key_press)
        self.connect("button-press-event", self._on_button_press)
        self.connect("focus-out-event", self._on_focus_out)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(outer)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.set_border_width(8)
        title = Gtk.Label(label="<b>Clipboard History</b>", use_markup=True, xalign=0)
        header.pack_start(title, True, True, 0)
        clear_btn = Gtk.Button(label="Clear")
        clear_btn.set_relief(Gtk.ReliefStyle.NONE)
        clear_btn.set_can_focus(False)
        clear_btn.connect("clicked", self._on_clear_clicked)
        header.pack_end(clear_btn, False, False, 0)
        outer.pack_start(header, False, False, 0)
        outer.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search history…")
        self.search.set_margin_start(8)
        self.search.set_margin_end(8)
        self.search.set_margin_top(8)
        self.search.set_margin_bottom(4)
        self.search.connect("search-changed", self._on_search_changed)
        outer.pack_start(self.search, False, False, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_max_content_height(WINDOW_MAX_HEIGHT)
        scroller.set_propagate_natural_height(True)
        outer.pack_start(scroller, True, True, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(True)
        self.listbox.connect("row-activated", self._on_row_activated)
        self.listbox.set_filter_func(self._filter_row)
        scroller.add(self.listbox)

    # ---------- search ----------

    def _query(self):
        return self.search.get_text().strip().lower()

    def _filter_row(self, row):
        if not getattr(row, "search_text", None):
            return True  # the "nothing here yet" placeholder
        query = self._query()
        return not query or query in row.search_text

    def _on_search_changed(self, _entry):
        self.listbox.invalidate_filter()
        self._select_first_row()
        # Filtering changes the height, so re-anchor to keep the corner fixed.
        GLib.idle_add(self._move_near_panel)

    def _matching_rows(self):
        """Rows currently passing the filter.

        GtkListBox hides filtered-out rows rather than removing them, so
        re-running the predicate is more reliable than inspecting visibility.
        """
        return [
            row for row in self.listbox.get_children()
            if row.get_selectable() and self._filter_row(row)
        ]

    # ---------- list building ----------

    def refresh(self):
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)

        items = self.store.list_items()
        if not items:
            placeholder = Gtk.Label(label="Copy something to get started", xalign=0.5)
            placeholder.set_margin_top(24)
            placeholder.set_margin_bottom(24)
            row = Gtk.ListBoxRow()
            row.set_selectable(False)
            row.set_activatable(False)
            row.add(placeholder)
            self.listbox.add(row)
            self.listbox.show_all()
            return

        for item_id, kind, text, image_path, pinned, _updated_at in items:
            self.listbox.add(self._build_row(item_id, kind, text, image_path, bool(pinned)))
        self.listbox.show_all()

    def _thumbnail(self, image_path):
        if image_path in self._thumb_cache:
            return self._thumb_cache[image_path]
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(image_path, THUMB_W, THUMB_H, True)
        except GLib.Error:
            pixbuf = None
        self._thumb_cache[image_path] = pixbuf
        return pixbuf

    def _build_row(self, item_id, kind, text, image_path, pinned):
        row = Gtk.ListBoxRow()
        row.item_id = item_id
        # Images have no text to match on, so let them answer to "image".
        row.search_text = (text or "image").lower()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_border_width(6)
        row.add(box)

        if kind == "image":
            pixbuf = self._thumbnail(image_path)
            if pixbuf is not None:
                thumb = Gtk.Image.new_from_pixbuf(pixbuf)
            else:
                thumb = Gtk.Image.new_from_icon_name("image-missing", Gtk.IconSize.DIALOG)
            box.pack_start(thumb, False, False, 0)
            label = Gtk.Label(label="Image", xalign=0)
        else:
            label = Gtk.Label(label=_preview_text(text), xalign=0)
            label.set_line_wrap(False)
            label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END

        label.set_hexpand(True)
        box.pack_start(label, True, True, 0)

        pin_btn = Gtk.ToggleButton()
        pin_btn.set_image(_icon(PIN_ICONS))
        pin_btn.set_active(pinned)
        pin_btn.set_relief(Gtk.ReliefStyle.NONE)
        pin_btn.set_can_focus(False)  # keep Tab/arrows on the list itself
        pin_btn.set_tooltip_text("Unpin" if pinned else "Pin (keep permanently)")
        pin_btn.connect("toggled", self._on_pin_toggled, item_id)
        box.pack_start(pin_btn, False, False, 0)

        del_btn = Gtk.Button()
        del_btn.set_image(_icon(DELETE_ICONS))
        del_btn.set_relief(Gtk.ReliefStyle.NONE)
        del_btn.set_can_focus(False)
        del_btn.set_tooltip_text("Remove from history")
        del_btn.connect("clicked", self._on_delete_clicked, item_id)
        box.pack_start(del_btn, False, False, 0)

        return row

    # ---------- row actions ----------

    def _on_pin_toggled(self, button, item_id):
        self.store.set_pinned(item_id, button.get_active())
        self.refresh()

    def _on_delete_clicked(self, button, item_id):
        self.store.delete_item(item_id)
        self.refresh()

    def _on_clear_clicked(self, button):
        self.store.clear_unpinned()
        self.refresh()

    def _on_row_activated(self, listbox, row):
        item_id = getattr(row, "item_id", None)
        if item_id is not None:
            self.select_item(item_id)

    def select_item(self, item_id):
        row = self.store.get_item(item_id)
        if row is None:
            return
        _id, kind, text, image_path, _pinned = row
        if kind == "image":
            try:
                self.clipboard.set_image(GdkPixbuf.Pixbuf.new_from_file(image_path))
            except GLib.Error:
                return
        else:
            self.clipboard.set_text(text, -1)
        self.clipboard.store()

        window_id = self._return_window_id
        self.hide_popup()
        # Let the WM finish restoring focus to the previous window first.
        GLib.timeout_add(80, self._do_paste, window_id)

    def _do_paste(self, window_id):
        paste.focus_and_paste(window_id)
        return False

    # ---------- input handling ----------

    def _on_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_popup()
            return True
        # While we hold the input grab the global hotkey's passive grab cannot
        # fire, so handle the toggle-to-close case ourselves.
        if event.keyval in (Gdk.KEY_v, Gdk.KEY_V) and (
            event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
            == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
        ):
            self.hide_popup()
            return True
        # Ctrl+Delete, not plain Delete: the search entry has focus, where
        # Delete has to keep its normal text-editing meaning.
        if event.keyval == Gdk.KEY_Delete and event.state & Gdk.ModifierType.CONTROL_MASK:
            row = self.listbox.get_selected_row()
            item_id = getattr(row, "item_id", None) if row else None
            if item_id is not None:
                self.store.delete_item(item_id)
                self.refresh()
                self._select_first_row()
            return True

        # Drive the list from the search entry, launcher-style.
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            self._move_selection(1 if event.keyval == Gdk.KEY_Down else -1)
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            row = self.listbox.get_selected_row()
            item_id = getattr(row, "item_id", None) if row else None
            if item_id is not None:
                self.select_item(item_id)
            return True
        return False

    def _move_selection(self, delta):
        rows = self._matching_rows()
        if not rows:
            return
        current = self.listbox.get_selected_row()
        index = rows.index(current) + delta if current in rows else 0
        index = max(0, min(index, len(rows) - 1))
        self.listbox.select_row(rows[index])
        rows[index].grab_focus()
        # Keep typing going into the search box after an arrow key.
        self.search.grab_focus_without_selecting()

    def _on_button_press(self, widget, event):
        # With a seat grab we also receive clicks outside the window; treat
        # those as "dismiss", the way a menu behaves.
        w, h = self.get_size()
        if not (0 <= event.x < w and 0 <= event.y < h):
            self.hide_popup()
            return True
        return False

    def _on_focus_out(self, widget, event):
        # Fallback dismissal for the case where the seat grab failed.
        if not self._have_grab:
            self.hide_popup()
        return False

    # ---------- show / hide ----------

    def _select_first_row(self):
        rows = self._matching_rows()
        if rows:
            self.listbox.select_row(rows[0])

    # A freshly shown window is not grabbable immediately: the X server can
    # still report NOT_VIEWABLE after GTK thinks the window is mapped, so poll
    # briefly instead of giving up (a failed grab left the popup focusless and
    # undismissable).
    GRAB_RETRY_MS = 30
    GRAB_MAX_ATTEMPTS = 25

    def _grab_seat(self, attempt=0):
        gdk_window = self.get_window()
        if gdk_window is not None and gdk_window.is_viewable():
            gdk_window.focus(Gdk.CURRENT_TIME)
            seat = Gdk.Display.get_default().get_default_seat()
            status = seat.grab(
                gdk_window,
                Gdk.SeatCapabilities.KEYBOARD | Gdk.SeatCapabilities.POINTER,
                # owner_events=True is required, not optional: with False every
                # grabbed event is delivered to this toplevel instead of being
                # routed onward, so the buttons and rows inside never see a
                # click. Keyboard still reaches us because focus is taken above
                # and the retry below guarantees the grab actually succeeded.
                True,
                None, None, None, None,
            )
            if status == Gdk.GrabStatus.SUCCESS:
                self._have_grab = True
                return False

        if attempt < self.GRAB_MAX_ATTEMPTS:
            GLib.timeout_add(self.GRAB_RETRY_MS, self._grab_seat, attempt + 1)
        else:
            # No grab: fall back to WM focus so focus-out still dismisses us.
            print("clipboard-manager: seat grab failed, using focus fallback",
                  file=sys.stderr, flush=True)
            self.present_with_time(Gdk.CURRENT_TIME)
        return False

    def _ungrab_seat(self):
        if self._have_grab:
            Gdk.Display.get_default().get_default_seat().ungrab()
            self._have_grab = False

    def _move_near_panel(self):
        """Anchor to the bottom-right of the work area, just clear of the panel.

        get_workarea() already has panel struts subtracted, so this lands above
        the panel wherever the user has it, at whatever height, without us
        hard-coding any offsets. Uses the monitor the pointer is on so the
        popup shows up on the screen being used.
        """
        display = Gdk.Display.get_default()
        pointer = display.get_default_seat().get_pointer()
        _screen, px, py = pointer.get_position()
        monitor = display.get_monitor_at_point(px, py) or display.get_primary_monitor()
        if monitor is None:
            return
        area = monitor.get_workarea()

        width, height = self.get_size()
        _min_h, nat_h = self.get_preferred_height()
        height = max(height, min(nat_h, WINDOW_MAX_HEIGHT))

        x = area.x + area.width - width - PANEL_MARGIN
        y = area.y + area.height - height - PANEL_MARGIN
        self.move(max(area.x, x), max(area.y, y))

    def show_popup(self):
        self._return_window_id = paste.get_active_window()
        self.search.set_text("")   # always open on a clean, unfiltered list
        self.refresh()
        self.set_position(Gtk.WindowPosition.NONE)
        self._move_near_panel()
        self.show_all()
        # Size is only final once mapped; re-anchor so the corner stays put.
        GLib.idle_add(self._move_near_panel)
        self.present_with_time(Gdk.CURRENT_TIME)
        self._select_first_row()
        self.search.grab_focus()   # type to filter straight away
        # The window is not viewable the instant show_all() returns, and a
        # grab on an unmapped window fails with NOT_VIEWABLE -- which left the
        # popup with no grab and no focus, so Escape went nowhere.
        GLib.idle_add(self._grab_seat)

    def hide_popup(self):
        self._ungrab_seat()
        self.hide()

    def toggle_popup(self):
        if self.get_visible():
            self.hide_popup()
        else:
            self.show_popup()
