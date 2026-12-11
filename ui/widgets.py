"""Reusable UI building blocks shared by every page."""
from __future__ import annotations

import calendar
import tkinter as tk
from datetime import date, datetime
from tkinter import ttk
from typing import Callable

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from services.money import ValidationError
from ui import theme as T


# ===================================================================== basics
class Card(ctk.CTkFrame):
    def __init__(self, master, **kw):
        kw.setdefault("fg_color", T.color("card"))
        kw.setdefault("corner_radius", 16)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", T.color("border"))
        super().__init__(master, **kw)


def label(master, text="", size=13, weight="normal", color="text", **kw) -> ctk.CTkLabel:
    kw.setdefault("anchor", "w")
    return ctk.CTkLabel(master, text=text, font=T.font(size, weight),
                        text_color=T.color(color) if isinstance(color, str) and color in T.PALETTE else color, **kw)


def icon_label(master, name, size=16, color="accent", **kw) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=T.icon(name), font=T.icon_font(size),
                        text_color=T.color(color) if isinstance(color, str) and color in T.PALETTE else color, **kw)


def button(master, text, command=None, kind="primary", icon=None, width=0, height=36, **kw) -> ctk.CTkButton:
    """kind: primary | secondary | danger | ghost | blue."""
    styles = {
        "primary": dict(fg_color=T.color("accent"), hover_color=T.color("accent_hover"),
                        text_color=T.color("accent_text")),
        "blue": dict(fg_color=T.color("blue"), hover_color=T.color("blue_hover"), text_color="#FFFFFF"),
        "secondary": dict(fg_color=T.color("neutral_btn"), hover_color=T.color("neutral_hover"),
                          text_color=T.color("text")),
        "danger": dict(fg_color=T.color("bad_soft"), hover_color=T.color("neutral_hover"),
                       text_color=T.color("bad")),
        "ghost": dict(fg_color="transparent", hover_color=T.color("card_hover"), text_color=T.color("muted")),
    }
    # Tk on Windows falls back to the icon font for these private-use glyphs, so icon
    # and caption can share one label.
    glyph = T.icon(icon) if icon else ""
    caption = f"{glyph}  {text}" if glyph and text else (glyph or text)
    return ctk.CTkButton(master, text=caption, command=command, corner_radius=10, height=height,
                         width=width or (0 if text else height), font=T.font(13, "bold"), **{**styles[kind], **kw})


class Badge(ctk.CTkLabel):
    def __init__(self, master, text="", level="normal", **kw):
        fg, bg = T.LEVEL_COLORS.get(level, ("muted", "card_alt"))
        super().__init__(master, text=f"  {text}  ", font=T.font(11, "bold"), corner_radius=8, height=22,
                         fg_color=T.color(bg), text_color=T.color(fg), **kw)

    def set(self, text, level):
        fg, bg = T.LEVEL_COLORS.get(level, ("muted", "card_alt"))
        self.configure(text=f"  {text}  ", fg_color=T.color(bg), text_color=T.color(fg))


class PageHeader(ctk.CTkFrame):
    """Title + subtitle on the left, action buttons on the right."""

    def __init__(self, master, title, subtitle=""):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")
        self.title = label(left, title, 26, "bold")
        self.title.pack(anchor="w")
        self.subtitle = label(left, subtitle, 13, color="muted")
        self.subtitle.pack(anchor="w")
        self.actions = ctk.CTkFrame(self, fg_color="transparent")
        self.actions.grid(row=0, column=1, sticky="e")

    def add_action(self, text, command, kind="primary", icon=None) -> ctk.CTkButton:
        b = button(self.actions, text, command, kind, icon)
        b.pack(side="left", padx=(8, 0))
        return b


