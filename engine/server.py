#!/usr/bin/env python3
"""Laurea - examination engine for the macOS app.

A localhost JSON API (started by the app, on a free port) that drives Claude Code, Codex or Gemini CLI with the
app's installed examining standards. Only the Python standard library is used.

The engine lives in the laurea package, one module per area, each importing only from the modules before it:

    core        paths, settings, the marking scheme and grading scales, examination folders
    assistants  the AI providers: install, sign in, choose a model, run one and read its stream
    reports     dissertation examiner's reports, and dissertation calibration
    reviews     paper reviews, venues, review rounds and paper calibration
    documents   corrections checks and supervision feedback
    standards   the examining standards: install, edit, history, and a run's private copy
    references  the reference check against Crossref, OpenAlex and arXiv
    runs        examination, review and document runs: prompts, phases, the panel, listing
    agreement   how the examiner's finished work compares with Laurea's drafts
    roast       roast mode, an easter egg: a short comedy roast of a dissertation or paper
    coursework  marking a cohort's coursework
    api         the HTTP API and main()
"""
import sys

sys.dont_write_bytecode = True  # the app bundle is signed: never write .pyc files into it

from laurea import (  # noqa: E402
    agreement, api, assistants, core, coursework, documents, references, reports, reviews, roast, runs, standards,
)

# Every engine name is also reachable here, for dev/engine_checks.py and the bundled start check ("import server").
# To replace a function in a check, replace it in the module that calls it (for example coursework.run_stream).
for _module in (core, assistants, reports, reviews, documents, standards, references, runs, agreement, roast, coursework, api):
    globals().update({k: v for k, v in vars(_module).items() if not k.startswith("__")})

if __name__ == "__main__":
    api.main()
