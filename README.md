# JIRA Ticket Analyzer v2

Desktop (Tkinter) tool that pulls JIRA ticket conversations, analyses them with ICA, runs the
Contract IQ verbiage compliance check, and writes per-ticket and consolidated reports.

v2 changes on top of v1:

- **No duplicate tickets** in the consolidated Compliance reports / email summary
  (`src/report_dedupe.py`): one row per Ticket ID, newest email wins, Failed/Partial is never hidden.
- **Pause / Resume** between tickets.
- **Retry Failed** re-runs only failed tickets into the same run folder.
- `.env` is re-read on Start / Retry, so a refreshed token needs no restart.

## Layout

| Path | Purpose |
|---|---|
| `src/main.py` | Launcher |
| `src/analyzer_app_v2.py` | `AnalyzerAppV2` (subclass of the v1 `AnalyzerApp`): worker, pause, retry, dedupe hook |
| `src/report_dedupe.py` | Duplicate-ticket logic |
| `tests/` | `test_v2.py` (dedupe), `test_gui_flow.py` (real Tk window, network mocked), `shot.py` (layout screenshot) |
| `build.ps1` | PyInstaller build (Python 3.11) |
| `README_v2.txt` | End-user setup guide |
| `.env.example` | Configuration template - copy to `.env` |

## Not in this repository

This is a public repository, so the following are intentionally not committed:
`.env` and logs, the Contract IQ prompt `.docx`, built executables, and `original_pyc/`
(the unchanged v1 modules `gui_app`, `jira_client`, `ica_client`, `input_reader`,
`output_writer`, `monday_board_reader`, `email_summary`, kept as Python 3.11 bytecode).

To build or run the tests, recover `original_pyc/` from your v1 `JIRATicketAnalyzer.exe`
(e.g. with `pyinstxtractor` under Python 3.11 - the modules are in `PYZ.pyz_extracted/`) and place the
seven `.pyc` files in `original_pyc/`. Put the prompt `.docx` next to the built exe.

Recommended `.gitignore` entries for local work: `.env`, `*.log`, `build/`, `dist/`, `__pycache__/`,
`original_pyc/`, `src_raw/`, `extracted/`, `*.docx`, `*.xlsx`, `*.exe`.

```powershell
# tests
uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_v2.py
uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_gui_flow.py
# build
powershell -ExecutionPolicy Bypass -File .\build.ps1
```
