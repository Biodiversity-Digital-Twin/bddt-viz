"""A local server, one browser per worker, and pages whose outside requests are stubbed.

Only the pinned libraries on unpkg/jsdelivr are fetched for real. Every other outside request
(GIBS, Esri, AWS terrain, ...) gets a blank tile or a 404, so a tile server's bad day is not ours.
"""
import functools, http.server, importlib.util, os, pathlib, threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIBS = ("https://unpkg.com/", "https://cdn.jsdelivr.net/")
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                    "0000000d49444154789c6360000002000001000500010d0a2db40000000049454e44ae426082")


# The viewer's own local server handler: it answers Range requests, which PMTiles needs.
_spec = importlib.util.spec_from_file_location("serve_local", ROOT / "web/serve-local.py")
serve_local = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(serve_local)


class Quiet(serve_local.RangeHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="session")
def base():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/web/index.html"
    srv.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        # The map needs WebGL. CI runners have no GPU, so it runs on SwiftShader there.
        gl = os.environ.get("TEST_GL", "swiftshader")
        b = p.chromium.launch(executable_path=os.environ.get("TEST_CHROMIUM"), channel=None,
                              args=[f"--use-angle={gl}", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        yield b
        b.close()


def stub(route):
    url = route.request.url
    if url.startswith(("http://127.0.0.1", "data:", "blob:")) or url.startswith(LIBS):
        return route.continue_()
    if route.request.resource_type == "image" or url.split("?")[0].endswith((".png", ".jpg")) or "/tile/" in url:
        return route.fulfill(body=PNG, content_type="image/png", headers={"Access-Control-Allow-Origin": "*"})
    return route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})


@pytest.fixture
def open_page(browser, base):
    """open_page(suffix='', width=, height=) -> a loaded page; fails the test on any script error."""
    made = []

    def go(suffix="", width=1440, height=840):
        ctx = browser.new_context(viewport={"width": width, "height": height})
        page = ctx.new_page()
        page.script_errors = []
        page.on("pageerror", lambda e: page.script_errors.append(str(e)))
        page.route("**/*", stub)
        page.goto(base + suffix)
        page.wait_for_function("window.vizController && document.querySelectorAll('#lyrList .lwrap').length>5",
                               timeout=45000)
        made.append((ctx, page))
        return page

    yield go
    errors = [e for _, p in made for e in p.script_errors]
    for ctx, _ in made:
        ctx.close()
    assert not errors, errors
