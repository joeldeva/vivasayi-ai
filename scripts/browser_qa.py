"""Small dependency-light Chrome DevTools smoke test for the served UI.

Run while the Docker stack is healthy: ``python scripts/browser_qa.py``.
It validates mobile layout, all dashboard tabs, and the initial microphone flow,
then saves an evidence screenshot under ``qa_artifacts``.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

from websockets.sync.client import connect


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "qa_artifacts"
CHROME_PATHS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


class DevTools:
    def __init__(self, socket_url: str):
        self.socket = connect(socket_url, max_size=20_000_000)
        self.next_id = 0
        self.runtime_errors = []

    def close(self):
        self.socket.close()

    def call(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        message_id = self.next_id
        self.socket.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.socket.recv(timeout=15))
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})
            if message.get("method") == "Runtime.exceptionThrown":
                self.runtime_errors.append(message)
            elif (
                message.get("method") == "Log.entryAdded"
                and message.get("params", {}).get("entry", {}).get("level") == "error"
            ):
                self.runtime_errors.append(message)

    def evaluate(self, expression: str):
        result = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
        )["result"]
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result.get("value")


def devtools_target(port: int) -> str:
    for _ in range(40):
        try:
            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as response:
                targets = json.load(response)
            return next(target["webSocketDebuggerUrl"] for target in targets if target["type"] == "page")
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("Chrome DevTools endpoint did not start")


def main() -> None:
    browser = next((path for path in CHROME_PATHS if path.exists()), None)
    if browser is None:
        raise RuntimeError("Chrome or Edge was not found")
    ARTIFACTS.mkdir(exist_ok=True)
    viewport_width = int(os.getenv("QA_VIEWPORT_WIDTH", "390"))
    viewport_height = int(os.getenv("QA_VIEWPORT_HEIGHT", "844"))
    screenshot_name = os.getenv("QA_SCREENSHOT_NAME", "mobile-cdp-overview.png")
    port = 9222
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process = subprocess.Popen(
        [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            f"--user-data-dir={ARTIFACTS / 'chrome-profile'}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )
    client = None
    try:
        client = DevTools(devtools_target(port))
        for domain in ("Page.enable", "Runtime.enable", "Log.enable"):
            client.call(domain)
        client.call(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": viewport_width,
                "height": viewport_height,
                "deviceScaleFactor": 1,
                "mobile": viewport_width <= 600,
                "screenWidth": viewport_width,
                "screenHeight": viewport_height,
            },
        )
        client.call("Page.navigate", {"url": os.getenv("QA_BASE_URL", "http://localhost:5173")})
        time.sleep(4)

        metrics = client.evaluate(
            """(() => ({
              ready: document.readyState,
              innerWidth: window.innerWidth,
              clientWidth: document.documentElement.clientWidth,
              scrollWidth: document.documentElement.scrollWidth,
              bodyScrollWidth: document.body.scrollWidth,
              title: document.title,
              tabCount: document.querySelectorAll('nav button').length,
              buttonsTooSmall: Array.from(document.querySelectorAll('button')).filter(b => {
                const r = b.getBoundingClientRect(); return r.width < 44 || r.height < 44;
              }).map(b => ({
                label: b.getAttribute('aria-label') || b.textContent.trim().slice(0, 40),
                width: Math.round(b.getBoundingClientRect().width),
                height: Math.round(b.getBoundingClientRect().height)
              }))
            }))()"""
        )

        views = []
        for index in range(7):
            clicked = client.evaluate(
                f"(() => {{ const b=document.querySelectorAll('nav button')[{index}]; b.click(); return b.textContent.trim(); }})()"
            )
            time.sleep(0.35)
            active = client.evaluate("document.querySelector('nav button[aria-current=page]')?.textContent.trim()")
            views.append({"clicked": clicked, "active": active})

        client.evaluate("document.querySelector('button[aria-label^=\"Language:\"]')?.click()")
        time.sleep(0.2)
        language_options = client.evaluate(
            "Array.from(document.querySelectorAll('[role=option]')).map(b => b.textContent.trim())"
        )
        client.evaluate("document.querySelectorAll('[role=option]')[3]?.click()")
        time.sleep(0.2)
        languages = client.evaluate(
            """(() => ({
              options: [],
              selected: document.querySelector('button[aria-label^="Language:"]')?.getAttribute('aria-label') || null,
              heading: document.querySelector('h1')?.textContent.trim() || null,
              diagnostics: document.querySelectorAll('details').length,
              technicalTagsVisible: /STT:|TTS:|NLU:|Wispr Flow:/.test(document.body.innerText)
            }))()"""
        )
        languages["options"] = language_options

        client.evaluate("document.querySelector('[aria-label=\"Start listening\"]')?.click()")
        time.sleep(3)
        voice = client.evaluate(
            """(() => ({
              orb: document.querySelector('button[aria-label^="Voice assistant"]')?.getAttribute('aria-label') || null,
              status: document.querySelector('[role=status]')?.textContent.trim() || null,
              alert: document.querySelector('[role=alert]')?.textContent.trim() || null
            }))()"""
        )

        screenshot = client.call(
            "Page.captureScreenshot",
            {"format": "png", "fromSurface": True, "captureBeyondViewport": False},
        )["data"]
        (ARTIFACTS / screenshot_name).write_bytes(base64.b64decode(screenshot))
        result = {
            "metrics": metrics,
            "views": views,
            "languages": languages,
            "voice": voice,
            "runtimeErrors": len(client.runtime_errors),
        }
        print(json.dumps(result, ensure_ascii=True))

        if metrics["scrollWidth"] > metrics["clientWidth"] or metrics["bodyScrollWidth"] > metrics["clientWidth"]:
            raise RuntimeError("Horizontal overflow detected")
        if any(view["clicked"] != view["active"] for view in views):
            raise RuntimeError("A dashboard tab did not become active")
        if len(languages["options"]) != 4 or "हिन्दी" not in (languages["selected"] or ""):
            raise RuntimeError("Language selector did not expose or apply all four modes")
        if languages["diagnostics"] or languages["technicalTagsVisible"]:
            raise RuntimeError("Technical provider diagnostics remain visible in the farmer UI")
        if not voice["orb"] or client.runtime_errors:
            raise RuntimeError("Voice activation or browser runtime check failed")
    finally:
        if client is not None:
            client.close()
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    main()
