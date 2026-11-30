# Build JIRATicketAnalyzer_v2.exe (PyInstaller, Python 3.11).
# Run from the "source v2" folder:   powershell -ExecutionPolicy Bypass -File .\build.ps1
#
# Layout:
#   src\            v2 source (main.py, analyzer_app_v2.py, report_dedupe.py)
#   original_pyc\   unchanged modules of v1 (gui_app, jira_client, ica_client, input_reader,
#                   output_writer, monday_board_reader, email_summary) as Python 3.11 bytecode
#   dist\           result: JIRATicketAnalyzer_v2.exe + prompt + .env.example + README
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$hidden = "gui_app","jira_client","ica_client","input_reader","output_writer",
          "monday_board_reader","email_summary","analyzer_app_v2","report_dedupe"
$hiddenArgs = $hidden | ForEach-Object { "--hidden-import"; $_ }

uv run --python 3.11 `
    --with pyinstaller --with openpyxl --with python-docx --with python-dotenv --with requests `
    pyinstaller --noconfirm --clean --onefile --windowed `
    --name JIRATicketAnalyzer_v2 `
    --paths src --paths original_pyc `
    --distpath dist --workpath build --specpath build `
    @hiddenArgs `
    src\main.py

# Make dist a ready-to-share folder (the exe needs the prompt next to it; .env is user-provided).
$prompt = Join-Path $PSScriptRoot "..\Contract IQ Verbiage Compliance Analyzer Prompt.docx"
if (Test-Path $prompt) { Copy-Item $prompt dist\ -Force }
Copy-Item .env.example dist\ -Force
if (Test-Path README_v2.txt) { Copy-Item README_v2.txt dist\README.txt -Force }
Write-Host "Built: $(Resolve-Path dist\JIRATicketAnalyzer_v2.exe)"
