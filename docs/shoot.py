"""Capture the README screenshot from a running local server (python docs/shoot.py)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).with_name("screenshot.png")
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1.5)
    page.goto("http://localhost:8010/")
    page.click("#demo")
    page.wait_for_selector("#shots .shot")
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT))
    browser.close()
print(OUT)
