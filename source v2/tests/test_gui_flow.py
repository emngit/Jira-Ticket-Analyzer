"""
End-to-end GUI flow test (real Tk window + real output_writer, network mocked).

Run from the "source v2" folder:
  uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_gui_flow.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE / "src"), str(HERE / "original_pyc")]

import docx  # noqa: E402
import openpyxl  # noqa: E402

for k in ("JIRA_BASE_URL", "JIRA_API_TOKEN", "ICA_API_KEY", "ICA_CHAT_COMPLETION_URL"):
    os.environ[k] = "x"

import gui_app  # noqa: E402
import ica_client  # noqa: E402
import jira_client  # noqa: E402
import monday_board_reader  # noqa: E402
from analyzer_app_v2 import AnalyzerAppV2  # noqa: E402

work = Path(tempfile.mkdtemp())
(work / "exe").mkdir()
d = docx.Document()
d.add_paragraph("compliance prompt")
d.save(work / "exe" / gui_app.__dict__.get("_COMPLIANCE", "Contract IQ Verbiage Compliance Analyzer Prompt.docx"))
gui_app._exe_dir = lambda: work / "exe"
gui_app.messagebox.showwarning = gui_app.messagebox.showerror = lambda *a, **k: None

wb = openpyxl.Workbook()
ws = wb.active
for i, k in enumerate(["Issue key", "T-1", "T-2", "T-3"]):
    ws.cell(row=i + 1, column=1, value=k)
wb.save(work / "in.xlsx")

ANALYSIS = ("| Ticket ID | Issue Category | Problem Description | Email Content | Sentiment Level | Sender | Recipient |\n"
            "|---|---|---|---|---|---|---|\n| {k} | cat | desc | content | neutral | a | b |\n")
COMPLIANCE_TWO_ROWS = ("| Sender | Sender Email | Compliance Result | Matched Verbiage | Reason |\n|---|---|---|---|---|\n"
                       "| Bob | b@x.com | Pass | v1 | email dated 2026-11-03 10:00:00 |\n"
                       "| Bob | b@x.com | Pass | v2 | email dated 2026-11-16 10:00:00 |\n")

state = {"click_pause": False, "t2_fail": True, "fetch_log": [], "app": None, "pause_checked": False, "comp_fail": {"T-3": True}}


def fake_fetch(key):
    state["fetch_log"].append(key)
    app = state["app"]
    if key == "T-1" and not state["pause_checked"]:
        state["click_pause"] = True            # ask the main thread to click PAUSE ...
        while state["click_pause"]:            # ... and wait until it did (T-1 is in flight)
            time.sleep(0.02)
    if key == "T-2" and state["t2_fail"]:
        return "", "HTTP 503 temporarily unavailable"
    return f"conversation for {key}", None


def fake_analyze(key, conv, custom_prompt=None, model_override=None):
    return ANALYSIS.format(k=key), None


def fake_compliance(key, conv, prompt, model_override=None):
    if state["comp_fail"].get(key):
        return "", "ICA compliance HTTP 500"
    return COMPLIANCE_TWO_ROWS, None


jira_client.fetch_conversation = fake_fetch
ica_client.analyze_conversation = fake_analyze
ica_client.compliance_check = fake_compliance
monday_board_reader.run_monday_integration = lambda out_dir: {"total_items": 0, "draft_files": []}

app = AnalyzerAppV2()
state["app"] = app
app.withdraw()
app._input_path.set(str(work / "in.xlsx"))
app._output_dir.set(str(work / "out"))


def pump(until, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if state["click_pause"]:
            app._toggle_pause()                # the user's click, on the Tk main thread
            state["click_pause"] = False
        if until():
            return True
        time.sleep(0.02)
    raise AssertionError("timeout")


def btn(b):
    return str(b["state"])


# -- initial UI
assert btn(app._btn_pause) == "disabled" and btn(app._btn_retry) == "disabled"

# -- run 1 (T-1 pauses itself via the mock, T-2 JIRA fails, T-3 compliance fails)
app._start()
pump(lambda: btn(app._btn_pause) == "normal")
assert app._running
pump(lambda: app._paused_active.is_set())          # worker really parked before T-2
assert state["fetch_log"] == ["T-1"], state["fetch_log"]
assert app._btn_pause["text"].endswith("RESUME")
pump(lambda: "Paused" in app._status_msg.get())
time.sleep(0.5)
app.update()
assert state["fetch_log"] == ["T-1"], "worker must not progress while paused"
state["pause_checked"] = True
app._toggle_pause()                                  # RESUME
assert app._btn_pause["text"].endswith("PAUSE")
pump(lambda: not app._worker_active() and app._btn_start["state"] == "normal", timeout=60)
assert state["fetch_log"] == ["T-1", "T-2", "T-3"], state["fetch_log"]
print("PASS pause/resume")

assert app._status == {"T-1": "OK", "T-2": "JIRA_ERROR", "T-3": "COMPLIANCE_ERROR"}, app._status
assert (app._done, app._errors) == (1, 2), (app._done, app._errors)
pump(lambda: btn(app._btn_retry) == "normal")
print("PASS retry button enabled after failures, statuses:", app._status)

run_dir = Path(app._run_dir)
xlsx = next(run_dir.glob("Compliance_Consolidated_Report-*.xlsx"))
ids = [c.value for c in openpyxl.load_workbook(xlsx).active["A"][1:]]
assert ids == ["T-1"], ids          # T-1 had two compliance rows -> exactly one after dedupe
reason = [c.value for c in openpyxl.load_workbook(xlsx).active["H"][1:]][0]
assert "2026-11-16" in reason, reason
print("PASS dedupe: T-1 appears once, newest row kept")

# -- retry: both failures fixed (and a refreshed token in .env is picked up without restarting)
(work / "exe" / ".env").write_text("ICA_API_KEY=refreshed-key\n", encoding="utf-8")
state["t2_fail"] = False
state["comp_fail"]["T-3"] = False
state["fetch_log"].clear()
app._retry()
assert app._running and btn(app._btn_start) == "disabled" and btn(app._btn_retry) == "disabled"
assert os.environ["ICA_API_KEY"] == "refreshed-key", "RETRY must re-read .env"
pump(lambda: not app._worker_active() and app._btn_start["state"] == "normal", timeout=60)
assert state["fetch_log"] == ["T-2", "T-3"], state["fetch_log"]          # only the failed ones
assert app._status == {"T-1": "OK", "T-2": "OK", "T-3": "OK"}, app._status
assert Path(app._run_dir) == run_dir
assert btn(app._btn_retry) == "disabled" or not app._failed_keys()
xlsx = next(run_dir.glob("Compliance_Consolidated_Report-*.xlsx"))
ids = [c.value for c in openpyxl.load_workbook(xlsx).active["A"][1:]]
assert sorted(ids) == ["T-1", "T-2", "T-3"], ids                           # merged, still no duplicates
print("PASS retry re-ran only failed tickets into the same folder; reports merged:", ids)

# -- stop while paused must not hang
state["fetch_log"].clear()
state["pause_checked"] = False   # T-1 pauses itself again
app._start()
pump(lambda: app._paused_active.is_set())
app._stop()
pump(lambda: not app._worker_active() and app._btn_start["state"] == "normal", timeout=30)
assert "STOP" not in app._btn_pause["text"] and btn(app._btn_pause) == "disabled"
print("PASS stop while paused ends the run")

app.destroy()
print("ALL GUI FLOW TESTS PASSED")