class StatCard(Card):
    """KPI tile: tinted icon chip, label, big value, contextual sub-line."""

    def __init__(self, master, title, icon_name, accent="accent"):
        super().__init__(master)
        self.grid_columnconfigure(1, weight=1)
        accent_pair = T.color(accent) if accent in T.PALETTE else (accent, accent)
        chip = ctk.CTkLabel(self, text=T.icon(icon_name), font=T.icon_font(17), width=40, height=40,
                            corner_radius=12, fg_color=(T.tint(accent_pair[0])[0], T.tint(accent_pair[1])[1]),
                            text_color=accent_pair)
        chip.grid(row=0, column=0, padx=(16, 10), pady=(14, 0), sticky="w")
        self.title = label(self, title.upper(), 11, "bold", "muted", wraplength=170, justify="left")
        self.title.grid(row=0, column=1, sticky="w", pady=(14, 0), padx=(0, 12))
        self.value = label(self, "-", 20, "bold")
        self.value.grid(row=1, column=0, columnspan=2, sticky="w", padx=16, pady=(8, 0))
        self.sub = label(self, "", 12, color="muted")
        self.sub.grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 14))

    def set(self, value: str, sub: str = "", sub_color: str = "muted"):
        self.value.configure(text=value)
        self.sub.configure(text=sub, text_color=T.color(sub_color))


class ProgressRow(ctk.CTkFrame):
    """Budget-style row: name, amounts, coloured progress bar and status badge."""

    def __init__(self, master, name, color_hex=None):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(1, weight=1)
        self.dot = ctk.CTkLabel(self, text="", width=10, height=10, corner_radius=5,
                                fg_color=color_hex or T.color("accent"))
        self.dot.grid(row=0, column=0, padx=(0, 8))
        self.name = label(self, name, 13, "bold")
        self.name.grid(row=0, column=1, sticky="w")
        self.badge = Badge(self, "", "normal")
        self.badge.grid(row=0, column=2, sticky="e")
        self.bar = ctk.CTkProgressBar(self, height=8, corner_radius=4, fg_color=T.color("card_alt"),
                                      border_width=0)
        self.bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 3))
        self.detail = label(self, "", 11, color="muted")
        self.detail.grid(row=2, column=0, columnspan=2, sticky="w")
        self.pct = label(self, "", 11, "bold", "muted", anchor="e")
        self.pct.grid(row=2, column=2, sticky="e")

    def set(self, fraction: float, detail: str, pct_text: str, level: str, badge_text: str):
        fg, _ = T.LEVEL_COLORS[level]
        self.bar.configure(progress_color=T.color(fg))
        self.bar.set(max(0.0, min(1.0, fraction)))
        self.detail.configure(text=detail)
        self.pct.configure(text=pct_text, text_color=T.color(fg))
        self.badge.set(badge_text, level)


class EmptyState(ctk.CTkFrame):
    def __init__(self, master, icon_name, title, text=""):
        super().__init__(master, fg_color="transparent")
        icon_label(self, icon_name, 34, "faint").pack(pady=(18, 6))
        label(self, title, 15, "bold", anchor="center").pack()
        if text:
            label(self, text, 12, color="muted", anchor="center", wraplength=360, justify="center").pack(pady=(2, 18))


# ===================================================================== table
_TABLE_STYLED = False


