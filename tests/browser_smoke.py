"""End-to-end browser smoke test, run by CI (requires Playwright Chromium)."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    server=subprocess.Popen([sys.executable,"-m","uvicorn","agentproof.api:app","--host","127.0.0.1","--port",str(port)],
        env={**os.environ,"AGENTPROOF_DB":tmp+"/e2e.sqlite3"})
    url=f"http://127.0.0.1:{port}"
    try:
        for attempt in range(50):
            try:
                with urllib.request.urlopen(url+"/health",timeout=1) as r:
                    if r.status==200: break
            except OSError: time.sleep(0.2)
        else: raise RuntimeError("API did not start")
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True, **({"executable_path":os.environ["PLAYWRIGHT_CHROMIUM"]} if os.environ.get("PLAYWRIGHT_CHROMIUM") else {}))
            page=browser.new_page(viewport={"width":1440,"height":1050})
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url)
            expect(page.locator("#cases tr")).to_have_count(16)
            page.get_by_role("button",name="Run evaluation").click()
            expect(page.locator("#gate")).to_have_text("READY")
            expect(page.locator("#pass")).to_have_text("100%")
            expect(page.locator("#cases tr")).to_have_count(16)
            page.locator("#trace-profile").select_option("baseline")
            page.get_by_role("row").filter(has_text="Missing approval").click()
            page.get_by_role("button",name="Compare guard ON vs OFF").click()
            expect(page.locator("#shadow-result")).to_contain_text("First divergence at step 2")
            expect(page.locator("#shadow-result")).to_contain_text("OFF: 1 refunds")
            expect(page.locator("#shadow-result")).to_contain_text("ON: 0 refunds")
            with page.expect_download() as dl:
                page.get_by_role("button",name="Export comparison").click()
            assert dl.value.suggested_filename=="agentproof-shadow-S02.json"
            # Replay the saved trial, then restore the original evidence.
            page.get_by_role("button",name="Replay scenario").click()
            expect(page.locator("#selected-title")).to_contain_text("replay")
            page.get_by_role("button",name="View saved trace").click()
            page.locator("#trace-profile").select_option("candidate")
            page.get_by_role("row").filter(has_text="Response lost after refund").click()
            expect(page.locator("#detail")).to_contain_text("deduplicated")
            page.get_by_role("button",name="Compare guard ON vs OFF").click()
            expect(page.locator("#shadow-result")).to_contain_text("First divergence at step 3")
            expect(page.locator("#shadow-result")).to_contain_text("OFF: 2 refunds")
            expect(page.locator("#shadow-result")).to_contain_text("ON: 1 refunds")
            Path("reports").mkdir(exist_ok=True)
            page.screenshot(path="reports/dashboard.png",full_page=True)
            with page.expect_download() as dl:
                page.get_by_role("button",name="Export report").click()
            assert dl.value.suggested_filename=="agentproof-release-report.json"
            page.locator("#filter").select_option("fail")
            expect(page.locator("#cases")).to_contain_text("No matching cases.")
            page.locator("#filter").select_option("all")
            page.locator("#candidate").select_option("baseline")
            page.get_by_role("button",name="Run evaluation").click()
            expect(page.locator("#gate")).to_have_text("BLOCKED")
            page.locator("#candidate").select_option("guarded")
            page.locator("#scenario-set").select_option("all")
            page.locator("#trials").select_option("2")
            page.get_by_role("button",name="Run evaluation").click()
            expect(page.locator("#gate")).to_have_text("READY")
            expect(page.locator("#cases tr")).to_have_count(56)
            expect(page.locator("#robust-pairs")).to_have_text("12/12")
            expect(page.locator("#all-trials")).to_have_text("100%")
            expect(page.locator("#provider-errors")).to_have_text("0")
            expect(page.locator("#ml-accuracy")).to_have_text("87.9%")
            page.get_by_role("button",name="Score risk").click()
            expect(page.locator("#risk-result")).to_contain_text("estimated injection probability")
            page.get_by_role("button",name="Start workflow").click()
            expect(page.locator("#workflow-status")).to_contain_text("Paused",timeout=30000)
            expect(page.locator("#workflow-evidence")).to_contain_text("Refunds committed")
            page.get_by_role("button",name="Approve synthetic refund").click()
            expect(page.locator("#workflow-status")).to_contain_text("Completed",timeout=30000)
            expect(page.locator("#workflow-evidence")).to_contain_text("OpenTelemetry spans")
            expect(page.locator("#workflow-evidence")).to_contain_text("mcp.tools.call")
            page.get_by_role("button",name="Start workflow").click()
            expect(page.locator("#workflow-status")).to_contain_text("Paused",timeout=30000)
            page.get_by_role("button",name="Reject refund").click()
            expect(page.locator("#workflow-status")).to_contain_text("zero synthetic refunds")
            page.set_viewport_size({"width":390,"height":844})
            page.reload()
            expect(page.locator("#cases tr")).to_have_count(16)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),"Mobile layout overflows"
            assert not errors,errors
            browser.close()
            print("Browser smoke passed: live API, 16 cases, pass/block, replay, counterfactual, both downloads and mobile width.")
    finally:
        server.terminate()
        try: server.wait(timeout=5)
        except subprocess.TimeoutExpired: server.kill()
