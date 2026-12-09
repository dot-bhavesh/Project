import os
import shutil
import subprocess
from pathlib import Path

VIEWERS = [
    ("zathura", lambda pdf, page: ["zathura", f"--page={page}", str(pdf)]),
    ("evince", lambda pdf, page: ["evince", f"--page-index={page}", str(pdf)]),
    ("okular", lambda pdf, page: ["okular", "-p", str(page), str(pdf)]),
    ("atril", lambda pdf, page: ["atril", f"--page-index={page}", str(pdf)]),
    ("mupdf", lambda pdf, page: ["mupdf", str(pdf), str(page)]),
    ("xdg-open", lambda pdf, page: ["xdg-open", str(pdf)]),
]


def open_pdf_page(pdf_path: str | Path, page_num: int = 1) -> tuple[bool, str]:
    pdf = Path(pdf_path).expanduser().resolve()
    if not pdf.exists():
        return False, f"PDF not found: {pdf}"
    page = max(1, int(page_num or 1))
    env = os.environ.copy()
    has_display = bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))
    if not has_display:
        return False, "No graphical display server (DISPLAY/WAYLAND_DISPLAY) detected."

    for binary, build_cmd in VIEWERS:
        if shutil.which(binary):
            cmd = build_cmd(pdf, page)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True, f"Launched {binary} (PID {proc.pid}) on '{pdf.name}' at page {page}."
            except Exception as exc:
                continue
    return False, "No supported PDF viewer found (install zathura, evince, okular, or xdg-utils)."