def style_tables(root=None):
    """(Re)apply the ttk.Treeview look for the active appearance mode."""
    global _TABLE_STYLED
    st = ttk.Style(root)
    if not _TABLE_STYLED:
        st.theme_use("clam")
        _TABLE_STYLED = True
    scale = ctk.ScalingTracker.get_widget_scaling(root) if root else 1.0
    bg, fg = T.resolve("card"), T.resolve("text")
    st.configure("Fin.Treeview", background=bg, fieldbackground=bg, foreground=fg, borderwidth=0,
                 rowheight=int(34 * scale), font=(T.FONT_FAMILY, 10))
    st.configure("Fin.Treeview.Heading", background=T.resolve("card_alt"), foreground=T.resolve("muted"),
                 relief="flat", borderwidth=0, font=(T.FONT_FAMILY, 9, "bold"), padding=(8, int(6 * scale)))
    st.map("Fin.Treeview.Heading", background=[("active", T.resolve("card_hover"))])
    st.map("Fin.Treeview", background=[("selected", T.resolve("accent_soft"))],
           foreground=[("selected", T.resolve("text"))])
    st.layout("Fin.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


class DataTable(ctk.CTkFrame):
    """A themed ttk.Treeview with scrollbar, zebra rows, colour tags and sortable headings.

    columns: list of (key, heading, width, anchor)
    """

    def __init__(self, master, columns, height=10, on_double_click: Callable | None = None,
                 on_select: Callable | None = None, on_sort: Callable | None = None, menu_items=None):
        super().__init__(master, fg_color="transparent")
        self.columns = columns
        self.on_sort = on_sort
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings", height=height,
                                 style="Fin.Treeview", selectmode="browse")
        for key, heading, width, anchor in columns:
            self.tree.heading(key, text=heading, anchor=anchor,
                              command=(lambda k=key: self._sort(k)) if on_sort else "")
            self.tree.column(key, width=width, minwidth=40, anchor=anchor, stretch=True)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self._weights = [max(c[2], 40) for c in columns]
        self._fit_width = None
        self.tree.bind("<Configure>", self._fit_columns, add="+")
        sb = ctk.CTkScrollbar(self, command=self.tree.yview, width=12)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.restyle_tags()
        if on_double_click:
            self.tree.bind("<Double-1>", lambda e: self.selected_id() is not None and on_double_click(self.selected_id()))
            self.tree.bind("<Return>", lambda e: self.selected_id() is not None and on_double_click(self.selected_id()))
        if on_select:
            self.tree.bind("<<TreeviewSelect>>", lambda e: on_select(self.selected_id()))
        if menu_items:
            self._menu_items = menu_items
            self.tree.bind("<Button-3>", self._popup)

    def _fit_columns(self, event):
        """Share the available width between columns in proportion to their design widths."""
        width = event.width
        if width < 50 or width == self._fit_width:
            return
        self._fit_width = width
        total = sum(self._weights)
        used = 0
        for i, (key, *_rest) in enumerate(self.columns):
            w = width - used - 2 if i == len(self.columns) - 1 else int(width * self._weights[i] / total)
            used += w
            self.tree.column(key, width=max(30, w), minwidth=20)

    def restyle_tags(self):
        self.tree.tag_configure("odd", background=T.resolve("card"))
        self.tree.tag_configure("even", background=T.resolve("card_alt"))
        for name in ("income", "good"):
            self.tree.tag_configure(name, foreground=T.resolve("good"))
        self.tree.tag_configure("expense", foreground=T.resolve("text"))
        for name in ("bad",):
            self.tree.tag_configure(name, foreground=T.resolve("bad"))
        self.tree.tag_configure("muted", foreground=T.resolve("muted"))
        self.tree.tag_configure("warn", foreground=T.resolve("warn"))

    def _sort(self, key):
        if self.on_sort:
            self.on_sort(key)

    def _popup(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        menu = tk.Menu(self, tearoff=0, bg=T.resolve("card"), fg=T.resolve("text"),
                       activebackground=T.resolve("accent_soft"), activeforeground=T.resolve("text"),
                       font=(T.FONT_FAMILY, 10), bd=0)
        for text, cb in self._menu_items:
            menu.add_command(label=text, command=lambda c=cb: c(self.selected_id()))
        menu.tk_popup(event.x_root, event.y_root)

    def set_rows(self, rows):
        """rows: iterable of (iid, values, extra_tags)."""
        self.restyle_tags()
        self.tree.delete(*self.tree.get_children())
        for i, (iid, values, tags) in enumerate(rows):
            self.tree.insert("", "end", iid=str(iid), values=values,
                             tags=("even" if i % 2 else "odd", *tags))

    def selected_id(self):
        sel = self.tree.selection()
        if not sel:
            return None
        iid = sel[0]
        return int(iid) if iid.lstrip("-").isdigit() else iid

    def set_heading_indicator(self, key, descending):
        for k, heading, _w, _a in self.columns:
            arrow = (" ▼" if descending else " ▲") if k == key else ""
            self.tree.heading(k, text=heading + arrow)


# ===================================================================== charts
class ChartCard(Card):
    """A card hosting a Matplotlib figure, themed for the current mode, with hover tooltips."""

    def __init__(self, master, title, subtitle="", height=280):
        super().__init__(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 0))
        head.grid_columnconfigure(0, weight=1)
        self.title = label(head, title, 15, "bold")
        self.title.grid(row=0, column=0, sticky="w")
        self.subtitle = label(head, subtitle, 12, color="muted")
        self.subtitle.grid(row=1, column=0, sticky="w")
        self.tools = ctk.CTkFrame(head, fg_color="transparent", width=1, height=1)
        self.tools.grid(row=0, column=1, rowspan=2, sticky="e")
        self.figure = Figure(figsize=(5, height / 100), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        widget = self.canvas.get_tk_widget()
        widget.configure(highlightthickness=0, borderwidth=0, height=height)
        widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 12))
        self._hover_targets: list = []
        self._annot = None
        self._last_size = None
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        widget.bind("<Configure>", self._on_resize, add="+")
        self._draw_fn = None

    # -- drawing
    def draw(self, fn: Callable):
        """``fn(figure)`` populates a cleared, themed figure."""
        self._draw_fn = fn
        self.redraw()

    def redraw(self):
        if not self._draw_fn:
            return
        fig = self.figure
        fig.clear()
        self._hover_targets = []
        self._annot = None
        bg = T.resolve("card")
        fig.set_facecolor(bg)
        self.canvas.get_tk_widget().configure(bg=bg)
        try:
            self._draw_fn(fig)
        except Exception as exc:  # a chart failure must never break the page
            fig.clear()
            ax = fig.add_subplot(111)
            ax.axis("off")
            ax.text(0.5, 0.5, f"Chart unavailable: {exc}", ha="center", va="center", color=T.resolve("muted"))
        for ax in fig.axes:
            style_axes(ax)
        self._relayout()

    def _on_resize(self, event):
        size = (event.width, event.height)
        if size != self._last_size and self._draw_fn:
            self._last_size = size
            self.after_idle(self._relayout)

    def _relayout(self):
        try:
            # only grid-based subplots can be auto-laid out; manual axes keep their rects
            if self.figure.axes and all(ax.get_subplotspec() is not None for ax in self.figure.axes):
                self.figure.tight_layout(pad=0.8)
            self.canvas.draw_idle()
        except Exception:
            pass

    # -- hover
    def add_hover(self, artists, texts):
        """Register artists (bars, wedges, line points) with tooltip strings."""
        for a, t in zip(artists, texts):
            self._hover_targets.append((a, t))

    def _on_motion(self, event):
        if not self._hover_targets:
            return
        hit = None
        if event.inaxes is not None or True:
            for artist, text in self._hover_targets:
                try:
                    contains, info = artist.contains(event)
                except Exception:
                    continue
                if contains:
                    if isinstance(text, (list, tuple)):  # line: pick nearest point
                        idx = info.get("ind", [0])
                        text = text[idx[0]] if len(idx) else text[0]
                    hit = (artist, text)
                    break
        ax = event.inaxes or (self.figure.axes[0] if self.figure.axes else None)
        if ax is None:
            return
        if hit:
            if self._annot is None or self._annot.axes is not ax:
                if self._annot is not None:
                    self._annot.remove()
                self._annot = ax.annotate(
                    "", xy=(0, 0), xytext=(12, 12), textcoords="offset points", fontsize=9,
                    color=T.resolve("text"), zorder=100,
                    bbox=dict(boxstyle="round,pad=0.5", fc=T.resolve("card_alt"), ec=T.resolve("border"), lw=1))
            self._annot.xy = ax.transData.inverted().transform((event.x, event.y))
            self._annot.set_text(hit[1])
            # keep tooltip inside the axes
            right = event.x > ax.bbox.x0 + ax.bbox.width * 0.62
            top = event.y > ax.bbox.y0 + ax.bbox.height * 0.7
            self._annot.set_position((-12 if right else 12, -12 if top else 12))
            self._annot.set_ha("right" if right else "left")
            self._annot.set_va("top" if top else "bottom")
            self._annot.set_visible(True)
            self.canvas.draw_idle()
        elif self._annot is not None and self._annot.get_visible():
            self._annot.set_visible(False)
            self.canvas.draw_idle()


