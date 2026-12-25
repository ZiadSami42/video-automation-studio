#!/usr/bin/env python3
"""Generate two Chrome DevTools Console JS scripts for Google Flow (50 + 50 videos).

- Part 1: First 5 prompts from each of the 10 categories (50 videos = 900 credits)
- Part 2: Last 5 prompts from each of the 10 categories (50 videos = 900 credits)

Uses exact selectors verified from docs/references/Google_Flow_Generation_Page_DOM.html:
  - Prompt box: div.ProseMirror[role="textbox"][aria-label="What do you want to create?"]
  - Submit button: button[aria-label="Start generation"]
  - Completed video marker: [aria-label="Generated video"]
  - Strict concurrency cap: MAX_IN_FLIGHT = 5
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROMPTS_JSON = ROOT_DIR / "assets_library" / "omni_prompts" / "100_omni_1_2_flash_broll_prompts.json"
OUT_DIR = Path(__file__).resolve().parent

JS_TEMPLATE = r"""/**
 * Google Flow Batch Generator — __BATCH_LABEL__ (50 Videos = 900 Credits @ 18/video)
 * Usage:
 *   1. Open Google Flow project page & verify settings: Portrait 9:16 | 720p | 6s.
 *   2. Open DevTools Console (F12 -> Console), paste this entire script, press Enter.
 *   3. Emergency stop anytime:  window.__FLOW_STOP__ = true
 *   4. Reset saved progress:    localStorage.removeItem("__STORAGE_KEY__")
 */
