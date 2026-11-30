"""
analyzer_app_v2.py - JIRA Ticket Analyzer v2.

Subclasses the original AnalyzerApp (kept byte-for-byte as gui_app.pyc) and adds:

  * No duplicate JIRA tickets in the consolidated reports (report_dedupe.py).
  * PAUSE / RESUME button - pauses between tickets (the ticket being processed
    finishes first, because an in-flight JIRA/ICA request cannot be interrupted).
  * RETRY FAILED button - re-runs only the tickets that ended in JIRA_ERROR,
    ICA_ERROR or COMPLIANCE_ERROR, into the SAME run folder, then rebuilds the
    consolidated reports.

_worker is a source reconstruction of the original worker (same queue protocol,
same API calls) with the pause hook added. Everything else is inherited.
"""
from __future__ import annotations

import logging
import threading
import time
import tkinter as tk
from pathlib import Path

from dotenv import load_dotenv

import gui_app  # original module (original_pyc/gui_app.pyc)
from report_dedupe import dedupe_analysis_rows, dedupe_compliance_rows, drop_tickets

log = logging.getLogger("gui_app")

FAILED_STATUSES = ("JIRA_ERROR", "ICA_ERROR", "COMPLIANCE_ERROR")
_COMPLIANCE_PROMPT_NAME = "Contract IQ Verbiage Compliance Analyzer Prompt.docx"

_PAUSE_TEXT = "⏸ PAUSE"
_RESUME_TEXT = "▶ RESUME"
_RETRY_TEXT = "🔁 RETRY FAILED"


