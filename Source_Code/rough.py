import re
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, LEFT, TOP, X
from ttkbootstrap.widgets.scrolled import ScrolledText
from spellchecker import SpellChecker

import cv2
from PIL import Image, ImageTk

WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_']*")


def on_battery_power() -> bool:
    """Return True if running on battery (Windows). Safe fallback = False."""
    try:
        import ctypes

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_ubyte),
                ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_uint),
                ("BatteryFullLifeTime", ctypes.c_uint),
            ]

        sps = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            return sps.ACLineStatus == 0
    except Exception:
        pass
    return False


def index_from_line_col(line: int, col: int) -> str:
    return f"{line}.{col}"


def should_skip_token(token: str, *, next_char: str | None) -> bool:
    if len(token) <= 2:
        return True
    if "_" in token:
        return True
    if token.isupper():
        return True
    if any(ch.isdigit() for ch in token):
        return True
    if any(ch.islower() for ch in token) and any(ch.isupper() for ch in token):
        return True
    if next_char == "(":
        return True
    return False


class IntroPlayer(tb.Frame):
    def __init__(
        self,
        master,
        *,
        video_path: str,
        on_done,
        bg="black",
        window_size=(1040, 640),
    ):
        super().__init__(master)
        self.configure(style="Intro.TFrame")
        self._style = tb.Style()
        self._style.configure("Intro.TFrame", background=bg)

        self.video_path = video_path
        self.on_done = on_done

        self._cap = cv2.VideoCapture(self.video_path)
        if not self._cap.isOpened():
            raise FileNotFoundError(f"Cannot open intro video: {self.video_path}")

        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self._fps = float(fps) if fps and fps > 1 else 25.0

        self._on_battery = on_battery_power()
        if self._on_battery:
            self._fps = min(self._fps, 20.0)

        self._frame_period = 1.0 / self._fps

        self._label = tk.Label(self, bg=bg)
        self._label.pack(fill="both", expand=True)

        self._photo = None
        self._after_id = None
        self._stopped = False

        self._win_w, self._win_h = window_size

        self._t0 = None
        self._frame_index = 0
        self._max_skip = 18 if self._on_battery else 10
        self._hold_last_ms = 1000

        try:
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass

        self.winfo_toplevel().bind("<Escape>", self._skip)
        self.after(0, self._start)

    def _skip(self, event=None):
        self.stop()
        self.on_done()

    def stop(self):
        self._stopped = True
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        try:
            self._cap.release()
        except Exception:
            pass

    @staticmethod
    def _fit_with_letterbox(frame, target_w: int, target_h: int, *, bg_rgb=(0, 0, 0)):
        fh, fw = frame.shape[0], frame.shape[1]
        if fw <= 0 or fh <= 0:
            return frame

        scale = min(target_w / fw, target_h / fh)
        new_w = max(1, int(fw * scale))
        new_h = max(1, int(fh * scale))

        interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
        resized = cv2.resize(frame, (new_w, new_h), interpolation=interp)

        top = (target_h - new_h) // 2
        bottom = target_h - new_h - top
        left = (target_w - new_w) // 2
        right = target_w - new_w - left

        canvas = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=bg_rgb)
        return canvas

    def _start(self):
        if self._stopped:
            return
        self._t0 = time.perf_counter()
        self._frame_index = 0
        self._tick()

    def _read_one_frame(self):
        ok, frame = self._cap.read()
        if not ok:
            return None
        return frame

    def _tick(self):
        if self._stopped:
            return

        now = time.perf_counter()
        elapsed = now - self._t0
        desired_index = int(elapsed / self._frame_period)
        skips = min(max(desired_index - self._frame_index, 0), self._max_skip)

        frame = None
        for _ in range(skips + 1):
            frame = self._read_one_frame()
            if frame is None:
                self.stop()
                self._after_id = self.after(self._hold_last_ms, self.on_done)
                return
            self._frame_index += 1

        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        framed = self._fit_with_letterbox(frame, self._win_w, self._win_h, bg_rgb=(0, 0, 0))

        self._photo = ImageTk.PhotoImage(Image.fromarray(framed))
        self._label.configure(image=self._photo)

        next_time = self._t0 + (self._frame_index + 1) * self._frame_period
        delay_s = max(0.001, next_time - time.perf_counter())
        self._after_id = self.after(int(delay_s * 1000), self._tick)