def style_axes(ax):
    """Recessive axes: no top/right spines, faint grid, muted tick labels."""
    if not ax.axison:
        return
    ax.set_facecolor(T.resolve("card"))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(T.resolve("border"))
    ax.tick_params(colors=T.resolve("muted"), labelsize=8.5, length=0, pad=6)
    ax.yaxis.grid(True, color=T.resolve("grid"), linewidth=0.8)
    ax.set_axisbelow(True)
    for txt in [ax.title, ax.xaxis.label, ax.yaxis.label]:
        txt.set_color(T.resolve("muted"))
    leg = ax.get_legend()
    if leg:
        leg.get_frame().set_alpha(0)
        for t in leg.get_texts():
            t.set_color(T.resolve("text"))


def empty_chart(fig, text="No data yet"):
    ax = fig.add_subplot(111)
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", color=T.resolve("muted"), fontsize=10)


def money_axis(ax, axis="y"):
    from services.money import format_compact
    from decimal import Decimal
    fmt = lambda v, _: format_compact(Decimal(str(v)))  # noqa: E731
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


# ===================================================================== inputs
class DateEntry(ctk.CTkFrame):
    """Entry + calendar button. ``get()`` returns the raw text; ``set_date`` accepts ISO or date."""

    def __init__(self, master, fmt: str, value=None, width=170):
        super().__init__(master, fg_color="transparent")
        self.fmt = fmt
        self.entry = ctk.CTkEntry(self, width=width, height=36, corner_radius=10, font=T.font(13),
                                  fg_color=T.color("input"), border_color=T.color("border"))
        self.entry.pack(side="left", fill="x", expand=True)
        self.btn = ctk.CTkButton(self, text=T.icon("calendar") or "...", width=36, height=36, corner_radius=10,
                                 font=T.icon_font(15), fg_color=T.color("neutral_btn"),
                                 hover_color=T.color("neutral_hover"), text_color=T.color("text"),
                                 command=self._open)
        self.btn.pack(side="left", padx=(6, 0))
        if value is not None:
            self.set_date(value)

    def set_date(self, value):
        if isinstance(value, str) and value:
            value = datetime.strptime(value, "%Y-%m-%d").date()
        self.entry.delete(0, "end")
        if value:
            self.entry.insert(0, value.strftime(self.fmt))

    def clear(self):
        self.entry.delete(0, "end")

    def get(self) -> str:
        return self.entry.get().strip()

    def get_iso(self) -> str | None:
        from services.validators import parse_date
        text = self.get()
        return parse_date(text, preferred_format=self.fmt) if text else None

    def _open(self):
        try:
            current = datetime.strptime(self.get(), self.fmt).date()
        except ValueError:
            current = date.today()
        CalendarPopup(self, current, self.set_date)


