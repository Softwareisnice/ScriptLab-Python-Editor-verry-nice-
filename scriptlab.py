import contextlib
import io
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

APP_NAME = "SCRIPT LAB"
BG = "#10131c"
PANEL = "#171c29"
PANEL_2 = "#1d2434"
EDITOR_BG = "#111724"
FG = "#e7ebf5"
MUTED = "#8e9ab2"
ACCENT = "#8b7cff"
ACCENT_HOVER = "#a195ff"
GREEN = "#55d6a5"
RED = "#ff6b81"
BORDER = "#2b3448"

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ScriptLab"
SESSION_FILE = APP_DIR / "tabs.json"

DEFAULT_CODE = (
    'print("Welcome to ScriptLab!")\n\n'
    'name = "World"\n'
    'for i in range(3):\n'
    '    print(f"Hello, {name}! Run {i + 1}")\n'
)


class ScriptLab:
    def __init__(self, root):
        self.root = root
        self.root.title("ScriptLab — Python Studio")
        self.root.geometry("1280x820")
        self.root.minsize(980, 650)
        self.root.configure(bg=BG)

        self.tabs = {}
        self.active_tab_id = None
        self.untitled_counter = 1
        self.process = None
        self.reader_thread = None
        self.output_queue = queue.Queue()
        self.poll_after_id = None
        self._autosave_job = None
        self._highlight_jobs = {}
        self.preview_root = None

        self._configure_styles()
        self._build_ui()
        self._bind_shortcuts()
        self._restore_session()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                        borderwidth=0, focusthickness=0, padding=(14, 9),
                        font=("Segoe UI Semibold", 9))
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#48445f")])
        style.configure("Secondary.TButton", background=PANEL_2, foreground=FG,
                        borderwidth=0, focusthickness=0, padding=(11, 9),
                        font=("Segoe UI", 9))
        style.map("Secondary.TButton", background=[("active", "#2b354b")])
        style.configure("Stop.TButton", background="#482532", foreground="#ff9bab",
                        borderwidth=0, focusthickness=0, padding=(11, 9),
                        font=("Segoe UI Semibold", 9))
        style.map("Stop.TButton", background=[("active", "#633044")])
        style.configure("EditorTabs.TNotebook", background=PANEL, borderwidth=0, tabmargins=(2, 4, 2, 0))
        style.configure("EditorTabs.TNotebook.Tab", background=PANEL_2, foreground=MUTED,
                        padding=(13, 7), font=("Segoe UI", 9))
        style.map("EditorTabs.TNotebook.Tab",
                  background=[("selected", EDITOR_BG)],
                  foreground=[("selected", FG)])
        style.configure("SideTabs.TNotebook", background=PANEL, borderwidth=0, tabmargins=(5, 5, 5, 0))
        style.configure("SideTabs.TNotebook.Tab", background=PANEL_2, foreground=MUTED,
                        padding=(12, 7), font=("Segoe UI", 9))
        style.map("SideTabs.TNotebook.Tab",
                  background=[("selected", "#0d111a")],
                  foreground=[("selected", FG)])

    def _build_ui(self):
        header = tk.Frame(self.root, bg=BG, padx=22, pady=14)
        header.pack(fill="x")
        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left")
        mark = tk.Canvas(brand, width=34, height=34, bg=BG, highlightthickness=0)
        mark.pack(side="left", padx=(0, 10))
        mark.create_rectangle(2, 2, 32, 32, fill=ACCENT, outline="")
        mark.create_text(17, 17, text="S", fill="white", font=("Segoe UI Bold", 17))
        title_box = tk.Frame(brand, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text=APP_NAME, bg=BG, fg=FG,
                 font=("Segoe UI Semibold", 15)).pack(anchor="w")
        tk.Label(title_box, text="PYTHON STUDIO  •  LOCAL WORKSPACE", bg=BG, fg=MUTED,
                 font=("Segoe UI", 8)).pack(anchor="w", pady=(1, 0))

        self.file_label = tk.Label(header, text="Untitled 1", bg=BG, fg=MUTED,
                                   font=("Segoe UI", 9))
        self.file_label.pack(side="right", padx=(10, 0))

        toolbar = tk.Frame(self.root, bg=PANEL, padx=14, pady=9)
        toolbar.pack(fill="x", padx=18, pady=(0, 14))
        ttk.Button(toolbar, text="＋  New Tab", style="Secondary.TButton", command=self.new_tab).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Open", style="Secondary.TButton", command=self.open_file).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Save", style="Secondary.TButton", command=self.save_file).pack(side="left", padx=4)
        ttk.Button(toolbar, text="×  Close Tab", style="Secondary.TButton", command=self.close_current_tab).pack(side="left", padx=4)

        spacer = tk.Frame(toolbar, bg=PANEL)
        spacer.pack(side="left", expand=True, fill="x")
        self.preview_button = ttk.Button(toolbar, text="▣  GUI Preview", style="Secondary.TButton", command=self.preview_gui)
        self.preview_button.pack(side="left", padx=(4, 6))
        self.run_button = ttk.Button(toolbar, text="▶  Run", style="Accent.TButton", command=self.run_script)
        self.run_button.pack(side="left", padx=4)
        self.stop_button = ttk.Button(toolbar, text="■  Stop", style="Stop.TButton", command=self.stop_script, state="disabled")
        self.stop_button.pack(side="left", padx=4)

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        body.grid_columnconfigure(0, weight=3, uniform="col")
        body.grid_columnconfigure(1, weight=2, uniform="col")
        body.grid_rowconfigure(0, weight=1)

        editor_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        editor_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        output_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        output_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        editor_head = tk.Frame(editor_panel, bg=PANEL, padx=15, pady=11)
        editor_head.pack(fill="x")
        tk.Label(editor_head, text="CODE EDITOR", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 9)).pack(side="left")
        tk.Label(editor_head, text="PYTHON  •  UTF-8", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="right")
        tk.Frame(editor_panel, bg=BORDER, height=1).pack(fill="x")
        self.editor_notebook = ttk.Notebook(editor_panel, style="EditorTabs.TNotebook")
        self.editor_notebook.pack(fill="both", expand=True, padx=7, pady=(3, 7))
        self.editor_notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        side_head = tk.Frame(output_panel, bg=PANEL, padx=15, pady=11)
        side_head.pack(fill="x")
        tk.Label(side_head, text="WORKSPACE", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 9)).pack(side="left")
        tk.Frame(output_panel, bg=BORDER, height=1).pack(fill="x")
        self.side_notebook = ttk.Notebook(output_panel, style="SideTabs.TNotebook")
        self.side_notebook.pack(fill="both", expand=True)

        console_page = tk.Frame(self.side_notebook, bg="#0d111a")
        preview_page = tk.Frame(self.side_notebook, bg="#0d111a")
        self.side_notebook.add(console_page, text="Console")
        self.side_notebook.add(preview_page, text="GUI Preview")

        console_head = tk.Frame(console_page, bg="#0d111a", padx=12, pady=8)
        console_head.pack(fill="x")
        tk.Label(console_head, text="OUTPUT", bg="#0d111a", fg=MUTED,
                 font=("Segoe UI Semibold", 8)).pack(side="left")
        ttk.Button(console_head, text="Clear", style="Secondary.TButton", command=self.clear_output).pack(side="right")
        self.console = tk.Text(console_page, state="disabled", wrap="word", padx=13, pady=12,
                               border=0, background="#0d111a", foreground="#cbd4e5",
                               insertbackground=FG, font=("Consolas", 9), highlightthickness=0)
        self.console.pack(fill="both", expand=True)
        self.console.tag_configure("system", foreground="#8d9ab3")
        self.console.tag_configure("success", foreground=GREEN)
        self.console.tag_configure("error", foreground=RED)
        self.console.tag_configure("prompt", foreground=ACCENT)

        preview_head = tk.Frame(preview_page, bg="#0d111a", padx=12, pady=8)
        preview_head.pack(fill="x")
        tk.Label(preview_head, text="LIVE TKINTER PREVIEW", bg="#0d111a", fg=MUTED,
                 font=("Segoe UI Semibold", 8)).pack(side="left")
        ttk.Button(preview_head, text="Clear Preview", style="Secondary.TButton", command=self.clear_preview).pack(side="right")
        tk.Frame(preview_page, bg=BORDER, height=1).pack(fill="x")
        self.preview_host = tk.Frame(preview_page, bg="#f4f4f5")
        self.preview_host.pack(fill="both", expand=True, padx=10, pady=10)
        tk.Label(self.preview_host, text="Your Tkinter app preview will appear here.",
                 bg="#f4f4f5", fg="#64748b", font=("Segoe UI", 10)).pack(expand=True)

        footer = tk.Frame(self.root, bg=BG, padx=22, pady=8)
        footer.pack(fill="x")
        self.status_dot = tk.Canvas(footer, width=9, height=9, bg=BG, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 7))
        self._draw_status_dot(MUTED)
        self.status_label = tk.Label(footer, text="Ready", bg=BG, fg=MUTED,
                                     font=("Segoe UI", 9))
        self.status_label.pack(side="left")
        tk.Label(footer, text="Scripts run locally with your Windows user permissions.",
                 bg=BG, fg="#68758d", font=("Segoe UI", 8)).pack(side="right")

    def _create_tab(self, content="", file_path=None, title=None, mark_dirty=False, select=True):
        page = tk.Frame(self.editor_notebook, bg=EDITOR_BG)
        tab_id = str(page)
        if title is None:
            title = Path(file_path).name if file_path else f"Untitled {self.untitled_counter}"
            if not file_path:
                self.untitled_counter += 1

        line_numbers = tk.Text(page, width=4, padx=8, pady=12, takefocus=0,
                               border=0, background=EDITOR_BG, foreground="#64718b",
                               font=("Consolas", 10), state="disabled", wrap="none",
                               cursor="arrow", highlightthickness=0)
        line_numbers.pack(side="left", fill="y")
        editor = tk.Text(page, undo=True, padx=12, pady=12, wrap="none",
                         border=0, background=EDITOR_BG, foreground=FG,
                         insertbackground="#ffffff", selectbackground="#394365",
                         font=("Consolas", 10), tabs=(32,), spacing1=1,
                         highlightthickness=0)
        editor.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(page, orient="vertical", command=lambda *a, e=editor, ln=line_numbers: self._scroll_editor(e, ln, *a))
        scrollbar.pack(side="right", fill="y")
        editor.configure(yscrollcommand=lambda first, last, sb=scrollbar, ln=line_numbers: self._on_editor_scroll(sb, ln, first, last))

        for tag, color in (("keyword", "#c6a0f6"), ("string", "#a6da95"),
                           ("comment", "#78869f"), ("number", "#f5a97f"),
                           ("builtin", "#8bd5ca"), ("function", "#8aadf4")):
            editor.tag_configure(tag, foreground=color)

        self.tabs[tab_id] = {
            "page": page, "editor": editor, "line_numbers": line_numbers,
            "scrollbar": scrollbar, "file_path": file_path, "title": title,
            "dirty": bool(mark_dirty), "highlight_job": None,
        }
        self.editor_notebook.add(page, text=title + (" •" if mark_dirty else ""))
        editor.bind("<<Modified>>", lambda event, tid=tab_id: self._on_modified(event, tid))
        editor.bind("<KeyRelease>", lambda event, tid=tab_id: self._schedule_highlight(tid))
        editor.bind("<MouseWheel>", lambda event, tid=tab_id: self._update_line_numbers(tid))
        editor.bind("<Button-1>", lambda event, tid=tab_id: self._update_line_numbers(tid))
        editor.bind("<Tab>", lambda event, tid=tab_id: self._insert_spaces(tid))
        editor.bind("<Return>", lambda event, tid=tab_id: self._auto_indent(tid))
        editor.insert("1.0", content)
        editor.edit_modified(False)
        self._update_line_numbers(tab_id)
        self._highlight_now(tab_id)
        if select:
            self.editor_notebook.select(page)
            self.active_tab_id = tab_id
            self._update_file_label()
        return tab_id

    def _current_tab(self):
        if self.active_tab_id in self.tabs:
            return self.tabs[self.active_tab_id]
        selected = self.editor_notebook.select()
        if selected:
            return self.tabs.get(selected)
        return None

    def _tab_id_for_page(self, page):
        return str(page)

    def _on_tab_changed(self, _event=None):
        selected = self.editor_notebook.select()
        if selected and selected in self.tabs:
            self.active_tab_id = selected
            self._update_file_label()
            self._update_line_numbers(selected)
            self._schedule_autosave()

    def _update_file_label(self):
        tab = self._current_tab()
        if not tab:
            self.file_label.configure(text="No open tab")
            return
        self.file_label.configure(text=tab["title"] + (" •" if tab["dirty"] else ""))

    def _bind_shortcuts(self):
        self.root.bind("<Control-n>", lambda _e: self.new_tab())
        self.root.bind("<Control-o>", lambda _e: self.open_file())
        self.root.bind("<Control-s>", lambda _e: self.save_file())
        self.root.bind("<Control-Return>", lambda _e: self.run_script())
        self.root.bind("<Control-Shift-k>", lambda _e: self.clear_output())
        self.root.bind("<Control-w>", lambda _e: self.close_current_tab())
        self.root.bind("<Control-Tab>", lambda _e: self.next_tab())

    def _get_editor_text(self, tab_id=None):
        tab = self.tabs.get(tab_id) if tab_id else self._current_tab()
        return tab["editor"].get("1.0", "end-1c") if tab else ""

    def _on_modified(self, _event, tab_id):
        tab = self.tabs.get(tab_id)
        if tab and tab["editor"].edit_modified():
            tab["dirty"] = True
            tab["editor"].edit_modified(False)
            self._update_tab_label(tab_id)
            self._update_line_numbers(tab_id)
            self._schedule_autosave()

    def _update_tab_label(self, tab_id):
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        label = tab["title"] + (" •" if tab["dirty"] else "")
        try:
            self.editor_notebook.tab(tab["page"], text=label)
        except tk.TclError:
            pass
        if tab_id == self.active_tab_id:
            self._update_file_label()

    def _update_line_numbers(self, tab_id):
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        editor = tab["editor"]
        numbers = tab["line_numbers"]
        try:
            count = int(editor.index("end-1c").split(".")[0])
            current = editor.index("insert").split(".")[0]
            nums = "\n".join(str(i) for i in range(1, count + 1))
            numbers.configure(state="normal")
            numbers.delete("1.0", "end")
            numbers.insert("1.0", nums)
            numbers.configure(state="disabled")
            numbers.tag_remove("current", "1.0", "end")
            numbers.tag_configure("current", foreground="#d7dfff")
            numbers.tag_add("current", f"{current}.0", f"{current}.end")
        except tk.TclError:
            pass

    def _scroll_editor(self, editor, line_numbers, *args):
        editor.yview(*args)
        line_numbers.yview(*args)

    def _on_editor_scroll(self, scrollbar, line_numbers, first, last):
        scrollbar.set(first, last)
        line_numbers.yview_moveto(first)

    def _insert_spaces(self, tab_id):
        tab = self.tabs.get(tab_id)
        if tab:
            tab["editor"].insert("insert", "    ")
        return "break"

    def _auto_indent(self, tab_id):
        tab = self.tabs.get(tab_id)
        if not tab:
            return None
        editor = tab["editor"]
        try:
            line = editor.get("insert linestart", "insert")
            indent = re.match(r"[ \t]*", line).group(0)
            if line.rstrip().endswith(":"):
                indent += "    "
            editor.insert("insert", "\n" + indent)
            return "break"
        except Exception:
            return None

    def _schedule_highlight(self, tab_id):
        self._update_line_numbers(tab_id)
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        job = tab.get("highlight_job")
        if job:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        tab["highlight_job"] = self.root.after(180, lambda tid=tab_id: self._highlight_now(tid))

    def _highlight_now(self, tab_id):
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        tab["highlight_job"] = None
        text = self._get_editor_text(tab_id)
        editor = tab["editor"]
        for tag in ("keyword", "string", "comment", "number", "builtin", "function"):
            editor.tag_remove(tag, "1.0", "end")
        patterns = [
            ("comment", r"#[^\n]*"),
            ("string", r"(?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")"),
            ("keyword", r"\b(?:and|as|assert|async|await|break|class|continue|def|del|elif|else|except|False|finally|for|from|global|if|import|in|is|lambda|None|nonlocal|not|or|pass|raise|return|True|try|while|with|yield)\b"),
            ("builtin", r"\b(?:print|len|range|str|int|float|list|dict|set|tuple|type|enumerate|zip|sum|min|max|open|input|super|isinstance|Exception|ValueError)\b"),
            ("number", r"\b\d+(?:\.\d+)?\b"),
            ("function", r"(?<=def )\w+"),
        ]
        for tag, pattern in patterns:
            for match in re.finditer(pattern, text):
                editor.tag_add(tag, f"1.0+{match.start()}c", f"1.0+{match.end()}c")
        self._update_line_numbers(tab_id)

    def _append_console(self, text, tag=None):
        self.console.configure(state="normal")
        self.console.insert("end", text, tag or ())
        self.console.see("end")
        self.console.configure(state="disabled")

    def clear_output(self):
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def _draw_status_dot(self, color):
        self.status_dot.delete("all")
        self.status_dot.create_oval(1, 1, 8, 8, fill=color, outline="")

    def _set_status(self, text, color=MUTED):
        self.status_label.configure(text=text, fg=color)
        self._draw_status_dot(color)

    def _schedule_autosave(self):
        if self._autosave_job:
            try:
                self.root.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
        self._autosave_job = self.root.after(450, self._save_session)

    def _save_session(self):
        self._autosave_job = None
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            pages = []
            for tab_id, tab in self.tabs.items():
                pages.append({
                    "content": self._get_editor_text(tab_id),
                    "file_path": tab["file_path"],
                    "title": tab["title"],
                    "dirty": tab["dirty"],
                })
            active_index = 0
            current = self._current_tab()
            if current:
                active_index = list(self.tabs).index(self.active_tab_id)
            data = {"version": 2, "active_index": active_index, "untitled_counter": self.untitled_counter, "tabs": pages}
            temp_path = SESSION_FILE.with_suffix(".tmp")
            temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            temp_path.replace(SESSION_FILE)
        except (OSError, ValueError, tk.TclError):
            # Session recovery is best-effort; normal editing should continue if the disk is unavailable.
            pass

    def _restore_session(self):
        data = None
        try:
            if SESSION_FILE.exists():
                data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        restored = False
        if isinstance(data, dict) and isinstance(data.get("tabs"), list):
            self.untitled_counter = max(1, int(data.get("untitled_counter", 1)))
            for item in data["tabs"]:
                if not isinstance(item, dict):
                    continue
                self._create_tab(
                    content=str(item.get("content", "")),
                    file_path=item.get("file_path"),
                    title=str(item.get("title") or "Untitled"),
                    mark_dirty=bool(item.get("dirty", False)),
                    select=False,
                )
                restored = True
            if restored:
                pages = list(self.tabs.values())
                active_index = data.get("active_index", 0)
                try:
                    active_index = max(0, min(int(active_index), len(pages) - 1))
                except (TypeError, ValueError):
                    active_index = 0
                page = pages[active_index]["page"]
                self.editor_notebook.select(page)
                self.active_tab_id = str(page)
        if not restored:
            self._create_tab(DEFAULT_CODE, title="Untitled 1", select=True)
        self._update_file_label()
        self._set_status("Session restored" if restored else "Ready", GREEN if restored else MUTED)

    def new_tab(self):
        self._create_tab("", select=True)
        self._set_status("New tab created", MUTED)
        self._schedule_autosave()

    def next_tab(self):
        tabs = self.editor_notebook.tabs()
        if len(tabs) > 1:
            current = self.editor_notebook.index("current")
            self.editor_notebook.select((current + 1) % len(tabs))
        return "break"

    def close_current_tab(self):
        tab_id = self.active_tab_id
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        name = tab["title"]
        if not messagebox.askyesno("Close Tab", f"Delete the tab '{name}' and its autosaved draft?"):
            return
        self.editor_notebook.forget(tab["page"])
        job = tab.get("highlight_job")
        if job:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        del self.tabs[tab_id]
        if not self.tabs:
            self._create_tab("", select=True)
        else:
            selected = self.editor_notebook.select()
            self.active_tab_id = selected if selected in self.tabs else next(iter(self.tabs))
            if selected not in self.tabs:
                self.editor_notebook.select(self.tabs[self.active_tab_id]["page"])
        self._update_file_label()
        self._schedule_autosave()
        self._set_status("Tab deleted", MUTED)

    def open_file(self):
        path = filedialog.askopenfilename(
            title="Open Python Script",
            filetypes=[("Python Files", "*.py"), ("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            content = Path(path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = Path(path).read_text(encoding="cp1252")
            except OSError as exc:
                messagebox.showerror("Open Failed", str(exc))
                return
        except OSError as exc:
            messagebox.showerror("Open Failed", str(exc))
            return
        self._create_tab(content, file_path=path, title=Path(path).name, select=True)
        self._set_status("File opened", GREEN)
        self._schedule_autosave()

    def save_file(self):
        tab = self._current_tab()
        if not tab:
            return False
        path = tab["file_path"]
        if not path:
            path = filedialog.asksaveasfilename(
                title="Save Python Script",
                defaultextension=".py",
                filetypes=[("Python Files", "*.py"), ("Text Files", "*.txt"), ("All Files", "*.*")],
            )
            if not path:
                return False
        try:
            Path(path).write_text(self._get_editor_text(), encoding="utf-8", newline="\n")
        except OSError as exc:
            messagebox.showerror("Save Failed", str(exc))
            return False
        tab["file_path"] = path
        tab["title"] = Path(path).name
        tab["dirty"] = False
        self._update_tab_label(self.active_tab_id)
        self._set_status("File saved", GREEN)
        self._schedule_autosave()
        return True

    def _is_tkinter_script(self, source):
        if re.search(r"\bfrom\s+tkinter\s+import\b", source):
            return True
        aliases = re.findall(r"\bimport\s+tkinter(?:\s+as\s+(\w+))?", source)
        if re.search(r"\bTk\s*\(", source):
            return True
        return any(re.search(rf"\b{re.escape(alias or 'tkinter')}\.Tk\s*\(", source)
                   for alias in aliases)

    def run_script(self):
        if self.process and self.process.poll() is None:
            return
        source = self._get_editor_text()
        if not source.strip():
            self._set_status("Nothing to run", MUTED)
            return
        if self._is_tkinter_script(source):
            self.preview_gui()
            return
        try:
            fd, script_path = tempfile.mkstemp(prefix="scriptlab_", suffix=".py", text=True)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(source)
        except OSError as exc:
            messagebox.showerror("Run Failed", str(exc))
            return

        self.side_notebook.select(0)
        self._append_console("\n> Running script...\n", "prompt")
        self._append_console(f"  Interpreter: {sys.executable}\n", "system")
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self._set_status("Running...", ACCENT)

        popen_options = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "cwd": str(Path(self._current_tab()["file_path"]).parent) if self._current_tab() and self._current_tab()["file_path"] else str(Path.home()),
        }
        if os.name == "nt":
            popen_options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.process = subprocess.Popen([sys.executable, "-u", script_path], **popen_options)
        except OSError as exc:
            self.process = None
            self.run_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self._set_status("Run failed", RED)
            self._append_console(f"Error: {exc}\n", "error")
            try:
                os.unlink(script_path)
            except OSError:
                pass
            return

        self.reader_thread = threading.Thread(target=self._read_process_output,
                                              args=(self.process, script_path), daemon=True)
        self.reader_thread.start()
        self._poll_process_queue()

    def _read_process_output(self, process, script_path):
        try:
            if process.stdout:
                for line in process.stdout:
                    self.output_queue.put(("line", line))
        except Exception as exc:
            self.output_queue.put(("line", f"[Could not read output: {exc}]\n"))
        finally:
            code = process.wait()
            self.output_queue.put(("done", (code, script_path)))

    def _poll_process_queue(self):
        finished = False
        try:
            while True:
                kind, payload = self.output_queue.get_nowait()
                if kind == "line":
                    self._append_console(payload)
                elif kind == "done":
                    code, script_path = payload
                    finished = True
                    try:
                        os.unlink(script_path)
                    except OSError:
                        pass
                    self.process = None
                    self.run_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
                    if code == 0:
                        self._append_console("\n✓ Script finished (exit code 0).\n", "success")
                        self._set_status("Run completed", GREEN)
                    else:
                        self._append_console(f"\n✕ Script finished (exit code {code}).\n", "error")
                        self._set_status("Script ended with an error", RED)
        except queue.Empty:
            pass
        if not finished and self.process is not None:
            self.poll_after_id = self.root.after(60, self._poll_process_queue)
        else:
            self.poll_after_id = None

    def _remove_preview_content(self):
        for child in self.preview_host.winfo_children():
            child.destroy()
        self.preview_root = None

    def clear_preview(self):
        self._remove_preview_content()
        tk.Label(self.preview_host, text="Your Tkinter app preview will appear here.",
                 bg="#f4f4f5", fg="#64748b", font=("Segoe UI", 10)).pack(expand=True)
        self._set_status("Preview cleared", MUTED)

    def preview_gui(self):
        source = self._get_editor_text()
        if not source.strip():
            self._set_status("Nothing to preview", MUTED)
            return
        if not self._is_tkinter_script(source):
            messagebox.showinfo(
                "Tkinter Preview",
                "No Tkinter application was detected. The embedded preview currently supports basic Tkinter windows."
            )
            return
        self.side_notebook.select(1)
        self._remove_preview_content()
        self._append_console("\n> Building embedded Tkinter preview...\n", "prompt")
        captured = io.StringIO()
        original_tk_class = tk.Tk
        host = self.preview_host

        class EmbeddedTk(tk.Frame):
            def __init__(self, *args, **kwargs):
                # Behave like tk.Tk, but parent the widgets inside ScriptLab's preview panel.
                for ignored in ("screenName", "baseName", "className", "useTk", "sync", "use"):
                    kwargs.pop(ignored, None)
                super().__init__(host, bg="#ffffff")
                self.pack(fill="both", expand=True)
                self._scriptlab_title = "Tkinter Preview"

            def title(self, value=None):
                if value is not None:
                    self._scriptlab_title = str(value)
                return self._scriptlab_title

            wm_title = title

            def geometry(self, value=None):
                if value:
                    match = re.match(r"\s*(\d+)x(\d+)", str(value))
                    if match:
                        self.configure(width=int(match.group(1)), height=int(match.group(2)))
                        self.pack_propagate(False)
                return ""

            def minsize(self, width=None, height=None):
                return None

            def maxsize(self, width=None, height=None):
                return None

            def resizable(self, width=None, height=None):
                return None

            def protocol(self, name=None, func=None):
                return None

            def iconbitmap(self, *args, **kwargs):
                return None

            def attributes(self, *args, **kwargs):
                return None

            def state(self, value=None):
                return "normal"

            def mainloop(self, n=0):
                # ScriptLab already owns the Tk event loop.
                return None

            def quit(self):
                return None

            def withdraw(self):
                self.pack_forget()

            def deiconify(self):
                self.pack(fill="both", expand=True)

            def wm_geometry(self, value=None):
                return self.geometry(value)

            def wm_minsize(self, width=None, height=None):
                return self.minsize(width, height)

            def wm_maxsize(self, width=None, height=None):
                return self.maxsize(width, height)

            def wm_resizable(self, width=None, height=None):
                return self.resizable(width, height)

            def wm_protocol(self, name=None, func=None):
                return self.protocol(name, func)

        try:
            tk.Tk = EmbeddedTk
            namespace = {
                "__name__": "__main__",
                "__file__": str(self._current_tab()["file_path"] or "<scriptlab-preview>"),
            }
            with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
                exec(compile(source, namespace["__file__"], "exec"), namespace, namespace)
            self.preview_root = next((child for child in host.winfo_children() if isinstance(child, EmbeddedTk)), None)
            self._append_console("✓ Tkinter preview rendered inside ScriptLab.\n", "success")
            if captured.getvalue():
                self._append_console(captured.getvalue())
            self._set_status("GUI preview ready", GREEN)
        except Exception:
            error_text = captured.getvalue()
            import traceback
            error_text += traceback.format_exc()
            self._append_console(error_text + "\n", "error")
            tk.Label(host, text="Preview failed — see the Console tab for details.",
                     bg="#f4f4f5", fg="#b42338", font=("Segoe UI", 10)).pack(expand=True)
            self._set_status("GUI preview failed", RED)
        finally:
            tk.Tk = original_tk_class

    def stop_script(self):
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self._append_console("\n! Stop requested.\n", "error")
                self._set_status("Stopping...", RED)
            except OSError as exc:
                self._append_console(f"Stop failed: {exc}\n", "error")

    def _on_close(self):
        self._save_session()
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = ScriptLab(root)
    root.mainloop()
