"""
main.py - Launch the JIRA Ticket Analyzer v2 GUI.

Run:
    python main.py        (needs original_pyc/ and src/ on sys.path, see build.ps1 / run_dev.ps1)

v2 swaps the AnalyzerApp class inside the original gui_app module; gui_app.run()
looks the class up by name at call time, so logging, .env loading and DPI setup
all stay exactly as in v1.
"""
import gui_app
from analyzer_app_v2 import AnalyzerAppV2

gui_app.AnalyzerApp = AnalyzerAppV2

if __name__ == "__main__":
    gui_app.run()
