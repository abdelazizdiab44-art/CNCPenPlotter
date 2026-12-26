"""
Bridge between The Outliers GUI, MATLAB, and Python image processing.
Generates [X, Y, PenDown] matrices, syncs matrix_output.json, and can open
MATLAB to inspect the matrix and coordinates in the Workspace.
"""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


class MatlabBridge:
    """Manages generating [X, Y, PenDown] matrix and syncing it with MATLAB."""

    BED_W_MM = 210.0
    BED_H_MM = 297.0

    def __init__(
        self,
        project_root: Path | None = None,
        matlab_exe: str = "matlab",
        prefer_matlab_for_images: bool = False,
        open_matlab_for_image_matrix: bool = True,
    ):
        self.project_root = project_root or Path(__file__).resolve().parent
        self.script_dir = self.project_root / "matlab"
        self.matlab_exe = matlab_exe
        self.prefer_matlab_for_images = prefer_matlab_for_images
        self.open_matlab_for_image_matrix = open_matlab_for_image_matrix
        self.last_matrix_json: Path | None = None

    def generate_matrix_and_wait(
        self,
        mode: str,
        text: str = "",
        image_path: str = "",
        font_size: float = 18.0,
        font_style: str = "Standard",
        timeout_sec: int = 90,
    ) -> tuple[bool, list[tuple[float, float, bool]], str]:
        """Generates the path matrix, syncs with MATLAB first, then returns points."""
        if mode == "image" and not self.prefer_matlab_for_images:
            ok, pts, msg = self._generate_image_path_python(image_path)
            if not ok:
                return False, [], msg
            if self.open_matlab_for_image_matrix:
                synced_ok, synced_pts, ml_msg = self._sync_image_matrix_through_matlab(
                    pts,
                    source_label=Path(image_path).name,
                    timeout_sec=min(timeout_sec, 60),
                )
                if synced_ok and synced_pts:
                    return True, synced_pts, f"{msg} | {ml_msg}"
                return True, pts, f"{msg} (تنبيه MATLAB: {ml_msg})"
            return True, pts, msg

        ok, pts, msg = self._generate_via_matlab(
            mode=mode,
            text=text,
            image_path=image_path,
            font_size=font_size,
            font_style=font_style,
            timeout_sec=timeout_sec,
        )
        if ok:
            return ok, pts, msg

        if mode == "image":
            fb_ok, fb_pts, fb_msg = self._generate_image_path_python(image_path)
            if fb_ok:
                if self.open_matlab_for_image_matrix:
                    synced_ok, synced_pts, ml_msg = self._sync_image_matrix_through_matlab(
                        fb_pts,
                        source_label=Path(image_path).name,
                        timeout_sec=min(timeout_sec, 60),
                    )
                    if synced_ok and synced_pts:
                        return True, synced_pts, f"{msg} — تم التحويل لـ Python: {fb_msg} | {ml_msg}"
                return True, fb_pts, f"{msg} — تم التحويل لـ Python: {fb_msg}"
        return False, [], msg

    def send_matrix_to_matlab(
        self,
        points: list[tuple[float, float, bool]],
        source_label: str = "gui_matrix",
    ) -> tuple[bool, str]:
        """Writes matrix_output.json and opens MATLAB with penbot_path_matrix loaded."""
        synced_ok, _, msg = self._sync_image_matrix_through_matlab(
            points,
            source_label=source_label,
            timeout_sec=60,
        )
        return synced_ok, msg

    def _sync_image_matrix_through_matlab(
        self,
        points: list[tuple[float, float, bool]],
        source_label: str = "gui_matrix",
        timeout_sec: int = 60,
    ) -> tuple[bool, list[tuple[float, float, bool]], str]:
        """Writes matrix_output.json, opens MATLAB to load penbot_path_matrix, and waits for ack."""
        if not points:
            return False, [], "لا توجد نقاط لإرسالها إلى MATLAB."

        tmp_dir = Path(tempfile.mkdtemp(prefix="penbot_ml_sync_"))
        out_json = tmp_dir / "matrix_output.json"
        ready_flag = tmp_dir / "matlab_ready.flag"
        matrix_rows = [[float(x), float(y), 1 if p else 0] for (x, y, p) in points]

        out_payload = {
            "status": "ok",
            "source": source_label,
            "rows": len(matrix_rows),
            "cols": 3,
            "matrix": matrix_rows,
        }
        out_json.write_text(json.dumps(out_payload, ensure_ascii=False), encoding="utf-8")
        self.last_matrix_json = out_json

        out_str = str(out_json).replace("\\", "/")
        flag_str = str(ready_flag).replace("\\", "/")
        safe_label = source_label.replace("'", "''")
        matlab_cmd = (
            f"raw = jsondecode(fileread('{out_str}')); "
            f"penbot_path_matrix = raw.matrix; "
            f"assignin('base', 'penbot_path_matrix', penbot_path_matrix); "
            f"clc; fprintf('Loaded penbot_path_matrix (%dx%d) from %s\\n', "
            f"size(penbot_path_matrix,1), size(penbot_path_matrix,2), '{safe_label}'); "
            f"disp(penbot_path_matrix(1:min(end,25),:)); "
            f"fid = fopen('{flag_str}', 'w'); "
            f"if fid > 0, fprintf(fid, 'ready'); fclose(fid); end"
        )

        try:
            subprocess.Popen([self.matlab_exe, "-r", matlab_cmd])
        except FileNotFoundError:
            return False, points, "لم يتم العثور على matlab في PATH."
        except Exception as exc:
            return False, points, f"تعذر فتح MATLAB لإرسال المصفوفة: {exc}"

        start_time = time.monotonic()
        while not ready_flag.exists():
            if time.monotonic() - start_time > timeout_sec:
                return (
                    False,
                    points,
                    "انتهت مهلة انتظار تأكيد MATLAB (سيُستخدم ملف المصفوفة المحلي).",
                )
            time.sleep(0.35)

        time.sleep(0.2)
        try:
            data = json.loads(out_json.read_text(encoding="utf-8"))
            raw_matrix = data.get("matrix", [])
            parsed: list[tuple[float, float, bool]] = []
            for row in raw_matrix:
                if isinstance(row, (list, tuple)) and len(row) >= 3:
                    parsed.append(
                        (float(row[0]), float(row[1]), bool(int(round(float(row[2])))))
                    )
            if parsed:
                return True, parsed, f"تم تحميل المصفوفة ({len(parsed)} صف) في MATLAB وإرسالها للـ GUI."
        except Exception:
            pass

        return True, points, f"تم تأكيد MATLAB للمصفوفة ({len(points)} صف)."

    def _generate_via_matlab(
        self,
        mode: str,
        text: str,
        image_path: str,
        font_size: float,
        font_style: str,
        timeout_sec: int,
    ) -> tuple[bool, list[tuple[float, float, bool]], str]:
        self.script_dir.mkdir(parents=True, exist_ok=True)
        m_file = self.script_dir / "penbot_plan_path.m"
        if not m_file.exists():
            return False, [], f"ملف MATLAB غير موجود: {m_file}"

        tmp_dir = Path(tempfile.mkdtemp(prefix="penbot_ml_"))
        in_json = tmp_dir / "input.json"
        out_json = tmp_dir / "matrix_output.json"

        payload = {
            "mode": mode,
            "text": text,
            "image_path": image_path,
            "font_size": float(font_size),
            "font_style": str(font_style),
        }
        in_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        in_str = str(in_json).replace("\\", "/")
        out_str = str(out_json).replace("\\", "/")
        ml_dir = str(self.script_dir).replace("\\", "/")

        matlab_cmd = (
            f"addpath('{ml_dir}'); "
            f"penbot_plan_path('{in_str}', '{out_str}');"
        )

        try:
            subprocess.Popen([self.matlab_exe, "-r", matlab_cmd])
        except FileNotFoundError:
            return (
                False,
                [],
                "لم يتم العثور على matlab في PATH. أضف مجلد bin الخاص بـ MATLAB إلى متغيرات البيئة.",
            )
        except Exception as exc:
            return False, [], f"تعذر فتح MATLAB: {exc}"

        start_time = time.monotonic()
        while not out_json.exists():
            if time.monotonic() - start_time > timeout_sec:
                return False, [], "انتهت مهلة انتظار توليد الماتريكس من MATLAB."
            time.sleep(0.35)

        time.sleep(0.25)
        self.last_matrix_json = out_json

        try:
            data = json.loads(out_json.read_text(encoding="utf-8"))
            raw_matrix = data.get("matrix", [])
            parsed: list[tuple[float, float, bool]] = []
            for row in raw_matrix:
                if isinstance(row, (list, tuple)) and len(row) >= 3:
                    parsed.append((float(row[0]), float(row[1]), bool(int(round(float(row[2]))))))
            if not parsed:
                return False, [], "المصفوفة المتولدة من MATLAB فارغة."
            return True, parsed, f"تم توليد مصفوفة مسار ({len(parsed)} نقطة) في MATLAB وجاري التنفيذ."
        except Exception as exc:
            return False, [], f"تعذر قراءة مصفوفة MATLAB: {exc}"

    def _generate_image_path_python(
        self, image_path: str
    ) -> tuple[bool, list[tuple[float, float, bool]], str]:
        """Extracts structured segments & smoothed loops from an image using Pillow + NumPy."""
        img_file = Path(image_path)
        if not img_file.exists():
            return False, [], f"ملف الصورة غير موجود: {image_path}"

        try:
            im = Image.open(img_file).convert("L")
            w_orig, h_orig = im.size
            aspect = w_orig / max(1, h_orig)

            grid_w = 180
            grid_h = max(40, int(round(grid_w / aspect)))
            im_small = im.resize((grid_w, grid_h), Image.Resampling.BILINEAR)

            arr_gray = np.asarray(im_small, dtype=np.float32)
            darkness = (arr_gray.max() - arr_gray) / max(1e-6, float(arr_gray.max() - arr_gray.min()))

            edges = im_small.filter(ImageFilter.FIND_EDGES)
            arr_edge = np.asarray(edges, dtype=np.float32)
            if arr_edge.max() > arr_edge.min():
                arr_edge = (arr_edge - arr_edge.min()) / (arr_edge.max() - arr_edge.min())

            score = 0.55 * darkness + 0.45 * arr_edge
            thr = float(np.percentile(score, 85))
            mask = score >= thr

            mask[:3, :] = False
            mask[-3:, :] = False
            mask[:, :3] = False
            mask[:, -3:] = False

            max_box_w = 175.0
            max_box_h = 225.0
            if (max_box_w / max_box_h) > aspect:
                target_h = max_box_h
                target_w = target_h * aspect
            else:
                target_w = max_box_w
                target_h = target_w / aspect

            offset_x = (self.BED_W_MM - target_w) * 0.5
            offset_y = 35.0 + (235.0 - target_h) * 0.5

            points: list[tuple[float, float, bool]] = []

            segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
            for r in range(grid_h):
                c = 0
                while c < grid_w:
                    if mask[r, c]:
                        c0 = c
                        while c < grid_w and mask[r, c]:
                            c += 1
                        c1 = c - 1
                        if (c1 - c0) >= 10:
                            x0 = offset_x + (c0 / max(1, grid_w - 1)) * target_w
                            x1 = offset_x + (c1 / max(1, grid_w - 1)) * target_w
                            y = offset_y + (r / max(1, grid_h - 1)) * target_h
                            segments.append(((x0, y), (x1, y)))
                    else:
                        c += 1

            for c in range(grid_w):
                r = 0
                while r < grid_h:
                    if mask[r, c]:
                        r0 = r
                        while r < grid_h and mask[r, c]:
                            r += 1
                        r1 = r - 1
                        if (r1 - r0) >= 10:
                            x = offset_x + (c / max(1, grid_w - 1)) * target_w
                            y0 = offset_y + (r0 / max(1, grid_h - 1)) * target_h
                            y1 = offset_y + (r1 / max(1, grid_h - 1)) * target_h
                            segments.append(((x, y0), (x, y1)))
                    else:
                        r += 1

            ys, xs = np.where(mask)
            if len(segments) < 12 and len(xs) >= 30:
                cx = float(np.mean(xs))
                cy = float(np.mean(ys))
                angles = np.arctan2(ys - cy, xs - cx)
                order = np.argsort(angles)
                xs_o = xs[order]
                ys_o = ys[order]
                step = max(1, len(xs_o) // 120)
                xs_s = xs_o[::step]
                ys_s = ys_o[::step]
                for i in range(len(xs_s)):
                    x_mm = offset_x + (float(xs_s[i]) / max(1, grid_w - 1)) * target_w
                    y_mm = offset_y + (float(ys_s[i]) / max(1, grid_h - 1)) * target_h
                    points.append((round(x_mm, 2), round(y_mm, 2), i > 0))
                if points:
                    points.append((points[0][0], points[0][1], True))
            else:
                for (x0, y0), (x1, y1) in segments[:220]:
                    points.append((round(x0, 2), round(y0, 2), False))
                    points.append((round(x1, 2), round(y1, 2), True))

            if not points:
                return False, [], "لم يتم العثور على خطوط واضحة في الصورة."

            return (
                True,
                points,
                f"تم توليد مسار الصورة ({len(points)} نقطة) في Python.",
            )
        except Exception as exc:
            return False, [], f"تعذر معالجة الصورة في Python: {exc}"