class CalendarPopup(ctk.CTkToplevel):
    def __init__(self, anchor, current: date, on_pick):
        super().__init__(anchor)
        self.overrideredirect(True)
        self.configure(fg_color=T.color("card"))
        self.on_pick = on_pick
        self.year, self.month = current.year, current.month
        self.selected = current
        x = anchor.winfo_rootx()
        y = anchor.winfo_rooty() + anchor.winfo_height() + 4
        self.geometry(f"+{x}+{y}")
        self.frame = ctk.CTkFrame(self, fg_color=T.color("card"), border_width=1, border_color=T.color("border"),
                                  corner_radius=12)
        self.frame.pack(fill="both", expand=True)
        self._render()
        self.after(50, self._grab)
        self.bind("<Escape>", lambda e: self.destroy())

    def _grab(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
            self.bind("<Button-1>", self._click_outside)
        except tk.TclError:
            pass

    def _click_outside(self, event):
        w = event.widget
        try:
            if str(w.winfo_toplevel()) != str(self):
                self.destroy()
        except Exception:
            pass
        x, y = event.x_root, event.y_root
        if not (self.winfo_rootx() <= x <= self.winfo_rootx() + self.winfo_width()
                and self.winfo_rooty() <= y <= self.winfo_rooty() + self.winfo_height()):
            self.destroy()

    def _render(self):
        for w in self.frame.winfo_children():
            w.destroy()
        top = ctk.CTkFrame(self.frame, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=7, sticky="ew", padx=8, pady=(8, 4))
        top.grid_columnconfigure(1, weight=1)
        mk = dict(width=30, height=28, corner_radius=8, fg_color="transparent", hover_color=T.color("card_hover"),
                  text_color=T.color("text"), font=T.icon_font(12))
        ctk.CTkButton(top, text=T.icon("prev") or "<", command=lambda: self._shift(-1), **mk).grid(row=0, column=0)
        label(top, f"{calendar.month_name[self.month]} {self.year}", 13, "bold", anchor="center").grid(
            row=0, column=1, sticky="ew")
        ctk.CTkButton(top, text=T.icon("next") or ">", command=lambda: self._shift(1), **mk).grid(row=0, column=2)
        for i, d in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
            label(self.frame, d, 11, "bold", "muted", anchor="center", width=34).grid(row=1, column=i, padx=1)
        today = date.today()
        for r, week in enumerate(calendar.Calendar().monthdayscalendar(self.year, self.month), start=2):
            for c, d in enumerate(week):
                if not d:
                    continue
                this = date(self.year, self.month, d)
                is_sel = this == self.selected
                b = ctk.CTkButton(self.frame, text=str(d), width=34, height=30, corner_radius=8, font=T.font(12),
                                  fg_color=T.color("accent") if is_sel else "transparent",
                                  text_color=T.color("accent_text") if is_sel else (
                                      T.color("accent") if this == today else T.color("text")),
                                  hover_color=T.color("card_hover"),
                                  command=lambda x=this: self._pick(x))
                b.grid(row=r, column=c, padx=1, pady=1)
        button(self.frame, "Today", lambda: self._pick(today), "secondary", height=28).grid(
            row=9, column=0, columnspan=7, sticky="ew", padx=8, pady=8)

    def _shift(self, delta):
        m = self.month + delta
        self.year += (m - 1) // 12
        self.month = (m - 1) % 12 + 1
        self._render()

    def _pick(self, d):
        self.on_pick(d)
        self.destroy()


def entry(master, placeholder="", width=200, **kw) -> ctk.CTkEntry:
    return ctk.CTkEntry(master, placeholder_text=placeholder, width=width, height=36, corner_radius=10,
                        font=T.font(13), fg_color=T.color("input"), border_color=T.color("border"), **kw)


def option(master, values, command=None, width=170, variable=None) -> ctk.CTkOptionMenu:
    return ctk.CTkOptionMenu(master, values=values, command=command, width=width, height=36, corner_radius=10,
                             font=T.font(13), dropdown_font=T.font(13), variable=variable,
                             fg_color=T.color("input"), button_color=T.color("neutral_btn"),
                             button_hover_color=T.color("neutral_hover"), text_color=T.color("text"),
                             dropdown_fg_color=T.color("card"), dropdown_hover_color=T.color("card_hover"),
                             dropdown_text_color=T.color("text"))


def segmented(master, values, command=None, variable=None) -> ctk.CTkSegmentedButton:
    return ctk.CTkSegmentedButton(master, values=values, command=command, variable=variable, height=34,
                                  font=T.font(12, "bold"), corner_radius=10, fg_color=T.color("neutral_btn"),
                                  unselected_color=T.color("neutral_btn"),
                                  unselected_hover_color=T.color("neutral_hover"),
                                  selected_color=T.color("accent"), selected_hover_color=T.color("accent_hover"),
                                  text_color=(T.PALETTE["text"][0], T.PALETTE["text"][1]))


# ===================================================================== dialogs
class Modal(ctk.CTkToplevel):
    """Base modal window centred on its parent."""

    def __init__(self, master, title, width=520, height=560):
        super().__init__(master)
        self.title(title)
        self.configure(fg_color=T.color("bg"))
        self.resizable(True, True)
        self.minsize(380, 260)
        root = master.winfo_toplevel()
        root.update_idletasks()
        scale = ctk.ScalingTracker.get_window_scaling(root)
        w, h = width, height
        x = root.winfo_rootx() + (root.winfo_width() - int(w * scale)) // 2
        y = root.winfo_rooty() + max(20, (root.winfo_height() - int(h * scale)) // 2)
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        self.transient(root)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._show)

    def _show(self):
        try:
            if self.state() == "withdrawn":
                self.deiconify()
            self.lift()
            self.focus_force()
            self.after(120, self._safe_grab)
        except tk.TclError:
            pass

    def _safe_grab(self):
        try:
            self.grab_set()
        except tk.TclError:
            pass


class FormDialog(Modal):
    """Modal form with labelled fields, inline validation errors and Save/Cancel.

    ``on_submit(values: dict)`` should raise ValidationError for bad input.
    """

    def __init__(self, master, title, on_submit: Callable[[dict], None], width=520, height=600,
                 submit_text="Save", subtitle=""):
        super().__init__(master, title, width, height)
        self.on_submit = on_submit
        self.fields: dict[str, Callable[[], object]] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 6))
        label(head, title, 20, "bold").pack(anchor="w")
        if subtitle:
            label(head, subtitle, 12, color="muted").pack(anchor="w")
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=14)
        self.scroll.grid_columnconfigure(0, weight=1)
        # each form column is its own frame so tall widgets in one column don't stretch the other
        self.body = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.body.grid(row=0, column=0, sticky="new")
        self.body.grid_columnconfigure(0, weight=1)
        self.error = label(self, "", 12, color="bad", wraplength=width - 60, justify="left")
        self.error.grid(row=2, column=0, sticky="ew", padx=24)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=24, pady=(6, 20))
        button(foot, "Cancel", self.destroy, "secondary", width=110).pack(side="right")
        self.submit_btn = button(foot, submit_text, self._submit, "primary", width=130)
        self.submit_btn.pack(side="right", padx=(0, 10))
        self.bind("<Control-Return>", lambda e: self._submit())
        self._row = 0
        self._col = 0

    def next_column(self):
        """Continue the form in a new column (for wide dialogs)."""
        self._col += 1
        self._row = 0
        self.body = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.body.grid(row=0, column=self._col, sticky="new")
        self.body.grid_columnconfigure(0, weight=1)
        for c in range(self._col + 1):
            self.scroll.grid_columnconfigure(c, weight=1, uniform="formcols")

    def _label(self, text, hint=""):
        f = ctk.CTkFrame(self.body, fg_color="transparent")
        f.grid(row=self._row, column=0, sticky="ew", padx=10, pady=(10, 4))
        label(f, text, 12, "bold", "muted").pack(side="left")
        if hint:
            label(f, f"  {hint}", 11, color="faint").pack(side="left")
        self._row += 1

    def place(self, widget, pady=(0, 2)):
        widget.grid(row=self._row, column=0, sticky="ew", padx=10, pady=pady)
        self._row += 1
        return widget

    def add_entry(self, key, text, value="", placeholder="", hint=""):
        self._label(text, hint)
        e = self.place(entry(self.body, placeholder))
        if value not in (None, ""):
            e.insert(0, str(value))
        self.fields[key] = e.get
        return e

    def add_option(self, key, text, values, value=None, command=None):
        self._label(text)
        var = tk.StringVar(value=value if value is not None else (values[0] if values else ""))
        o = self.place(option(self.body, values, command, variable=var))
        self.fields[key] = var.get
        return o, var

    def add_segmented(self, key, text, values, value=None, command=None):
        self._label(text)
        var = tk.StringVar(value=value or values[0])
        s = self.place(segmented(self.body, values, command, var))
        self.fields[key] = var.get
        return s, var

    def add_date(self, key, text, fmt, value=None):
        self._label(text, f"({_fmt_hint(fmt)})")
        d = self.place(DateEntry(self.body, fmt, value or date.today()))
        self.fields[key] = d.get
        return d

    def add_text(self, key, text, value="", height=70):
        self._label(text)
        t = ctk.CTkTextbox(self.body, height=height, corner_radius=10, font=T.font(13),
                           fg_color=T.color("input"), border_color=T.color("border"), border_width=2)
        self.place(t)
        if value:
            t.insert("1.0", value)
        self.fields[key] = lambda: t.get("1.0", "end").strip()
        return t

    def values(self) -> dict:
        return {k: fn() for k, fn in self.fields.items()}

    def _submit(self):
        try:
            self.on_submit(self.values())
        except ValidationError as exc:
            self.error.configure(text=f"{T.icon('warning')}  {exc}" if T.has_icons() else str(exc))
            return
        except Exception as exc:  # database or unexpected errors stay inside the dialog
            self.error.configure(text=str(exc))
            return
        self.destroy()


