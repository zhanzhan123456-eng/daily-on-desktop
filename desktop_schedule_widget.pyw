# -*- coding: utf-8 -*-
import ctypes
import json
import os
import tkinter as tk
from datetime import datetime, time, timedelta
from pathlib import Path
from tkinter import messagebox
from uuid import uuid4


APP_NAME = "DesktopScheduleWidget"
DATA_DIR = Path(os.getenv("APPDATA", Path.home())) / APP_NAME
DATA_FILE = DATA_DIR / "schedule.json"
CONFIG_FILE = DATA_DIR / "config.json"

VISIBLE_DAYS = 7

COLORS = {
    "bg": "#f4f6f2",
    "panel": "#ffffff",
    "ink": "#1f2933",
    "muted": "#68737d",
    "line": "#d8ded7",
    "accent": "#1b7f79",
    "accent_dark": "#125f5b",
    "danger": "#b43b45",
    "today": "#fff3d6",
    "overdue": "#ffe7e7",
    "important": "#c93a32",
    "important_bg": "#fff0ed",
    "done_bg": "#edf1ef",
}


def enable_high_dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def read_json(path, fallback):
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        return fallback
    return fallback


def write_json(path, value):
    ensure_data_dir()
    with path.open("w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)


def parse_item_datetime(item):
    text = "{} {}".format(item.get("date", ""), item.get("time", "00:00") or "00:00")
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError:
        return datetime.max


def friendly_day(dt):
    today = datetime.now().date()
    day = dt.date()
    if day == today:
        return "今天"
    if day == today + timedelta(days=1):
        return "明天"
    if day == today - timedelta(days=1):
        return "昨天"
    return dt.strftime("%m-%d")


def is_visible_in_seven_days(item, now):
    dt = parse_item_datetime(item)
    if dt == datetime.max:
        return False
    start = datetime.combine(now.date(), time.min)
    end = start + timedelta(days=VISIBLE_DAYS)
    if not item.get("done", False) and dt < start:
        return True
    return start <= dt < end


def importance_rank(item):
    return 0 if item.get("level") == "important" else 1


class ScheduleWidget:
    def __init__(self, root):
        self.root = root
        self.items = read_json(DATA_FILE, [])
        self.config = {
            "geometry": "380x560+80+80",
            "topmost": True,
            "locked": False,
            "alpha": 0.98,
        }
        self.config.update(read_json(CONFIG_FILE, {}))

        self.drag_offset = (0, 0)
        self.form_visible = False
        self.title_var = tk.StringVar()
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        next_hour = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.time_var = tk.StringVar(value=next_hour.strftime("%H:%M"))
        self.note_var = tk.StringVar()
        self.level_var = tk.StringVar(value="normal")

        self.configure_root()
        self.build_ui()
        self.render_items()

    def configure_root(self):
        self.root.title("桌面日程")
        self.root.geometry(self.config.get("geometry", "380x560+80+80"))
        self.root.minsize(340, 460)
        self.root.configure(bg=COLORS["bg"])
        self.root.attributes("-topmost", bool(self.config.get("topmost", True)))
        self.root.attributes("-alpha", float(self.config.get("alpha", 0.98)))
        self.root.overrideredirect(True)
        try:
            dpi = self.root.winfo_fpixels("1i")
            self.root.tk.call("tk", "scaling", max(1.0, dpi / 72.0))
        except tk.TclError:
            pass
        try:
            self.root.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        self.container = tk.Frame(self.root, bg=COLORS["bg"], highlightthickness=1, highlightbackground=COLORS["line"])
        self.container.pack(fill="both", expand=True)

        self.header = tk.Frame(self.container, bg=COLORS["accent"], height=48)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)
        self.header.bind("<ButtonPress-1>", self.start_drag)
        self.header.bind("<B1-Motion>", self.on_drag)
        self.header.bind("<ButtonRelease-1>", lambda _event: self.save_config())

        title = tk.Label(
            self.header,
            text="桌面日程",
            fg="white",
            bg=COLORS["accent"],
            font=("Microsoft YaHei UI", 13, "bold"),
        )
        title.pack(side="left", padx=(14, 8))
        title.bind("<ButtonPress-1>", self.start_drag)
        title.bind("<B1-Motion>", self.on_drag)

        self.count_label = tk.Label(
            self.header,
            text="",
            fg="#d6fffb",
            bg=COLORS["accent"],
            font=("Microsoft YaHei UI", 9),
        )
        self.count_label.pack(side="left")
        self.count_label.bind("<ButtonPress-1>", self.start_drag)
        self.count_label.bind("<B1-Motion>", self.on_drag)

        self.add_button = self.header_button("+", self.toggle_form)
        self.lock_button = self.header_button("锁", self.toggle_lock)
        self.pin_button = self.header_button("顶", self.toggle_topmost)
        self.min_button = self.header_button("_", self.minimize)
        self.close_button = self.header_button("x", self.close)

        self.form = tk.Frame(self.container, bg=COLORS["panel"], padx=12, pady=10)
        self.build_form()

        self.list_shell = tk.Frame(self.container, bg=COLORS["bg"])
        self.list_shell.pack(fill="both", expand=True, padx=10, pady=(10, 8))

        self.canvas = tk.Canvas(self.list_shell, bg=COLORS["bg"], highlightthickness=0)
        self.scrollbar = tk.Scrollbar(self.list_shell, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=COLORS["bg"])
        self.list_window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.list_frame.bind("<Configure>", self.update_scroll_region)
        self.canvas.bind("<Configure>", self.resize_list_window)
        self.canvas.bind_all("<MouseWheel>", self.on_mousewheel)

        footer = tk.Frame(self.container, bg=COLORS["bg"])
        footer.pack(fill="x", padx=12, pady=(0, 10))
        tk.Label(
            footer,
            text="显示今天起 7 天内日程",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Microsoft YaHei UI", 8),
        ).pack(side="left")
        self.status_label = tk.Label(footer, text="", bg=COLORS["bg"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 8))
        self.status_label.pack(side="right")

        self.refresh_header_state()

    def header_button(self, text, command):
        button = tk.Button(
            self.header,
            text=text,
            command=command,
            width=3,
            relief="flat",
            bg=COLORS["accent"],
            activebackground=COLORS["accent_dark"],
            fg="white",
            activeforeground="white",
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        )
        button.pack(side="right", padx=(0, 2), pady=8)
        return button

    def build_form(self):
        row1 = tk.Frame(self.form, bg=COLORS["panel"])
        row1.pack(fill="x", pady=(0, 8))
        tk.Label(row1, text="事项", bg=COLORS["panel"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Entry(row1, textvariable=self.title_var, relief="solid", bd=1, font=("Microsoft YaHei UI", 10)).pack(
            side="left", fill="x", expand=True, padx=(8, 0)
        )

        row2 = tk.Frame(self.form, bg=COLORS["panel"])
        row2.pack(fill="x", pady=(0, 8))
        tk.Label(row2, text="日期", bg=COLORS["panel"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Entry(row2, textvariable=self.date_var, relief="solid", bd=1, width=12, font=("Microsoft YaHei UI", 10)).pack(
            side="left", padx=(8, 12)
        )
        tk.Label(row2, text="时间", bg=COLORS["panel"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Entry(row2, textvariable=self.time_var, relief="solid", bd=1, width=7, font=("Microsoft YaHei UI", 10)).pack(
            side="left", padx=(8, 0)
        )

        row3 = tk.Frame(self.form, bg=COLORS["panel"])
        row3.pack(fill="x", pady=(0, 8))
        tk.Label(row3, text="级别", bg=COLORS["panel"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Radiobutton(
            row3,
            text="普通",
            variable=self.level_var,
            value="normal",
            bg=COLORS["panel"],
            activebackground=COLORS["panel"],
            fg=COLORS["ink"],
            selectcolor=COLORS["panel"],
            font=("Microsoft YaHei UI", 9),
        ).pack(side="left", padx=(8, 2))
        tk.Radiobutton(
            row3,
            text="重要",
            variable=self.level_var,
            value="important",
            bg=COLORS["panel"],
            activebackground=COLORS["panel"],
            fg=COLORS["important"],
            selectcolor=COLORS["panel"],
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="left")

        row4 = tk.Frame(self.form, bg=COLORS["panel"])
        row4.pack(fill="x", pady=(0, 10))
        tk.Label(row4, text="备注", bg=COLORS["panel"], fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Entry(row4, textvariable=self.note_var, relief="solid", bd=1, font=("Microsoft YaHei UI", 10)).pack(
            side="left", fill="x", expand=True, padx=(8, 0)
        )

        row5 = tk.Frame(self.form, bg=COLORS["panel"])
        row5.pack(fill="x")
        tk.Button(
            row5,
            text="保存",
            command=self.add_item,
            relief="flat",
            bg=COLORS["accent"],
            activebackground=COLORS["accent_dark"],
            fg="white",
            activeforeground="white",
            font=("Microsoft YaHei UI", 10, "bold"),
            padx=14,
            pady=4,
            cursor="hand2",
        ).pack(side="right")
        tk.Button(
            row5,
            text="取消",
            command=self.toggle_form,
            relief="flat",
            bg="#e5e9e4",
            activebackground="#d6ddd5",
            fg=COLORS["ink"],
            activeforeground=COLORS["ink"],
            font=("Microsoft YaHei UI", 10),
            padx=12,
            pady=4,
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

    def update_scroll_region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def resize_list_window(self, event):
        self.canvas.itemconfigure(self.list_window, width=event.width)

    def on_mousewheel(self, event):
        if self.root.focus_get() is not None:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def start_drag(self, event):
        self.drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def on_drag(self, event):
        if self.config.get("locked", False):
            return
        x = event.x_root - self.drag_offset[0]
        y = event.y_root - self.drag_offset[1]
        self.root.geometry("+{}+{}".format(x, y))

    def toggle_form(self):
        self.form_visible = not self.form_visible
        if self.form_visible:
            self.form.pack(fill="x", padx=10, pady=(10, 0), before=self.list_shell)
            self.add_button.configure(text="-")
        else:
            self.form.pack_forget()
            self.add_button.configure(text="+")

    def add_item(self):
        title = self.title_var.get().strip()
        date_text = self.date_var.get().strip()
        time_text = self.time_var.get().strip()
        note = self.note_var.get().strip()
        level = self.level_var.get()

        if not title:
            messagebox.showwarning("缺少事项", "请输入日程事项。")
            return
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            messagebox.showwarning("日期格式不正确", "日期请使用 YYYY-MM-DD，例如 2026-05-24。")
            return
        try:
            datetime.strptime(time_text, "%H:%M")
        except ValueError:
            messagebox.showwarning("时间格式不正确", "时间请使用 HH:MM，例如 09:30。")
            return

        self.items.append(
            {
                "id": str(uuid4()),
                "title": title,
                "date": date_text,
                "time": time_text,
                "note": note,
                "level": level,
                "done": False,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        self.title_var.set("")
        self.note_var.set("")
        self.level_var.set("normal")
        self.save_items()
        self.render_items()

    def sorted_items(self, items):
        return sorted(items, key=lambda item: (importance_rank(item), parse_item_datetime(item)))

    def section_label(self, text):
        label = tk.Label(
            self.list_frame,
            text=text,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            anchor="w",
            font=("Microsoft YaHei UI", 9, "bold"),
        )
        label.pack(fill="x", pady=(4, 6), padx=(2, 4))

    def render_items(self):
        for child in self.list_frame.winfo_children():
            child.destroy()

        now = datetime.now()
        visible_items = [item for item in self.items if is_visible_in_seven_days(item, now)]
        pending = self.sorted_items([item for item in visible_items if not item.get("done", False)])
        completed = sorted(
            [item for item in visible_items if item.get("done", False)],
            key=lambda item: parse_item_datetime(item),
            reverse=True,
        )

        important_count = len([item for item in pending if item.get("level") == "important"])
        self.count_label.configure(text="{} 待办 / {} 重要".format(len(pending), important_count))

        if not visible_items:
            empty = tk.Frame(self.list_frame, bg=COLORS["bg"], pady=40)
            empty.pack(fill="x")
            tk.Label(
                empty,
                text="未来 7 天暂无日程",
                bg=COLORS["bg"],
                fg=COLORS["muted"],
                font=("Microsoft YaHei UI", 12, "bold"),
            ).pack()
            tk.Label(
                empty,
                text="点击右上角 + 添加",
                bg=COLORS["bg"],
                fg=COLORS["muted"],
                font=("Microsoft YaHei UI", 9),
            ).pack(pady=(4, 0))
            self.status_label.configure(text="")
            return

        if pending:
            self.section_label("未完成")
            for item in pending:
                self.render_item(item, now)

        if completed:
            self.section_label("已完成")
            for item in completed:
                self.render_item(item, now)

        next_item = None
        for item in pending:
            if parse_item_datetime(item) >= now:
                next_item = item
                break

        if next_item:
            dt = parse_item_datetime(next_item)
            self.status_label.configure(text="下一项 {} {}".format(friendly_day(dt), dt.strftime("%H:%M")))
        else:
            self.status_label.configure(text="")

    def render_item(self, item, now):
        dt = parse_item_datetime(item)
        is_done = bool(item.get("done", False))
        is_important = item.get("level") == "important"
        overdue = (not is_done) and dt < now
        today = dt.date() == now.date()

        bg = COLORS["panel"]
        if is_done:
            bg = COLORS["done_bg"]
        elif overdue:
            bg = COLORS["overdue"]
        elif is_important:
            bg = COLORS["important_bg"]
        elif today:
            bg = COLORS["today"]

        card = tk.Frame(self.list_frame, bg=bg, highlightthickness=1, highlightbackground=COLORS["line"])
        card.pack(fill="x", pady=(0, 8), padx=(0, 4))

        top = tk.Frame(card, bg=bg)
        top.pack(fill="x", padx=10, pady=(8, 2))
        date_label = "{} {}".format(friendly_day(dt), dt.strftime("%H:%M"))
        tk.Label(top, text=date_label, bg=bg, fg=COLORS["accent"], font=("Microsoft YaHei UI", 9, "bold")).pack(side="left")
        if is_important:
            tk.Label(top, text="重要", bg=bg, fg=COLORS["important"], font=("Microsoft YaHei UI", 9, "bold")).pack(
                side="left", padx=(8, 0)
            )
        else:
            tk.Label(top, text="普通", bg=bg, fg=COLORS["muted"], font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(8, 0))
        if overdue:
            tk.Label(top, text="已过期", bg=bg, fg=COLORS["danger"], font=("Microsoft YaHei UI", 9, "bold")).pack(
                side="left", padx=(8, 0)
            )

        action_box = tk.Frame(top, bg=bg)
        action_box.pack(side="right")
        tk.Button(
            action_box,
            text="✓" if not is_done else "↺",
            width=2,
            command=lambda item_id=item["id"]: self.toggle_done(item_id),
            relief="flat",
            bg=bg,
            activebackground="#d6ddd5",
            fg=COLORS["accent"],
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        ).pack(side="left")
        tk.Button(
            action_box,
            text="x",
            width=2,
            command=lambda item_id=item["id"]: self.delete_item(item_id),
            relief="flat",
            bg=bg,
            activebackground="#efd8db",
            fg=COLORS["danger"],
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        ).pack(side="left")

        title_font = ("Microsoft YaHei UI", 11, "overstrike") if is_done else ("Microsoft YaHei UI", 11, "bold")
        title_fg = COLORS["muted"] if is_done else COLORS["ink"]
        tk.Label(
            card,
            text=item.get("title", ""),
            bg=bg,
            fg=title_fg,
            anchor="w",
            justify="left",
            wraplength=305,
            font=title_font,
        ).pack(fill="x", padx=10)
        if item.get("note"):
            tk.Label(
                card,
                text=item.get("note", ""),
                bg=bg,
                fg=COLORS["muted"],
                anchor="w",
                justify="left",
                wraplength=305,
                font=("Microsoft YaHei UI", 9),
            ).pack(fill="x", padx=10, pady=(3, 8))
        else:
            tk.Frame(card, height=8, bg=bg).pack(fill="x")

    def toggle_done(self, item_id):
        for item in self.items:
            if item.get("id") == item_id:
                item["done"] = not item.get("done", False)
                item["done_at"] = datetime.now().isoformat(timespec="seconds") if item["done"] else ""
                break
        self.save_items()
        self.render_items()

    def delete_item(self, item_id):
        self.items = [item for item in self.items if item.get("id") != item_id]
        self.save_items()
        self.render_items()

    def save_items(self):
        write_json(DATA_FILE, self.items)

    def refresh_header_state(self):
        self.lock_button.configure(bg=COLORS["accent_dark"] if self.config.get("locked", False) else COLORS["accent"])
        self.pin_button.configure(bg=COLORS["accent_dark"] if self.config.get("topmost", True) else COLORS["accent"])

    def toggle_lock(self):
        self.config["locked"] = not self.config.get("locked", False)
        self.refresh_header_state()
        self.save_config()

    def toggle_topmost(self):
        self.config["topmost"] = not self.config.get("topmost", True)
        self.root.attributes("-topmost", bool(self.config["topmost"]))
        self.refresh_header_state()
        self.save_config()

    def minimize(self):
        self.root.overrideredirect(False)
        self.root.iconify()
        self.root.after(250, self.restore_frame)

    def restore_frame(self):
        if self.root.state() == "normal":
            self.root.overrideredirect(True)
        else:
            self.root.after(250, self.restore_frame)

    def save_config(self):
        self.config["geometry"] = self.root.geometry()
        write_json(CONFIG_FILE, self.config)

    def close(self):
        self.save_config()
        self.root.destroy()


def main():
    enable_high_dpi()
    ensure_data_dir()
    root = tk.Tk()
    ScheduleWidget(root)
    root.mainloop()


if __name__ == "__main__":
    main()
