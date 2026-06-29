import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, LEFT, TOP, X
from ttkbootstrap.widgets.scrolled import ScrolledText
from PIL import Image, ImageTk

from intro_player import IntroPlayer
from spellcheck_engine import SpellcheckEngine
from utils import index_from_line_col

x= 9+25
y=9+81
class CommentSpellCheckerApp(tb.Window):
    def __init__(self):
        super().__init__(themename="darkly")

        # Hide immediately to avoid any window flash before splash
        self.withdraw()
        self.update_idletasks()

        self.title("SPELL CHECKER 1.0")

        # window icon (top-left)
        try:
            icon_path = Path(__file__).resolve().parent / "Logo.ico"
            self.iconbitmap(str(icon_path))
        except Exception as e:
            print("Icon not set:", e)

        # Core logic engine
        self.engine = SpellcheckEngine()

        # Splash window size
        self._splash_w = 1040
        self._splash_h = 640

        # Configure splash while hidden
        self.overrideredirect(True)
        self.geometry(self._center_geometry(self._splash_w, self._splash_h))

        # Show splash after configured
        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
        except Exception:
            pass

        # Start splash video
        video_path = str(Path(__file__).resolve().parent / "intro.mp4")
        self._intro = IntroPlayer(
            self,
            video_path=video_path,
            on_done=self._show_main_ui,
            window_size=(self._splash_w, self._splash_h),
        )
        self._intro.pack(fill="both", expand=True)

        # Main UI state
        self._main_built = False
        self._logo_photo = None
        self._placeholder_text = "Paste your code here..."
        self._placeholder_visible = False

        # folder/file mode state
        self._selected_folder: Path | None = None
        self._files: list[Path] = []
        self._file_results: dict[Path, list] = {}
        self._active_file: Path | None = None

        # UI state
        self._main_paned = None
        self._default_left_width_px = 300

        # current view results (active file)
        self.misspellings = []

        # keep reference to info icon image (avoid GC)
        self._about_icon_photo = None

        # help popup menu refs
        self._help_popup = None
        self._help_btn = None

        # NEW: user guide window ref (optional; prevents opening many copies)
        self._guide_win = None

    def _center_geometry(self, w: int, h: int) -> str:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        return f"{w}x{h}+{x}+{y}"

    def _show_main_ui(self):
        if self._intro is not None:
            self._intro.stop()
            self._intro.pack_forget()
            self._intro.destroy()
            self._intro = None

        # Switch to normal window
        self.overrideredirect(False)

        # Main app
        self.minsize(900, 550)
        self.geometry("1100x700")
        self.state("zoomed")
        self.update_idletasks()

        if not self._main_built:
            self._build_main_ui()
            self._main_built = True

        # Set initial left width (multiple attempts for Windows)
        self.after_idle(self._set_default_left_width)
        self.after(150, self._set_default_left_width)
        self.after(450, self._set_default_left_width)

    def _set_default_left_width(self):
        if not self._main_paned:
            return
        self.update_idletasks()
        try:
            self._main_paned.sashpos(0, self._default_left_width_px)
        except Exception:
            pass

    # -------------------------
    # Help -> About dialog
    # -------------------------
    def _show_about_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("About Code Comment Spell Checker Tool")
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)

        dlg.update_idletasks()
        w, h = 560, 280
        px = self.winfo_rootx()
        py = self.winfo_rooty()
        pw = self.winfo_width()
        ph = self.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        dlg.geometry(f"{w}x{h}+{x}+{y}")

        outer = tb.Frame(dlg, padding=16)
        outer.pack(fill="both", expand=True)

        content = tb.Frame(outer)
        content.pack(fill="both", expand=True)

        content.grid_columnconfigure(0, weight=0)
        content.grid_columnconfigure(1, weight=1)

        try:
            icon_path = Path(__file__).resolve().parent / "info.png"
            img = Image.open(icon_path).convert("RGBA")
            img = img.resize((72, 72), Image.LANCZOS)
            self._about_icon_photo = ImageTk.PhotoImage(img)
            icon_label = tb.Label(content, image=self._about_icon_photo)
        except Exception:
            icon_label = tb.Label(content, text="i", font=("Segoe UI", 32, "bold"))

        icon_label.grid(row=0, column=0, sticky="n", padx=(0, 14), pady=(4, 0))

        about_text = (
            "Code Comment Spell Checker Tool\n"
            "Version 1.0\n"
            "Developed with Python 3.7\n\n"
            "© 2026 Code Comment Spell Checker Tool\n"
            "All rights reserved.\n"
            "Contact: svrajesh@actalentservices.com"
        )
        text_label = tb.Label(content, text=about_text, justify="left", anchor="nw")
        text_label.grid(row=0, column=1, sticky="nw")

        btn_row = tb.Frame(outer)
        btn_row.pack(fill="x", pady=(18, 0))

        def _close():
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        style = tb.Style()
        style.configure("AboutOk.TButton", foreground="#ffffff")

        ok_btn = tb.Button(
            btn_row,
            text="OK",
            bootstyle="primary",
            style="AboutOk.TButton",
            command=_close,
            width=10,
        )
        ok_btn.pack(side="right")

        dlg.bind("<Return>", lambda e: _close())
        dlg.bind("<Escape>", lambda e: _close())

    # -------------------------
    # Help -> How this tool works (READ-ONLY)
    # -------------------------
    def _show_user_guide(self):
        # If already open, just bring to front
        if self._guide_win is not None and self._guide_win.winfo_exists():
            self._guide_win.deiconify()
            self._guide_win.lift()
            self._guide_win.focus_force()
            return

        win = tk.Toplevel(self)
        self._guide_win = win
        win.title("How this tool works")
        win.transient(self)
        win.resizable(True, True)

        # size + center on parent
        win.update_idletasks()
        w, h = 760, 520
        px = self.winfo_rootx()
        py = self.winfo_rooty()
        pw = self.winfo_width()
        ph = self.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        win.geometry(f"{w}x{h}+{x}+{y}")

        outer = tb.Frame(win, padding=12)
        outer.pack(fill="both", expand=True)

        title = tb.Label(
            outer,
            text="Code Comment Spell Checker Tool – How this tool works",
            font=("Segoe UI", 14, "bold"),
        )
        title.pack(anchor="w", pady=(0, 8))

        # ScrolledText (read-only)
        st = ScrolledText(
            master=outer,
            autohide=True,
            padding=10,
            wrap="word",
            font=("Segoe UI", 10),
        )
        st.pack(fill="both", expand=True)

        text = st.text
        text.configure(state="normal")

        guide = (
            "Overview\n"
            "----------\n"
            "This tool scans source code comments and highlights words that are likely misspelled.\n\n"
            "What files are checked?\n"
            "------------------------\n"
            "• Folder mode: Scans files with extensions (.c, .cpp, .h)\n"
            "• Single-text mode: Scans whatever is pasted in the editor.\n\n"
            "What does it check?\n"
            "---------------------\n"
            "• Only comments are checked:\n"
            "  - Single-line comments: // ...\n"
            "  - Block comments: /* ... */\n"
            "• Code outside comments is NOT spell-checked.\n\n"
            "What is skipped (to reduce false positives)?\n"
            "----------------------------------------------\n"
            "Words are ignored if they are:\n"
            "• 2 characters or shorter\n"
            "• Contain '_' (often identifiers/macros)\n"
            "• ALL CAPS (often macros)\n"
            "• Contain any digits\n"
            "• MixedCase (contain both lower and upper case)\n"
            "• Immediately followed by '(' (often function names)\n\n"
            "How to use\n"
            "------------\n"
            "1) Click 'Choose Folder' to load C/C++ files.\n"
            "2) Select a file from the left list.\n"
            "3) Click 'Spell Check' to scan.\n"
            "4) Misspellings are underlined in the editor and listed in the bottom panel.\n\n"
            "Fixing / Ignoring\n"
            "-------------------\n"
            "• Right-click a red-underlined word in the editor to see suggestions.\n"
            "• You can also right-click a line in the bottom misspelling list.\n"
            "  - Ignore (this occurrence): removes underline for that occurrence.\n"
            "  - Ignore All: ignores that word for the rest of this session.\n\n"
            "Notes / Limitations\n"
            "---------------------\n"
            "• Spell checking uses a dictionary-based approach; some technical terms may be flagged.\n"
            "• 'Ignore All' is session-based (it resets when you restart the tool).\n"
        )

        text.insert("1.0", guide)

        # Make it truly read-only
        text.configure(state="disabled")

        btn_row = tb.Frame(outer)
        btn_row.pack(fill="x", pady=(10, 0))

        def _close():
            win.destroy()

        close_btn = tb.Button(btn_row, text="Close", bootstyle="secondary", command=_close, width=10)
        close_btn.pack(side="right")

        win.bind("<Escape>", lambda e: _close())

        def _on_destroy(event=None):
            self._guide_win = None

        win.bind("<Destroy>", _on_destroy)

    # -------------------------
    # Help popup (dark)
    # -------------------------
    def _show_help_popup(self, event=None):
        if self._help_popup is None:
            return
        try:
            x = self._help_btn.winfo_rootx()
            y = self._help_btn.winfo_rooty() + self._help_btn.winfo_height()
            self._help_popup.tk_popup(x, y)
        finally:
            try:
                self._help_popup.grab_release()
            except Exception:
                pass

    def _build_main_ui(self):
        style = self.style
        BORDER_GREEN = "#93C01F"
        style.configure("GreenBorder.TFrame", background=BORDER_GREEN)

        # Remove native menubar (removes the white strip above the app)
        self.config(menu="")

        # ------------------------------------------------------------------
        # small top-left "Help" row ABOVE the logo/top bar
        # ------------------------------------------------------------------
        help_strip_bg = "#1e1e1e"  # black strip
        help_strip = tk.Frame(self, bg=help_strip_bg, height=26)
        help_strip.pack(side=TOP, fill=X)
        help_strip.pack_propagate(False)

        # Dark dropdown menu
        self._help_popup = tk.Menu(
            self,
            tearoff=False,
            bg="#1e1e1e",
            fg="#ffffff",
            activebackground="#2d2d2d",
            activeforeground="#ffffff",
        )
        # UPDATED: add "How this tool works" ABOVE About
        self._help_popup.add_command(label="How this tool works", command=self._show_user_guide)
        self._help_popup.add_separator()
        self._help_popup.add_command(label="About", command=self._show_about_dialog)

        # "Help" label/button on the strip (top-left)
        self._help_btn = tk.Label(
            help_strip,
            text="Help",
            bg=help_strip_bg,
            fg="#ffffff",
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self._help_btn.pack(side="left", padx=6)
        self._help_btn.bind("<Button-1>", self._show_help_popup)

        # ----- Top bar (UNCHANGED styling) -----
        top = tb.Frame(self, padding=(10, 8))
        top.pack(side=TOP, fill=X)

        top_bg = "#3a3a3a"
        text_fg = "#e9ecef"

        style.configure("Topbar.TFrame", background=top_bg)
        style.configure("Topbar.TLabel", background=top_bg, foreground=text_fg)
        top.configure(style="Topbar.TFrame")

        # Logo
        logo_path = Path(__file__).resolve().parent / "actalent_logo.jpg"
        logo_img = Image.open(logo_path).convert("RGBA")

        r, g, b, a = logo_img.getpixel((0, 0))
        logo_bg = f"#{r:02x}{g:02x}{b:02x}"
        style.configure("LogoPanel.TFrame", background=logo_bg)
        style.configure("LogoPanel.TLabel", background=logo_bg)

        target_h = 65
        w0, h0 = logo_img.size
        target_w = int(w0 * (target_h / h0))
        logo_img = logo_img.resize((target_w, target_h), Image.LANCZOS)
        self._logo_photo = ImageTk.PhotoImage(logo_img)

        top.grid_columnconfigure(0, weight=0)
        top.grid_columnconfigure(1, weight=1)
        top.grid_columnconfigure(2, weight=0)

        logo_panel = tb.Frame(top, style="LogoPanel.TFrame", padding=(6, 2))
        logo_panel.grid(row=0, column=0, sticky="w", padx=(0, 12))
        tb.Label(logo_panel, image=self._logo_photo, style="LogoPanel.TLabel").pack(side=LEFT)

        style.configure(
            "Title.TLabel",
            background=top_bg,
            foreground=text_fg,
            font=("Segoe UI", 18, "bold"),
        )
        tb.Label(top, text="CODE COMMENT SPELL CHECKER TOOL", style="Title.TLabel").grid(row=0, column=1)

        tb.Button(top, text="Spell Check", bootstyle="primary", command=self.run_spellcheck).grid(
            row=0, column=2, sticky="e"
        )

        # ----- Main area -----
        self._main_paned = tb.Panedwindow(self, orient=tk.HORIZONTAL)
        self._main_paned.pack(fill=BOTH, expand=True, padx=10, pady=(0, 10))

        # LEFT
        files_border = tb.Frame(self._main_paned, style="GreenBorder.TFrame")
        files_frame = tb.Frame(files_border, padding=2)
        files_frame.pack(fill=BOTH, expand=True)

        tb.Button(files_frame, text="Choose Folder", bootstyle="secondary", command=self.choose_folder).pack(
            fill=X, pady=(0, 8)
        )

        self.files_list = tk.Listbox(files_frame, exportselection=False, activestyle="dotbox")
        self.files_list.pack(fill=BOTH, expand=True)
        self.files_list.bind("<<ListboxSelect>>", self.on_file_selected)
        self.files_list.configure(highlightthickness=2)

        # RIGHT
        right_container = tb.Frame(self._main_paned)
        paned = tb.Panedwindow(right_container, orient=tk.VERTICAL)
        paned.pack(fill=BOTH, expand=True)

        self._main_paned.add(files_border, weight=1)
        self._main_paned.add(right_container, weight=4)

        # Upper (Editor)
        editor_border = tb.Frame(paned, style="GreenBorder.TFrame")
        paned.add(editor_border, weight=3)

        editor_frame = tb.Frame(editor_border, padding=2)
        editor_frame.pack(fill=BOTH, expand=True)

        editor_container = tb.Frame(editor_frame)
        editor_container.pack(fill=BOTH, expand=True)

        self.text = ScrolledText(
            master=editor_container,
            autohide=True,
            padding=6,
            wrap="none",
            font=("Consolas", 11),
            undo=True,
        )
        self.text.pack(fill=BOTH, expand=True)

        self.editor = self.text.text

        placeholder_fg = "#9aa0a6"
        self.editor.tag_configure("placeholder", foreground=placeholder_fg)

        def _show_placeholder():
            if self.editor.get("1.0", "end-1c").strip():
                return
            self._placeholder_visible = True
            self.editor.insert("1.0", self._placeholder_text, ("placeholder",))
            self.editor.mark_set("insert", "1.0")
            self.editor.tag_add("placeholder", "1.0", f"1.{len(self._placeholder_text)}")

        def _clear_placeholder():
            if not self._placeholder_visible:
                return
            if self.editor.get("1.0", "end-1c") == self._placeholder_text:
                self.editor.delete("1.0", "end")
            self.editor.tag_remove("placeholder", "1.0", "end")
            self._placeholder_visible = False

        self._clear_placeholder = _clear_placeholder
        self._show_placeholder = _show_placeholder

        self.editor.bind("<FocusIn>", lambda e: _clear_placeholder())
        self.editor.bind(
            "<FocusOut>",
            lambda e: _show_placeholder() if not self.editor.get("1.0", "end-1c").strip() else None,
        )
        self.editor.bind("<<Paste>>", lambda e: self.after_idle(_clear_placeholder))
        self.editor.bind("<KeyPress>", lambda e: _clear_placeholder())

        _show_placeholder()

        # Ln/Col overlay
        self.cursor_var = tk.StringVar(value="Ln 1, Col 0")
        self.cursor_label = tb.Label(editor_container, textvariable=self.cursor_var)
        self.cursor_label.configure(background="#d0d0d0", foreground="#000000", padding=(6, 2))
        self.cursor_label.place(relx=1.0, rely=1.0, anchor="se", x=-22, y=-3)

        # Lower (Summary)
        summary_border = tb.Frame(paned, style="GreenBorder.TFrame")
        paned.add(summary_border, weight=1)

        summary_frame = tb.Frame(summary_border, padding=2)
        summary_frame.pack(fill=BOTH, expand=True)

        self.summary = ScrolledText(
            master=summary_frame,
            autohide=True,
            padding=6,
            height=10,
            wrap="none",
            font=("Consolas", 10),
        )
        self.summary.pack(fill=BOTH, expand=True)

        self.summary_text = self.summary.text
        self.summary_text.configure(state="disabled")

        for t in (self.editor, self.summary_text):
            t.configure(
                bd=0,
                relief="flat",
                highlightthickness=2,
                highlightbackground=BORDER_GREEN,
                highlightcolor=BORDER_GREEN,
            )

        self.editor.tag_configure("misspelled", underline=True, foreground="#ff5c5c")
        self.editor.tag_configure("active_misspelled", background="#6c5b00", foreground="#ffffff")
        self.summary_text.tag_configure("summary_active_line", background="#2b5d87", foreground="#ffffff")

        self.menu = tk.Menu(self, tearoff=False)
        self.summary_menu = tk.Menu(self, tearoff=False)

        self.editor.bind("<Button-3>", self.on_right_click)
        self.editor.bind("<Button-2>", self.on_right_click)
        self.editor.bind("<Control-Button-1>", self.on_right_click)

        self.summary_text.bind("<Button-3>", self.on_summary_right_click)
        self.summary_text.bind("<Button-2>", self.on_summary_right_click)
        self.summary_text.bind("<Control-Button-1>", self.on_summary_right_click)

        self.editor.bind("<ButtonRelease-1>", self.update_line_col_from_insert)
        self.editor.bind("<KeyRelease>", self.update_line_col_from_insert, add="+")

        self.misspellings = []
        self.summary_text.bind("<Button-1>", self.on_summary_click)
        self.summary_text.bind("<Double-Button-1>", self.on_summary_double_click)

    # -------------------------
    # Folder + files (unchanged)
    # -------------------------
    def choose_folder(self):
        folder = filedialog.askdirectory(title="Choose Folder")
        if not folder:
            return

        self._selected_folder = Path(folder)
        exts = {".c", ".cpp", ".h"}

        self._files = [p for p in sorted(self._selected_folder.rglob("*")) if p.is_file() and p.suffix.lower() in exts]
        self._file_results.clear()
        self._active_file = None

        self.files_list.delete(0, "end")
        for p in self._files:
            rel = str(p.relative_to(self._selected_folder))
            self.files_list.insert("end", rel)

        if not self._files:
            messagebox.showinfo("No files found", "No .c, .cpp or .h files were found in the selected folder.")
            self.clear_summary()
            self._show_placeholder()
            return

        self.files_list.selection_clear(0, "end")
        self.files_list.selection_set(0)
        self.files_list.activate(0)
        self._set_active_file(self._files[0])

    def on_file_selected(self, event=None):
        if not self._files:
            return
        sel = self.files_list.curselection()
        if not sel:
            return
        self._set_active_file(self._files[int(sel[0])])

    def _set_active_file(self, path: Path):
        self._active_file = path
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            messagebox.showerror("Read error", f"Could not read file:\n{path}\n\n{e}")
            return

        self._clear_placeholder()
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", content)
        self._placeholder_visible = False

        if path in self._file_results:
            self._render_results_for_file(path)
        else:
            self.editor.tag_remove("misspelled", "1.0", "end")
            self.editor.tag_remove("active_misspelled", "1.0", "end")
            self.clear_summary()
            self.append_summary(f"Selected file: {path.name}\n")
            self.append_summary("Click 'Spell Check' to scan this folder.\n")

        self.update_line_col_from_insert()

    def run_spellcheck(self):
        if self._files:
            self._file_results.clear()
            for p in self._files:
                try:
                    code = p.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    self._file_results[p] = []
                    continue
                self._file_results[p] = self.engine.scan_text(code)

            if self._active_file is None:
                self._active_file = self._files[0]
            self._render_results_for_file(self._active_file)
            return

        code = "" if getattr(self, "_placeholder_visible", False) else self.editor.get("1.0", "end-1c")
        self.misspellings = self.engine.scan_text(code)
        self._render_results_in_editor(code, self.misspellings)

    def _render_results_for_file(self, path: Path):
        code = self.editor.get("1.0", "end-1c")
        self.misspellings = self._file_results.get(path, [])
        self._render_results_in_editor(code, self.misspellings, header_path=path)

    def _tk_index_from_offset(self, offset: int) -> str:
        return self.editor.index(f"1.0+{offset}c")

    def _render_results_in_editor(self, code: str, misspellings, header_path: Path | None = None):
        self.editor.tag_remove("misspelled", "1.0", "end")
        self.editor.tag_remove("active_misspelled", "1.0", "end")
        self.clear_summary()
        self.summary_text.tag_remove("summary_active_line", "1.0", "end")

        if header_path is not None:
            self.append_summary(f"File: {header_path.name}\n")
            self.append_summary(f"Path: {header_path}\n\n")

        if not misspellings:
            self.append_summary("No misspellings found in comments.\n")
            return

        for item in misspellings:
            start_idx = self._tk_index_from_offset(item.start_off)
            end_idx = self._tk_index_from_offset(item.end_off)
            self.editor.tag_add("misspelled", start_idx, end_idx)

            line_s, col_s = start_idx.split(".")
            self.append_summary(f'Line: {int(line_s)}, Col: {int(col_s)}  :: "{item.word}" misspelled\n')

        self.append_summary(f"\nTotal Misspellings: {len(misspellings)}\n")
        self.append_summary("Tip: Right-click an underlined word for suggestions.\n")
        self.append_summary("Tip: Click a line to highlight it; double-click to jump.\n")

        self.update_line_col_from_insert()

    def _misspelled_range_at_index(self, idx: str):
        next_rng = self.editor.tag_nextrange("misspelled", idx)
        if next_rng:
            start, end = next_rng
            if self.editor.compare(idx, ">=", start) and self.editor.compare(idx, "<", end):
                return start, end

        prev_rng = self.editor.tag_prevrange("misspelled", idx)
        if prev_rng:
            start, end = prev_rng
            if self.editor.compare(idx, ">=", start) and self.editor.compare(idx, "<", end):
                return start, end

        return None

    def on_right_click(self, event):
        self.editor.focus_set()
        self.menu.delete(0, "end")
        self.editor.tag_remove("active_misspelled", "1.0", "end")

        click_idx = self.editor.index(f"@{event.x},{event.y}")
        rng = self._misspelled_range_at_index(click_idx)
        if not rng:
            return

        start, end = rng
        word = self.editor.get(start, end)

        self.editor.tag_add("active_misspelled", start, end)
        self._populate_ignore_menu(self.menu, word, start_idx=start, end_idx=end)

        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _parse_summary_line_for_word(self, line_text: str) -> str | None:
        m = re.search(r'::\s*"([^"]+)"\s+misspelled', line_text)
        if not m:
            return None
        return m.group(1)

    def on_summary_right_click(self, event):
        idx = self.summary_text.index(f"@{event.x},{event.y}")
        line_no = idx.split(".")[0]
        line_start = f"{line_no}.0"
        line_end = f"{line_no}.end"
        line_text = self.summary_text.get(line_start, line_end)

        word = self._parse_summary_line_for_word(line_text)
        if not word:
            return

        self.summary_menu.delete(0, "end")

        def _ignore_one():
            for item in self.misspellings:
                if item.word.lower() == word.lower():
                    s = self._tk_index_from_offset(item.start_off)
                    e = self._tk_index_from_offset(item.end_off)
                    self.ignore_occurrence(s, e)
                    return

        def _ignore_all():
            self.add_to_dictionary(word)

        self.summary_menu.add_command(label="Ignore (this occurrence)", command=_ignore_one)
        self.summary_menu.add_command(label="Ignore All", command=_ignore_all)

        try:
            self.summary_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.summary_menu.grab_release()

    def _populate_ignore_menu(self, menu: tk.Menu, word: str, *, start_idx: str, end_idx: str):
        suggestions = list(self.engine.spell.candidates(word))
        suggestions = sorted(suggestions, key=lambda w: (w.lower() != word.lower(), len(w), w.lower()))

        if suggestions:
            for sug in suggestions[:10]:
                menu.add_command(
                    label=sug,
                    command=lambda s=sug, a=start_idx, b=end_idx: self.replace_word(a, b, s),
                )
        else:
            menu.add_command(label="(no suggestions)", state="disabled")

        menu.add_separator()
        menu.add_command(label="Ignore (this occurrence)", command=lambda: self.ignore_occurrence(start_idx, end_idx))
        menu.add_command(label="Ignore All", command=lambda w=word: self.add_to_dictionary(w))

    def replace_word(self, start_idx, end_idx, new_word: str):
        self.editor.delete(start_idx, end_idx)
        self.editor.insert(start_idx, new_word)
        self.run_spellcheck()

    def ignore_occurrence(self, start_idx, end_idx):
        self.editor.tag_remove("misspelled", start_idx, end_idx)
        self.editor.tag_remove("active_misspelled", start_idx, end_idx)

    def add_to_dictionary(self, word: str):
        self.engine.ignore_all(word)
        self.run_spellcheck()

    def on_summary_click(self, event):
        idx = self.summary_text.index(f"@{event.x},{event.y}")
        line_no = idx.split(".")[0]
        line_start = f"{line_no}.0"
        line_end = f"{line_no}.end"

        line_text = self.summary_text.get(line_start, line_end)
        if not re.search(r"Line:\s*\d+,\s*Col:\s*\d+", line_text):
            self.summary_text.tag_remove("summary_active_line", "1.0", "end")
            return

        self.summary_text.tag_remove("summary_active_line", "1.0", "end")
        self.summary_text.tag_add("summary_active_line", line_start, f"{line_end}+1c")

    def on_summary_double_click(self, event):
        self.on_summary_click(event)

        idx = self.summary_text.index(f"@{event.x},{event.y}")
        line_start = f"{idx.split('.')[0]}.0"
        line_end = f"{idx.split('.')[0]}.end"
        text = self.summary_text.get(line_start, line_end)

        m = re.search(r"Line:\s*(\d+),\s*Col:\s*(\d+)", text)
        if not m:
            return

        line = int(m.group(1))
        col = int(m.group(2))
        editor_idx = index_from_line_col(line, col)

        self.editor.see(editor_idx)
        self.editor.mark_set("insert", editor_idx)
        self.editor.focus_set()

        self.update_line_col_from_insert()

        start = self.editor.index(f"{editor_idx} wordstart")
        end = self.editor.index(f"{editor_idx} wordend")
        self.editor.tag_remove("active_misspelled", "1.0", "end")
        self.editor.tag_add("active_misspelled", start, end)

    def update_line_col_from_insert(self, event=None):
        idx = self.editor.index("insert")
        line_s, col_s = idx.split(".")
        self.cursor_var.set(f"Ln {int(line_s)}, Col {int(col_s)}")

    def clear_summary(self):
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.configure(state="disabled")

    def append_summary(self, text: str):
        self.summary_text.configure(state="normal")
        self.summary_text.insert("end", text)
        self.summary_text.configure(state="disabled")