(async () => {
  const MAX_IN_FLIGHT = 5;
  const POLL_INTERVAL_MS = 4500;
  const MIN_SUBMIT_GAP_MS = 5500;
  const MAX_SUBMIT_GAP_MS = 8500;
  const STORAGE_KEY = "__STORAGE_KEY__";

  const PROMPTS = __PROMPTS_JSON__;

  window.__FLOW_STOP__ = false;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const randGap = () =>
    MIN_SUBMIT_GAP_MS + Math.floor(Math.random() * (MAX_SUBMIT_GAP_MS - MIN_SUBMIT_GAP_MS));

  const getEditor = () =>
    document.querySelector('div.ProseMirror[role="textbox"][aria-label="What do you want to create?"]') ||
    document.querySelector('div.ProseMirror[contenteditable="true"]');

  const getSubmitBtn = () =>
    document.querySelector('button[aria-label="Start generation"]') ||
    document.querySelector("button.generate-icon-button[type='submit']");

  const isBtnEnabled = (btn) =>
    Boolean(
      btn &&
        !btn.disabled &&
        btn.getAttribute("aria-disabled") !== "true" &&
        !btn.classList.contains("mat-mdc-button-disabled")
    );

  const countCompletedVideos = () =>
    document.querySelectorAll('[aria-label="Generated video"]').length;

  const countDomActiveJobs = () => {
    const selectors = [
      '[role="progressbar"]',
      "mat-spinner",
      "mat-progress-spinner",
      "mat-progress-bar",
      '[aria-label*="Generating" i]',
      '[aria-label*="In progress" i]',
      '[class*="generating"]',
      '[class*="pending-tile"]',
    ];
    return document.querySelectorAll(selectors.join(",")).length;
  };

  const setProseMirrorText = async (editor, text) => {
    editor.focus();
    await sleep(120);
    document.execCommand("selectAll", false, null);
    document.execCommand("delete", false, null);
    await sleep(80);
    const ok = document.execCommand("insertText", false, text);
    if (!ok || !editor.textContent.trim()) {
      editor.innerHTML = `<p>${text.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</p>`;
    }
    editor.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    editor.dispatchEvent(new Event("change", { bubbles: true }));
    await sleep(300);
  };

  const loadDoneSet = () => {
    try {
      return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
    } catch {
      return new Set();
    }
  };
  const saveDoneSet = (set) => localStorage.setItem(STORAGE_KEY, JSON.stringify([...set]));

  const editorCheck = getEditor();
  if (!editorCheck) {
    console.error("[FlowBatch] Could not find Google Flow prompt box! Make sure you are on the Flow generation page.");
    return;
  }

  const doneSet = loadDoneSet();
  const baselineVideos = countCompletedVideos();
  let submittedThisRun = 0;

  console.log(
    `%c[FlowBatch] Starting __BATCH_LABEL__ (${PROMPTS.length} total, ${doneSet.size} already done, MAX_IN_FLIGHT=${MAX_IN_FLIGHT})`,
    "color:#4ade80;font-weight:bold;font-size:13px"
  );
  console.log("[FlowBatch] To stop safely at any time, run: window.__FLOW_STOP__ = true");

  for (let i = 0; i < PROMPTS.length; i++) {
    if (window.__FLOW_STOP__) {
      console.warn("[FlowBatch] Stopped by user via window.__FLOW_STOP__.");
      break;
    }

    const item = PROMPTS[i];
    if (doneSet.has(item.id)) {
      console.log(`[FlowBatch] Skipping already-submitted (${i + 1}/${PROMPTS.length}): ${item.id}`);
      continue;
    }

    // Throttle: NEVER exceed MAX_IN_FLIGHT active generations
    while (!window.__FLOW_STOP__) {
      const completedDelta = Math.max(0, countCompletedVideos() - baselineVideos);
      const deltaInFlight = Math.max(0, submittedThisRun - completedDelta);
      const domInFlight = countDomActiveJobs();
      const effectiveInFlight = Math.max(deltaInFlight, domInFlight);

      if (effectiveInFlight < MAX_IN_FLIGHT) break;
      console.log(
        `[FlowBatch] Throttling: ${effectiveInFlight}/${MAX_IN_FLIGHT} active (dom=${domInFlight}, delta=${deltaInFlight}). Waiting ${POLL_INTERVAL_MS / 1000}s...`
      );
      await sleep(POLL_INTERVAL_MS);
    }
    if (window.__FLOW_STOP__) break;

    const editor = getEditor();
    if (!editor) {
      console.error("[FlowBatch] Editor disappeared. Stopping safely.");
      break;
    }

    await setProseMirrorText(editor, item.prompt);

    // Wait up to 6s for Submit button to become enabled
    let btn = getSubmitBtn();
    let waited = 0;
    while (!isBtnEnabled(btn) && waited < 6000) {
      await sleep(250);
      waited += 250;
      btn = getSubmitBtn();
    }

    if (!isBtnEnabled(btn)) {
      console.warn(`[FlowBatch] Submit button stayed disabled for ${item.id}. Waiting 5s and retrying...`);
      await sleep(5000);
      i -= 1;
      continue;
    }

    btn.click();
    submittedThisRun += 1;
    doneSet.add(item.id);
    saveDoneSet(doneSet);

    console.log(
      `%c[FlowBatch] Submitted ${i + 1}/${PROMPTS.length}: ${item.id} (${item.title_ar})`,
      "color:#60a5fa;font-weight:bold"
    );

    const gap = randGap();
    await sleep(gap);
  }

  console.log(
    `%c[FlowBatch] Finished __BATCH_LABEL__! Submitted this run: ${submittedThisRun} | Total saved done: ${doneSet.size}/${PROMPTS.length}`,
    "color:#facc15;font-weight:bold;font-size:13px"
  );
})();
"""


def main() -> None:
    items = json.loads(PROMPTS_JSON.read_text(encoding="utf-8"))
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_cat[it["category"]].append(it)

    part1: list[dict] = []
    part2: list[dict] = []
    for cat in sorted(by_cat.keys()):
        cat_items = by_cat[cat]
        assert len(cat_items) == 10, f"Expected 10 prompts in {cat}, got {len(cat_items)}"
        part1.extend(cat_items[:5])
        part2.extend(cat_items[5:])

    assert len(part1) == 50 and len(part2) == 50

    for label, storage_key, subset, filename in [
        ("Part 1 (First 5 per Category)", "flow_batch_part1_done", part1, "flow_batch_part1_50.js"),
        ("Part 2 (Last 5 per Category)", "flow_batch_part2_done", part2, "flow_batch_part2_50.js"),
    ]:
        minimal = [{"id": x["id"], "title_ar": x["title_ar"], "prompt": x["prompt"]} for x in subset]
        js = (
            JS_TEMPLATE.replace("__BATCH_LABEL__", label)
            .replace("__STORAGE_KEY__", storage_key)
            .replace("__PROMPTS_JSON__", json.dumps(minimal, ensure_ascii=False, indent=2))
        )
        out_path = OUT_DIR / filename
        out_path.write_text(js, encoding="utf-8")
        print(f"Wrote {out_path} ({len(minimal)} prompts, {len(js):,} bytes)")


if __name__ == "__main__":
    main()
