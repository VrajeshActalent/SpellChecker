import time
import tkinter as tk

import cv2
import ttkbootstrap as tb
from PIL import Image, ImageTk

from utils import on_battery_power


class IntroPlayer(tb.Frame):
    """
    Splash video player.
    """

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