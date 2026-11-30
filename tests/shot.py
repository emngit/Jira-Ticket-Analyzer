"""Render the v2 window and save a screenshot (visual layout check).
uv run --python 3.11 --with pillow --with openpyxl --with python-docx --with python-dotenv --with requests tests/shot.py <out.png> [failed]
"""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE / "src"), str(HERE / "original_pyc")]
for k in ("JIRA_BASE_URL", "JIRA_API_TOKEN", "ICA_API_KEY", "ICA_CHAT_COMPLETION_URL"):
    os.environ[k] = "x"

import gui_app  # noqa: E402
from PIL import ImageGrab  # noqa: E402
from analyzer_app_v2 import AnalyzerAppV2  # noqa: E402

gui_app._enable_dpi_awareness()
app = AnalyzerAppV2()
app.geometry("+40+40")
if "failed" in sys.argv:
    app._ctx = {"x": 1}
    app._status = {"HDACOGL3-73229": "ICA_ERROR"}
    app._build_ticket_rows(["HDACOGL3-73229"])
    app._update_row("HDACOGL3-73229", "ICA_ERROR", "HTTP 401 demo")
end = time.time() + 1.5
while time.time() < end:
    app.update()
    time.sleep(0.02)
x, y, w, h = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True).save(sys.argv[1])
print("saved", sys.argv[1], w, h)
app.destroy()
