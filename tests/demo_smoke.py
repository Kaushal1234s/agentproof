"""Browser test for the static public evidence explorer."""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import threading
from playwright.sync_api import sync_playwright,expect

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(Path("docs").resolve()))) as server:
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={"width":1360,"height":960})
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            expect(page.locator("#pass")).to_have_text("72/72")
            expect(page.locator("#f1")).to_have_text("87.0%")
            expect(page.locator("#cases button")).to_have_count(36)
            page.locator("#case-filter").fill("Missing approval")
            expect(page.locator("#cases button")).to_have_count(1)
            page.locator("#mode").select_option("guarded")
            expect(page.locator("#trace-detail")).to_contain_text("review")
            expect(page.locator("#workflow")).to_contain_text("mcp.tools.call")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors,errors
            browser.close()
    finally:
        server.shutdown();thread.join()
print("Public evidence explorer browser smoke passed.")