class AnalyzerAppV2(gui_app.AnalyzerApp):
    """AnalyzerApp + dedupe, pause/resume and retry-failed."""

    def __init__(self):
        # Must exist before the base __init__ builds the UI.
        self._pause_flag = threading.Event()      # set  -> user asked to pause
        self._paused_active = threading.Event()   # set  -> worker is actually waiting
        self._status: dict[str, str] = {}         # ticket key -> last status
        self._ctx: dict | None = None             # last run: input/run_dir/prompt/model
        super().__init__()
        # The two extra buttons need a little more height than v1's 660px window.
        self.minsize(gui_app._px(860), gui_app._px(620))
        self.geometry(f"{gui_app._px(1000)}x{gui_app._px(720)}")
        self.after(200, self._sync_run_buttons)

    # ------------------------------------------------------------------ UI
    def _build_left(self, parent):
        super()._build_left(parent)
        panel = self._btn_stop.master

        # One compact row (PAUSE | RETRY FAILED) so the original buttons keep their room.
        row = tk.Frame(panel, bg=gui_app.C_PANEL)
        row.pack(before=self._btn_stop, fill="x", padx=12, pady=(0, 4))

        self._btn_pause = tk.Button(
            row, text=_PAUSE_TEXT, font=("Segoe UI", 9, "bold"), command=self._toggle_pause,
            bg="#455a64", fg="#ffffff", activebackground="#607d8b",
            activeforeground="#ffffff", disabledforeground="#9fb0ba",
            relief="flat", cursor="hand2", bd=0, state="disabled",
        )
        self._btn_pause.pack(side="left", fill="x", expand=True, padx=(0, 2), ipady=6)
        gui_app._add_hover(self._btn_pause, "#455a64", "#607d8b")
        gui_app._Tooltip(self._btn_pause, "Pause after the current ticket finishes (click again to resume)")

        self._btn_retry = tk.Button(
            row, text=_RETRY_TEXT, font=("Segoe UI", 9, "bold"), command=self._retry,
            bg="#8a5a00", fg="#ffffff", activebackground="#a56e00",
            activeforeground="#ffffff", disabledforeground="#c9b48a",
            relief="flat", cursor="hand2", bd=0, state="disabled",
        )
        self._btn_retry.pack(side="left", fill="x", expand=True, padx=(2, 0), ipady=6)
        gui_app._add_hover(self._btn_retry, "#8a5a00", "#a56e00")
        gui_app._Tooltip(self._btn_retry, "Re-run only the tickets that failed (JIRA / ICA / compliance errors)")

    def _reload_env(self):
        """Re-read .env so a refreshed ICA / JIRA / Monday token is used without restarting the app."""
        env_path = gui_app._exe_dir() / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=True)
            log.info("Reloaded %s", env_path)

    def _failed_keys(self) -> list[str]:
        return [k for k, s in self._status.items() if s in FAILED_STATUSES]

    def _worker_active(self) -> bool:
        """True while a worker is really running (base class never clears _running on fatal error)."""
        return bool(self._running) and str(self._btn_start["state"]) == "disabled"

    def _sync_run_buttons(self):
        """Periodic main-thread sync of the Pause / Retry buttons with the run state."""
        try:
            active = self._worker_active()
            if not active:
                self._pause_flag.clear()
                self._paused_active.clear()

            self._btn_pause.config(
                state="normal" if active else "disabled",
                text=_RESUME_TEXT if self._pause_flag.is_set() else _PAUSE_TEXT,
            )
            if active and self._pause_flag.is_set() and self._paused_active.is_set():
                self._status_msg.set("Paused.  Click RESUME to continue, or STOP to end the run.")

            can_retry = (not active) and bool(self._ctx) and bool(self._failed_keys())
            self._btn_retry.config(state="normal" if can_retry else "disabled")
        finally:
            self.after(200, self._sync_run_buttons)

    # ------------------------------------------------------- pause / resume
    def _toggle_pause(self):
        if not self._worker_active():
            return
        if self._pause_flag.is_set():
            self._pause_flag.clear()
            self._status_msg.set("Resuming…")
            log.info("Run resumed by user")
        else:
            self._pause_flag.set()
            self._status_msg.set("Pausing after the current ticket…")
            log.info("Pause requested by user")
        self._sync_run_buttons_now()

    def _sync_run_buttons_now(self):
        active = self._worker_active()
        self._btn_pause.config(
            state="normal" if active else "disabled",
            text=_RESUME_TEXT if self._pause_flag.is_set() else _PAUSE_TEXT,
        )

    def _wait_while_paused(self):
        """Called by the worker thread between tickets. Returns when resumed or stopped."""
        if not self._pause_flag.is_set() or self._stop_flag.is_set():
            return
        began = time.time()
        self._paused_active.set()
        log.info("Run paused")
        while self._pause_flag.is_set() and not self._stop_flag.is_set():
            time.sleep(0.2)
        self._paused_active.clear()
        self._start_time += time.time() - began  # keep the ETA honest
        log.info("Run continuing")

    def _stop(self):
        super()._stop()
        self._pause_flag.clear()  # a paused worker must wake up to see the stop flag

    # --------------------------------------------------------- run lifecycle
    def _start(self):
        was_running = self._running
        if not was_running:
            self._reload_env()
        super()._start()
        if self._running and not was_running:  # validation passed and a worker was started
            self._status.clear()
            self._pause_flag.clear()
            self._paused_active.clear()

    def _update_row(self, key, status, detail):
        self._status[key] = status
        super()._update_row(key, status, detail)

    def _on_done(self):
        # Dedupe BEFORE the base class writes the consolidated reports and the email summary.
        try:
            self._analysis_rows = dedupe_analysis_rows(self._analysis_rows)
            self._compliance_rows = dedupe_compliance_rows(self._compliance_rows)
        except Exception as exc:  # never block report generation
            log.error("Duplicate removal failed: %s", exc)
        try:
            super()._on_done()
        finally:
            self._pause_flag.clear()
            self._paused_active.clear()
            self._sync_run_buttons_now()
            failed = self._failed_keys()
            if failed:
                self._status_msg.set(
                    f"{len(failed)} ticket(s) failed.  Click RETRY FAILED to run them again."
                )

    # ----------------------------------------------------------------- retry
    def _retry(self):
        if self._worker_active() or not self._ctx:
            return
        keys = self._failed_keys()
        if not keys:
            return
        ctx = self._ctx
        self._reload_env()

        # Rows of the tickets being retried are replaced by the new results.
        self._compliance_rows = drop_tickets(self._compliance_rows, keys)
        self._analysis_rows = drop_tickets(self._analysis_rows, keys)

        log.info("=== Retrying %d failed ticket(s): %s ===", len(keys), ", ".join(keys))

        self._total = len(keys)
        self._done = 0
        self._errors = 0
        self._lbl_total.config(text=str(self._total))
        self._lbl_done.config(text="0")
        self._lbl_errors.config(text="0", fg=gui_app.C_FG)
        self._lbl_remain.config(text=str(self._total))
        self._progress.set(0.0)
        self._lbl_pct.config(text="0%")
        self._lbl_eta.config(text="")
        for key in keys:
            self._update_row(key, "QUEUED", "Waiting for retry")

        self._running = True
        self._stop_flag.clear()
        self._pause_flag.clear()
        self._paused_active.clear()
        self._start_time = time.time()

        self._btn_start.config(state="disabled")
        self._btn_stop.config(state="normal")
        self._btn_open.config(state="disabled")
        self._set_open_highlight(False)
        self._btn_retry.config(state="disabled")
        self._sync_run_buttons_now()
        self._status_msg.set(f"Retrying {len(keys)} failed ticket(s)…")

        threading.Thread(
            target=self._worker,
            args=(keys, ctx["input_path"], ctx["run_dir"], ctx["prompt_path"], ctx["model_name"]),
            daemon=True,
        ).start()

    # ---------------------------------------------------------------- worker
    def _worker(self, keys, input_path, output_dir, prompt_path, model_name):
        from ica_client import analyze_conversation, compliance_check, load_prompt_from_file
        from jira_client import fetch_conversation
        from output_writer import (
            parse_analysis_table,
            parse_compliance_table,
            write_compliance_docx,
            write_output_docx,
        )

        q = self._queue
        self._ctx = {
            "input_path": input_path,
            "run_dir": output_dir,
            "prompt_path": prompt_path,
            "model_name": model_name,
        }
        out_path = Path(output_dir)

        # Optional custom analysis prompt chosen in the UI.
        custom_prompt = None
        if prompt_path:
            try:
                custom_prompt = load_prompt_from_file(prompt_path)
            except Exception as exc:
                q.put(("done_error", f"Failed to load prompt file: {exc}"))
                return

        # Compliance prompt that must sit next to the exe.
        compliance_prompt = None
        compliance_prompt_path = gui_app._exe_dir() / _COMPLIANCE_PROMPT_NAME
        if compliance_prompt_path.exists():
            try:
                compliance_prompt = load_prompt_from_file(compliance_prompt_path)
                log.info("Loaded compliance prompt from %s", compliance_prompt_path)
            except Exception as exc:
                log.warning("Could not load compliance prompt: %s — compliance step will be skipped", exc)
        else:
            log.warning(
                "Compliance prompt file not found at %s — compliance step will be skipped",
                compliance_prompt_path,
            )

        for idx, key in enumerate(keys):
            self._wait_while_paused()  # v2: pause between tickets

            if self._stop_flag.is_set():
                for remaining in keys[idx:]:
                    q.put(("status", remaining, "CANCELLED", ""))
                break

            q.put(("status", key, "FETCHING", "Fetching from JIRA…"))
            conversation, error = fetch_conversation(key)
            if error:
                log.error("JIRA error for %s: %s", key, error)
                q.put(("status", key, "JIRA_ERROR", error[:120]))
                q.put(("counter", "error"))
                q.put(("progress", idx + 1))
                continue

            if not conversation.strip():
                q.put(("status", key, "EMPTY", "No qualifying email content"))
                q.put(("counter", "error"))
                q.put(("progress", idx + 1))
                continue

            q.put(("status", key, "ANALYZING", "Sending to ICA…"))
            analysis, error = analyze_conversation(
                key, conversation, custom_prompt=custom_prompt, model_override=model_name
            )
            if error:
                q.put(("status", key, "ICA_ERROR", error[:120]))
                q.put(("counter", "error"))
                q.put(("progress", idx + 1))
                continue

            q.put(("status", key, "WRITING", "Saving analysis .docx…"))
            doc_path = out_path / f"{key}_Analysis.docx"
            write_output_docx(key, conversation, analysis, doc_path)

            parsed_analysis_rows = parse_analysis_table(key, analysis)
            if parsed_analysis_rows:
                q.put(("analysis_rows", parsed_analysis_rows))

            if compliance_prompt:
                q.put(("status", key, "COMPLIANCE", "Running compliance check…"))
                compliance_result, comp_error = compliance_check(
                    key, conversation, compliance_prompt, model_override=model_name
                )
                if comp_error:
                    # v2: v1 overwrote this with "OK" straight away, so a failed
                    # compliance check could never be seen or retried.
                    log.error("Compliance error for %s: %s", key, comp_error)
                    q.put(("status", key, "COMPLIANCE_ERROR", comp_error[:120]))
                    q.put(("counter", "error"))
                    q.put(("progress", idx + 1))
                    continue
                else:
                    comp_path = out_path / f"{key}_Compliance.docx"
                    write_compliance_docx(key, compliance_result, comp_path)
                    log.info("Compliance doc saved: %s", comp_path)

                    parsed_rows = parse_compliance_table(key, compliance_result)
                    if parsed_rows:
                        q.put(("compliance_rows", parsed_rows))

            q.put(("status", key, "OK", str(doc_path.name)))
            q.put(("counter", "ok"))
            q.put(("progress", idx + 1))

        q.put(("compliance_merge", str(out_path)))
        q.put(("done", None, None, None))
