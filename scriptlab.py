"""ScriptLab"""


from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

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

DEFAULT_CODE = '''print("Welcome to ScriptLab!")\n\nname = "World"\nfor i in range(3):\n    print(f"Hello, {name}! Run {i + 1}")\n'''


class ScriptLab:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ScriptLab — Python Studio")
        self.root.geometry("1180x780")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)

        self.tabs: dict[str, dict[str, object]] = {}
        self.untitled_counter = 1
        self.process: subprocess.Popen[str] | None = None
        self.reader_thread: threading.Thread | None = None
        self.output_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.running_temp_path: str | None = None
        self.poll_after_id: str | None = None

        self._configure_styles()
        self._build_ui()
        self._bind_shortcuts()
        self.new_tab(content=DEFAULT_CODE, select=True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 8))
        style.configure("Panel.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 9))
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                         borderwidth=0, focusthickness=0, padding=7,
                         font=("Segoe UI Semibold", 9))
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#48445f")])
        style.configure("Secondary.TButton", background=PANEL_2, foreground=FG,
                         borderwidth=0, focusthickness=0, padding=7,
                         font=("Segoe UI", 9))
        style.map("Secondary.TButton", background=[("active", "#2b354b")])
        style.configure("Stop.TButton", background="#482532", foreground="#ff9bab",
                         borderwidth=0, focusthickness=0, padding=7,
                         font=("Segoe UI Semibold", 9))
        style.map("Stop.TButton", background=[("active", "#633044"), ("disabled", PANEL_2)])
        style.configure("Editor.TNotebook", background=BG, borderwidth=0, tabmargins=(3, 7, 3, 0))
        style.configure("Editor.TNotebook.Tab", background=PANEL, foreground=MUTED,
                        padding=(12, 7), font=("Segoe UI", 9))
        style.map("Editor.TNotebook.Tab", background=[("selected", PANEL_2)],
                  foreground=[("selected", FG)])

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg=BG, padx=18, pady=14)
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
        tk.Label(title_box, text="PYTHON STUDIO  •  LOCAL WORKSPACE", bg=BG,
                 fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        toolbar = tk.Frame(header, bg=BG)
        toolbar.pack(side="right")
        self._button(toolbar, "＋ New Tab", self.new_tab).pack(side="left", padx=3)
        self._button(toolbar, "Open", self.open_file).pack(side="left", padx=3)
        self._button(toolbar, "Save", self.save_file).pack(side="left", padx=3)
        self._button(toolbar, "× Close Tab", self.close_current_tab).pack(side="left", padx=3)
        tk.Frame(toolbar, width=12, bg=BG).pack(side="left")
        self.run_button = ttk.Button(toolbar, text="▶ Run", style="Accent.TButton", command=self.run_script)
        self.run_button.pack(side="left", padx=3)
        self.stop_button = ttk.Button(toolbar, text="■ Stop", style="Stop.TButton",
                                      command=self.stop_script, state="disabled")
        self.stop_button.pack(side="left", padx=3)

        body = tk.PanedWindow(self.root, orient="vertical", bg=BG, sashwidth=5,
                              sashrelief="flat", bd=0, showhandle=False)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        editor_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        output_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        body.add(editor_panel, minsize=300, stretch="always")
        body.add(output_panel, minsize=150, height=220)

        editor_head = tk.Frame(editor_panel, bg=PANEL, padx=12, pady=9)
        editor_head.pack(fill="x")
        tk.Label(editor_head, text="CODE EDITOR", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 9)).pack(side="left")
        self.file_label = tk.Label(editor_head, text="PYTHON  •  UTF-8", bg=PANEL,
                                   fg=MUTED, font=("Segoe UI", 8))
        self.file_label.pack(side="right")
        ttk.Separator(editor_panel, orient="horizontal").pack(fill="x")

        self.editor_notebook = ttk.Notebook(editor_panel, style="Editor.TNotebook")
        self.editor_notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.editor_notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        output_head = tk.Frame(output_panel, bg=PANEL, padx=12, pady=8)
        output_head.pack(fill="x")
        tk.Label(output_head, text="OUTPUT", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 8)).pack(side="left")
        self.clear_button = ttk.Button(output_head, text="Clear", style="Secondary.TButton",
                                       command=self.clear_output)
        self.clear_button.pack(side="right")
        ttk.Separator(output_panel, orient="horizontal").pack(fill="x")

        self.console = tk.Text(output_panel, bg="#0d111a", fg="#cbd4e5",
                               insertbackground=FG, font=("Consolas", 9),
                               wrap="word", padx=12, pady=10, borderwidth=0,
                               highlightthickness=0, state="disabled")
        self.console.pack(fill="both", expand=True, padx=8, pady=8)
        self.console.tag_configure("success", foreground=GREEN)
        self.console.tag_configure("error", foreground=RED)
        self.console.tag_configure("prompt", foreground=ACCENT)
        self.console.tag_configure("system", foreground=MUTED)

        footer = tk.Frame(self.root, bg=BG, padx=16, pady=6)
        footer.pack(fill="x")
        self.status_dot = tk.Canvas(footer, width=10, height=10, bg=BG, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 7))
        self._draw_status_dot(MUTED)
        self.status_label = tk.Label(footer, text="Ready", bg=BG, fg=MUTED,
                                     font=("Segoe UI", 8))
        self.status_label.pack(side="left")
        tk.Label(footer, text="Run startet das Skript nur einmal; keine automatische GUI-Vorschau.",
                 bg=BG, fg="#68758d", font=("Segoe UI", 8)).pack(side="right")

    @staticmethod
    def _button(parent: tk.Widget, text: str, command) -> ttk.Button:
        return ttk.Button(parent, text=text, style="Secondary.TButton", command=command)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-n>", lambda _e: self.new_tab())
        self.root.bind("<Control-o>", lambda _e: self.open_file())
        self.root.bind("<Control-s>", lambda _e: self.save_file())
        self.root.bind("<Control-r>", lambda _e: self.run_script())
        self.root.bind("<Control-w>", lambda _e: self.close_current_tab())

    def _create_tab(self, content: str = "", file_path: str | None = None,
                    title: str | None = None, select: bool = True) -> str:
        page = tk.Frame(self.editor_notebook, bg=EDITOR_BG)
        editor = tk.Text(page, bg=EDITOR_BG, fg=FG, insertbackground=FG,
                         selectbackground="#303a52", font=("Consolas", 10),
                         undo=True, wrap="none", borderwidth=0, padx=12, pady=10,
                         highlightthickness=0, tabs=("4c",))
        scrollbar = ttk.Scrollbar(page, orient="vertical", command=editor.yview)
        editor.configure(yscrollcommand=scrollbar.set)
        editor.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        if content:
            editor.insert("1.0", content)
        editor.edit_modified(False)

        tab_id = str(page)
        display_title = title or (Path(file_path).name if file_path else f"Untitled {self.untitled_counter}")
        self.tabs[tab_id] = {"page": page, "editor": editor, "file_path": file_path,
                             "title": display_title, "dirty": False}
        self.editor_notebook.add(page, text=display_title)
        editor.bind("<<Modified>>", lambda _e, tid=tab_id: self._on_modified(tid))
        editor.bind("<KeyRelease>", lambda _e, tid=tab_id: self._schedule_highlight(tid))
        editor.bind("<Tab>", lambda _e: self._insert_spaces())
        if select:
            self.editor_notebook.select(page)
        self._highlight_now(tab_id)
        return tab_id

    def new_tab(self, content: str = "", title: str | None = None, select: bool = True) -> None:
        if title is None:
            title = f"Untitled {self.untitled_counter}"
            self.untitled_counter += 1
        self._create_tab(content=content, title=title, select=select)
        self._set_status("New tab created", MUTED)

    def _current_tab(self) -> dict[str, object] | None:
        try:
            page = self.editor_notebook.select()
            return self.tabs.get(str(page))
        except tk.TclError:
            return None

    def _current_tab_id(self) -> str | None:
        try:
            selected = self.editor_notebook.select()
            return str(selected) if selected else None
        except tk.TclError:
            return None

    def _get_editor_text(self) -> str:
        tab = self._current_tab()
        if not tab:
            return ""
        editor = tab["editor"]
        assert isinstance(editor, tk.Text)
        return editor.get("1.0", "end-1c")

    def _on_modified(self, tab_id: str) -> None:
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        editor = tab["editor"]
        assert isinstance(editor, tk.Text)
        if editor.edit_modified():
            tab["dirty"] = True
            editor.edit_modified(False)
            self._update_tab_label(tab_id)

    def _update_tab_label(self, tab_id: str) -> None:
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        title = str(tab.get("title", "Untitled"))
        if tab.get("dirty"):
            title += " *"
        try:
            self.editor_notebook.tab(tab["page"], text=title)
        except tk.TclError:
            pass
        if tab_id == self._current_tab_id():
            self.file_label.configure(text=Path(tab["file_path"]).name if tab.get("file_path") else "PYTHON  •  UTF-8")

    def _on_tab_changed(self, _event=None) -> None:
        tab_id = self._current_tab_id()
        if tab_id:
            self._update_tab_label(tab_id)

    def _insert_spaces(self) -> str:
        widget = self.root.focus_get()
        if isinstance(widget, tk.Text):
            widget.insert("insert", "    ")
            return "break"
        return ""

    def _schedule_highlight(self, tab_id: str) -> None:
        job = self.tabs.get(tab_id, {}).get("highlight_job")
        if job:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        try:
            self.tabs[tab_id]["highlight_job"] = self.root.after(
                180, lambda tid=tab_id: self._highlight_now(tid))
        except (KeyError, tk.TclError):
            pass

    def _highlight_now(self, tab_id: str) -> None:
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        editor = tab["editor"]
        assert isinstance(editor, tk.Text)
        patterns = {
            "keyword": r"\b(?:and|as|assert|async|await|break|class|continue|def|del|elif|else|except|False|finally|for|from|global|if|import|in|is|lambda|None|nonlocal|not|or|pass|raise|return|True|try|while|with|yield)\b",
            "builtin": r"\b(?:print|len|range|str|int|float|list|dict|set|tuple|type|enumerate|zip|sum|min|max|open|input|super|isinstance|Exception|ValueError)\b",
            "number": r"\b\d+(?:\.\d+)?\b",
            "comment": r"#[^\n]*",
            "string": r"(?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")",
        }
        colors = {"keyword": ACCENT_HOVER, "builtin": "#69b7e7", "number": "#e7b36a",
                  "comment": "#71809b", "string": GREEN}
        text = editor.get("1.0", "end-1c")
        for tag, pattern in patterns.items():
            editor.tag_remove(tag, "1.0", "end")
            for match in re.finditer(pattern, text):
                start = f"1.0+{match.start()}c"
                end = f"1.0+{match.end()}c"
                editor.tag_add(tag, start, end)
            editor.tag_configure(tag, foreground=colors[tag])

    def _append_console(self, text: str, tag: str | None = None) -> None:
        self.console.configure(state="normal")
        self.console.insert("end", text, tag or ())
        self.console.see("end")
        self.console.configure(state="disabled")

    def clear_output(self) -> None:
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def _draw_status_dot(self, color: str) -> None:
        self.status_dot.delete("all")
        self.status_dot.create_oval(1, 1, 9, 9, fill=color, outline=color)

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.status_label.configure(text=text)
        self._draw_status_dot(color)

    def open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open Python Script",
            filetypes=[("Python Files", "*.py"), ("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            file_path = Path(path)
            try:
                content = file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = file_path.read_text(encoding="cp1252")
            self._create_tab(content=content, file_path=str(file_path), title=file_path.name)
            self._set_status("File opened", GREEN)
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("Open Failed", str(exc), parent=self.root)

    def save_file(self) -> None:
        tab = self._current_tab()
        if not tab:
            return
        path = tab.get("file_path")
        if not path:
            path = filedialog.asksaveasfilename(
                title="Save Python Script", defaultextension=".py",
                filetypes=[("Python Files", "*.py"), ("All Files", "*.*")],
            )
            if not path:
                return
        editor = tab["editor"]
        assert isinstance(editor, tk.Text)
        try:
            Path(str(path)).write_text(editor.get("1.0", "end-1c"), encoding="utf-8", newline="\n")
            tab["file_path"] = str(path)
            tab["title"] = Path(str(path)).name
            tab["dirty"] = False
            self._update_tab_label(self._current_tab_id() or "")
            self._set_status("File saved", GREEN)
        except OSError as exc:
            messagebox.showerror("Save Failed", str(exc), parent=self.root)

    def close_current_tab(self) -> None:
        tab_id = self._current_tab_id()
        tab = self.tabs.get(tab_id or "")
        if not tab:
            return
        if tab.get("dirty"):
            name = str(tab.get("title", "Untitled"))
            if not messagebox.askyesno("Close Tab", f"Delete the tab '{name}' without saving changes?", parent=self.root):
                return
        page = tab["page"]
        try:
            self.editor_notebook.forget(page)
        except tk.TclError:
            pass
        self.tabs.pop(tab_id, None)
        if not self.tabs:
            self.new_tab()
        self._set_status("Tab closed", MUTED)

    # ------------------------------------------------------------------
    # FIX: Run startet nur den externen Interpreter-Prozess.
    # Es gibt hier absichtlich KEINEN Aufruf von preview_gui(source).
    # ------------------------------------------------------------------
    def run_script(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self._append_console("A script is already running. Stop it before starting another one.\n", "system")
            return

        source = self._get_editor_text()
        if not source.strip():
            self._append_console("Nothing to run.\n", "error")
            self._set_status("Nothing to run", MUTED)
            return

        script_path: str | None = None
        try:
            fd, script_path = tempfile.mkstemp(prefix="scriptlab_", suffix=".py")
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(source)
        except OSError as exc:
            if script_path:
                try:
                    os.unlink(script_path)
                except OSError:
                    pass
            messagebox.showerror("Run Failed", str(exc), parent=self.root)
            return

        self.running_temp_path = script_path
        self._append_console("\n> Running script...\n", "prompt")
        self._append_console(f"  Interpreter: {sys.executable}\n", "system")
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self._set_status("Running...", ACCENT)

        current_tab = self._current_tab()
        file_path = current_tab.get("file_path") if current_tab else None
        try:
            working_dir = str(Path(str(file_path)).resolve().parent) if file_path else str(Path.home())
            options: dict[str, object] = {
                "stdout": subprocess.PIPE,
                "stderr": subprocess.STDOUT,
                "stdin": subprocess.DEVNULL,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "bufsize": 1,
                "cwd": working_dir,
            }
            if os.name == "nt":
                options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

       
            if getattr(sys, "frozen", False):
                python_exe = shutil.which("python")
                py_launcher = shutil.which("py")
                if python_exe:
                    command = [python_exe, "-u", script_path]
                elif py_launcher:
                    command = [py_launcher, "-3", "-u", script_path]
                else:
                    self._append_console(
                        "Python 3 wurde nicht gefunden. Installiere Python 3, "
                        "damit Run in der EXE Skripte ausfuehren kann.\n",
                        "error",
                    )
                    self._finish_run(1, script_path)
                    return
            else:
                command = [sys.executable, "-u", script_path]
            self.process = subprocess.Popen(command, **options)  # type: ignore[arg-type]
        except OSError as exc:
            self._append_console(f"Run failed: {exc}\n", "error")
            self._finish_run(1, script_path)
            return

        self.reader_thread = threading.Thread(
            target=self._read_process_output,
            args=(self.process, script_path),
            daemon=True,
        )
        self.reader_thread.start()
        self._schedule_process_poll()

    def _read_process_output(self, process: subprocess.Popen[str], script_path: str) -> None:
        try:
            if process.stdout is not None:
                for line in process.stdout:
                    self.output_queue.put(("output", line))
            code = process.wait()
            self.output_queue.put(("done", (code, script_path)))
        except Exception as exc:  # defensive: reader thread must not crash silently
            self.output_queue.put(("error", (str(exc), script_path)))

    def _schedule_process_poll(self) -> None:
        if self.poll_after_id is None:
            self.poll_after_id = self.root.after(70, self._poll_process_queue)

    def _poll_process_queue(self) -> None:
        self.poll_after_id = None
        finished = False
        while True:
            try:
                kind, payload = self.output_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "output":
                self._append_console(str(payload))
            elif kind == "done":
                code, path = payload  # type: ignore[misc]
                self._finish_run(int(code), str(path))
                finished = True
            elif kind == "error":
                error_text, path = payload  # type: ignore[misc]
                self._append_console(f"Could not read output: {error_text}\n", "error")
                self._finish_run(1, str(path))
                finished = True
        if not finished and self.process is not None and self.process.poll() is None:
            self._schedule_process_poll()
        elif self.process is not None and self.process.poll() is not None:
            # In case the reader thread's final queue message arrives just after this poll.
            self._schedule_process_poll()

    def _finish_run(self, code: int, script_path: str | None) -> None:
        if script_path:
            try:
                os.unlink(script_path)
            except OSError:
                pass
        self.running_temp_path = None
        self.process = None
        self.run_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        if code == 0:
            self._append_console("\n✓ Script finished (exit code 0).\n", "success")
            self._set_status("Run completed", GREEN)
        else:
            self._append_console(f"\nScript ended with an error (exit code {code}).\n", "error")
            self._set_status("Script ended with an error", RED)

    def stop_script(self) -> None:
        if self.process is None or self.process.poll() is not None:
            return
        try:
            self.process.terminate()
            self._append_console("\n! Stop requested.\n", "system")
            self._set_status("Stopping...", RED)
        except OSError as exc:
            self._append_console(f"Stop failed: {exc}\n", "error")

    def _on_close(self) -> None:
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                pass
        if self.poll_after_id:
            try:
                self.root.after_cancel(self.poll_after_id)
            except tk.TclError:
                pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ScriptLab(root)
    root.mainloop()


if __name__ == "__main__":
    main()