def _fmt_hint(fmt: str) -> str:
    return fmt.replace("%Y", "YYYY").replace("%m", "MM").replace("%d", "DD")


class ConfirmDialog(Modal):
    def __init__(self, master, title, message, confirm_text="Delete", danger=True):
        super().__init__(master, title, 440, 230)
        self.result = False
        self.grid_columnconfigure(0, weight=1)
        icon_label(self, "warning" if danger else "info", 26, "bad" if danger else "accent").grid(
            row=0, column=0, sticky="w", padx=24, pady=(22, 4))
        label(self, title, 17, "bold").grid(row=1, column=0, sticky="w", padx=24)
        label(self, message, 13, color="muted", wraplength=390, justify="left").grid(
            row=2, column=0, sticky="w", padx=24, pady=(4, 10))
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=24, pady=(4, 18))
        button(foot, "Cancel", self.destroy, "secondary", width=100).pack(side="right")
        b = ctk.CTkButton(foot, text=confirm_text, width=120, height=36, corner_radius=10, font=T.font(13, "bold"),
                          fg_color=T.color("bad") if danger else T.color("accent"),
                          hover_color=T.color("critical") if danger else T.color("accent_hover"),
                          text_color="#FFFFFF" if danger else T.color("accent_text"), command=self._yes)
        b.pack(side="right", padx=(0, 10))
        self.bind("<Return>", lambda e: self._yes())

    def _yes(self):
        self.result = True
        self.destroy()


def confirm(master, title, message, confirm_text="Delete", danger=True) -> bool:
    dlg = ConfirmDialog(master, title, message, confirm_text, danger)
    master.wait_window(dlg)
    return dlg.result


class Toast(ctk.CTkFrame):
    """Transient notification shown in the bottom-right corner of the window."""

    def __init__(self, root, message, kind="success", duration=3200):
        colors = {"success": ("good", "check"), "error": ("bad", "warning"), "info": ("accent", "info"),
                  "warning": ("warn", "warning")}
        c, ic = colors.get(kind, colors["info"])
        super().__init__(root, fg_color=T.color("card"), border_width=1, border_color=T.color(c), corner_radius=12)
        icon_label(self, ic, 16, c).pack(side="left", padx=(14, 8), pady=12)
        label(self, message, 13, wraplength=380).pack(side="left", padx=(0, 16), pady=12)
        self.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor="se")
        self.lift()
        self.after(duration, self.destroy)