class CommentSpellCheckerApp(tb.Window):
    def __init__(self):
        super().__init__(themename="darkly")

        self.withdraw()
        self.update_idletasks()

        self.title("SPELL CHECKER 1.0")

        try:
            icon_path = Path(__file__).resolve().parent / "Logo.ico"
            self.iconbitmap(str(icon_path))
        except Exception as e:
            print("Icon not set:", e)

        self.spell = SpellChecker()

        self._splash_w = 1040
        self._splash_h = 640

        self.overrideredirect(True)
        self.geometry(self._center_geometry(self._splash_w, self._splash_h))

        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
        except Exception:
            pass

        video_path = str(Path(__file__).resolve().parent / "intro.mp4")
        self._intro = IntroPlayer(
            self,
            video_path=video_path,
            on_done=self._show_main_ui,
            window_size=(self._splash_w, self._splash_h),
        )
        self._intro.pack(fill="both", expand=True)

        self._main_built = False
        self._logo_photo = None
        self._placeholder_text = "Paste your code here..."
        self._placeholder_visible = False

        self._selected_folder: Path | None = None
        self._files: list[Path] = []
        self._file_results: dict[Path, list[dict]] = {}
        self._active_file: Path | None = None

        self._ignored_words: set[str] = set()

        self._main_paned = None

        # CHANGE: default left width bigger (to match your 2nd image)
        self._default_left_width_px = 300  # was 240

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

        self.overrideredirect(False)

        self.minsize(900, 550)
        self.geometry("1100x700")
        self.state("zoomed")
        self.update_idletasks()

        if not self._main_built:
            self._build_main_ui()
            self._main_built = True

        # IMPORTANT: on Windows, sashpos sometimes needs multiple attempts after layout settles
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

    def _build_main_ui(self):
        style = self.style
        BORDER_GREEN = "#93C01F"
        style.configure("GreenBorder.TFrame", background=BORDER_GREEN)

        # ----- Top bar -----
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
        tb.Label(top, text="SPELL CHECKER", style="Title.TLabel").grid(row=0, column=1)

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

        self.cursor_var = tk.StringVar(value="Ln 1, Col 0")
        self.cursor_label = tb.Label(editor_container, textvariable=self.cursor_var)
        self.cursor_label.configure(
            background="#d0d0d0",
            foreground="#000000",
            padding=(6, 2),
        )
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
    # Folder + files
    # -------------------------
    def choose_folder(self):
        folder = filedialog.askdirectory(title="Choose Folder")
        if not folder:
            return

        self._selected_folder = Path(folder)
        exts = {".c", ".cpp", ".h"}

        files = []
        for p in sorted(self._selected_folder.rglob("*")):
            if p.is_file() and p.suffix.lower() in exts:
                files.append(p)

        self._files = files
        self._file_results.clear()
        self._active_file = None

        self.files_list.delete(0, "end")
        for p in self._files:
            rel = str(p.relative_to(self._selected_folder))
            self.files_list.insert("end", rel)

        if not self._files:
            messagebox.showinfo("No files found", "No .c, .cpp or .h files were found in the selected folder.")
            self.clear_summary()
            if hasattr(self, "_show_placeholder"):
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
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._files):
            return
        self._set_active_file(self._files[idx])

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

        print(f"[ACTIVE FILE] {path}")
        self.update_line_col_from_insert()

    # -------------------------
    # Comment extraction
    # -------------------------
    def extract_comment_ranges(self, s: str):
        ranges = []
        i = 0
        n = len(s)
        while i < n:
            if i + 1 < n and s[i : i + 2] == "//":
                start = i
                j = s.find("\n", i)
                end = n if j == -1 else j
                ranges.append((start, end))
                i = end
                continue
            if i + 1 < n and s[i : i + 2] == "/*":
                start = i
                j = s.find("*/", i + 2)
                end = n if j == -1 else j + 2
                ranges.append((start, end))
                i = end
                continue
            i += 1
        return ranges

    # -------------------------
    # Spellcheck
    # -------------------------
    def _spellcheck_text(self, code: str) -> list[dict]:
        results = []
        for (c_start, c_end) in self.extract_comment_ranges(code):
            comment_text = code[c_start:c_end]
            for m in WORD_RE.finditer(comment_text):
                token = m.group(0)
                next_char = comment_text[m.end()] if m.end() < len(comment_text) else None
                if should_skip_token(token, next_char=next_char):
                    continue

                word = token.strip("'")
                if not word:
                    continue

                if word.lower() in self._ignored_words:
                    continue

                if word.lower() in self.spell:
                    continue

                start_off = c_start + m.start()
                end_off = c_start + m.end()
                results.append({"word": word, "start_off": start_off, "end_off": end_off})
        return results

    def run_spellcheck(self):
        if self._files:
            self._file_results.clear()

            for p in self._files:
                try:
                    code = p.read_text(encoding="utf-8", errors="replace")
                except Exception as e:
                    print(f"[READ ERROR] {p}: {e}")
                    self._file_results[p] = []
                    continue

                self._file_results[p] = self._spellcheck_text(code)

            if self._active_file is None:
                self._active_file = self._files[0]
            self._render_results_for_file(self._active_file)
            return

        if getattr(self, "_placeholder_visible", False):
            code = ""
        else:
            code = self.editor.get("1.0", "end-1c")

        self.misspellings = self._spellcheck_text(code)
        self._render_results_in_editor(code, self.misspellings)

    def _render_results_for_file(self, path: Path):
        if self._active_file != path:
            self._set_active_file(path)
            return

        code = self.editor.get("1.0", "end-1c")
        self.misspellings = self._file_results.get(path, [])
        self._render_results_in_editor(code, self.misspellings, header_path=path)

    def _tk_index_from_offset(self, offset: int) -> str:
        return self.editor.index(f"1.0+{offset}c")

    def _render_results_in_editor(self, code: str, misspellings: list[dict], header_path: Path | None = None):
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
            start_idx = self._tk_index_from_offset(item["start_off"])
            end_idx = self._tk_index_from_offset(item["end_off"])
            self.editor.tag_add("misspelled", start_idx, end_idx)

            line_s, col_s = start_idx.split(".")
            self.append_summary(f'Line: {int(line_s)}, Col: {int(col_s)}  :: "{item["word"]}" misspelled\n')

        self.append_summary(f"\nTotal Misspellings: {len(misspellings)}\n")
        self.append_summary("Tip: Right-click an underlined word for suggestions.\n")
        self.append_summary("Tip: Click a line to highlight it; double-click to jump.\n")

        self.update_line_col_from_insert()

    # -------------------------
    # Right click (editor + summary)
    # -------------------------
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
            if not self.misspellings:
                return
            for item in self.misspellings:
                if item.get("word", "").lower() == word.lower():
                    s = self._tk_index_from_offset(item["start_off"])
                    e = self._tk_index_from_offset(item["end_off"])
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
        suggestions = list(self.spell.candidates(word))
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
        self._ignored_words.add(word.lower())
        self.run_spellcheck()

    # -------------------------
    # Summary click / jump
    # -------------------------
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

    # -------------------------
    # Cursor label update
    # -------------------------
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


if __name__ == "__main__":
    app = CommentSpellCheckerApp()
    app.mainloop()