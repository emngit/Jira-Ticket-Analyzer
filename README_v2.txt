JIRA Ticket Analyzer v2 - Setup Guide
=====================================

WHAT'S NEW IN v2
- No duplicate tickets: each Ticket ID now appears once in the consolidated Compliance
  report (.xlsx / .docx) and the email summary. If ICA returned several rows for one
  ticket, the row for the most recent email is kept. A Failed / Partial row is never
  hidden by a later Pass row. (The per-ticket *_Compliance.docx files are unchanged.)
- PAUSE / RESUME button: pauses before the next ticket starts. The ticket currently being
  processed is allowed to finish first (a request that is already sent to JIRA or ICA
  cannot be cancelled). Click RESUME to continue, or STOP to end the run.
- RETRY FAILED button: appears enabled when a run ends with failed tickets
  (JIRA error, ICA error or compliance error). It re-runs ONLY those tickets, saves into the
  SAME run folder, then rebuilds the consolidated reports. It can be used more than once.
- A compliance error is now shown as an error (v1 wrongly showed it as OK), so it can be retried.


SETUP (first time, about 5 minutes)
1. Put these files together in ONE folder (for example C:\JiraAnalyzer):
       JIRATicketAnalyzer_v2.exe
       Contract IQ Verbiage Compliance Analyzer Prompt.docx    <- must stay next to the .exe
       .env.example
2. Rename ".env.example" to ".env".
   (File Explorer: View > Show > File name extensions, then rename.  If Windows hides the
    leading dot, use PowerShell:  Rename-Item .env.example .env )
3. Open ".env" in Notepad and replace the placeholder values:

       JIRA_BASE_URL            your JIRA site, no trailing slash
       JIRA_API_TOKEN           JIRA personal access token (Profile > Personal Access Tokens)
       ICA_API_KEY              your ICA API key
       ICA_CHAT_COMPLETION_URL  ICA chat-completion endpoint
       ICA_MODEL                optional; default model (claude-haiku-4-5)
       MONDAY_API_TOKEN         Monday.com API token (Profile > Developers > API token)
       MONDAY_BOARD_ID          the number in your Monday board URL

   Rules: one KEY=value per line, no quotes, no spaces around "=".
   Never share or email your .env file.
4. Double-click JIRATicketAnalyzer_v2.exe.
   - Windows SmartScreen may warn because the app is not code-signed:
     click "More info" > "Run anyway".
   - Antivirus tools sometimes flag PyInstaller apps; ask IT to allow-list the folder if so.


USING THE APP
1. Input Excel File: an .xlsx with the JIRA issue keys in column A (header "Issue key" is
   optional). Duplicate keys in the file are ignored.
2. ICA Prompt File: optional. Leave empty to use the built-in analysis prompt.
3. Output Folder: results go to a new sub-folder  JIRA_Ticket_Analyzer_<MMDDYYYY-HHMMSS>.
4. Pick the model (top right of the Configuration panel), then click START PROCESSING.
5. While running:
     PAUSE   - waits after the current ticket; the button turns into RESUME.
     STOP    - ends the run after the current ticket (also works while paused).
6. When it finishes:
     - Tickets with problems show as JIRA Error / ICA Error / Compliance Error.
     - Click RETRY FAILED to run just those again into the same folder.
     - Click Open Output Folder to see the results.

OUTPUT (inside the run folder)
   <KEY>_Analysis.docx, <KEY>_Compliance.docx          one pair per ticket
   Analysis_Consolidated_Report_<MMDDYYYY>.xlsx
   Compliance_Consolidated_Report-<MMDDYYYY>.docx / .xlsx
   email_summary_<MMDDYYYY>.xlsx                       needs the Monday export
   monday_board_<id>_<timestamp>.xlsx

NOTE: after a run (and after every retry) the app exports the Monday board. This can take a
couple of minutes and the window may look frozen ("Not responding") - wait for it to finish.
Close Excel copies of the consolidated reports before running or retrying, otherwise they
cannot be overwritten.


TROUBLESHOOTING
- "Missing environment variables" dialog when you click START:
    .env is missing, misnamed (.env.txt) or not in the same folder as the .exe, or one of
    JIRA_BASE_URL / JIRA_API_TOKEN / ICA_API_KEY / ICA_CHAT_COMPLETION_URL is empty.
- JIRA Error "HTTP 401 / 403": the JIRA token is wrong or expired. "HTTP 404": wrong ticket key.
- ICA Error "HTTP 401 ... session has expired or the token is invalid": the ICA key in .env has
    expired (ICA keys are session-based and can stop working after a short time, even if the same
    value worked earlier). Generate a new key in ICA, paste it into .env, save, then click
    RETRY FAILED. The app re-reads .env on START and on RETRY, so you do NOT need to restart it.
    Other ICA errors: check ICA_CHAT_COMPLETION_URL and your network/VPN.
- "Monday.com board integration failed: 401": MONDAY_API_TOKEN is invalid or expired. Replace it in
    .env; it is used again on the next START / RETRY. (Tickets are still analysed without it, but
    the email summary is not produced.)
- "Compliance step will be skipped" in the log: the .docx prompt is not next to the .exe.
- No email_summary: MONDAY_API_TOKEN / MONDAY_BOARD_ID are missing or wrong (see the log).
- Log file: jira_analyzer.log (next to the .exe). It can contain session headers from
  JIRA - do not send it to other people.


FOR DEVELOPERS - rebuilding the exe
Requires "uv" (https://docs.astral.sh/uv/). From the "source v2" folder:
    powershell -ExecutionPolicy Bypass -File .\build.ps1
Result: source v2\dist\JIRATicketAnalyzer_v2.exe (built with Python 3.11).
Tests:
    uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_v2.py
    uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_gui_flow.py
