"""Captures d'écran de l'interface (Edge ou Chrome headless, protocole DevTools), sans dépendance nouvelle.

Usage : uv run python scripts/capture_ui.py <dossier_sortie> [url] [largeur]
Pour chaque langue (fr, ar) : page d'accueil, puis une conversation de démonstration (questions envoyées par
l'interface elle-même), puis capture. Sert à vérifier le rendu (charte, RTL, responsive) hors navigateur interactif.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
from websockets.sync.client import connect

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
QUESTIONS = {
    "fr": ["Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?", "attribue le marché"],
    "ar": ["صفقة أشغال بقيمة 350 ألف دينار، هل تخضع للإجراءات المبسطة؟", "اسند الصفقة"],
}
if os.environ.get("CAPTURE_QUESTIONS"):  # ex. '{"fr": ["question 1", "question 2"]}'
    QUESTIONS = json.loads(os.environ["CAPTURE_QUESTIONS"])


class Page:
    def __init__(self, ws):
        self.ws, self.n, self.erreurs = ws, 0, []

    def cmd(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                return msg.get("result", {})
            if msg.get("method") == "Runtime.exceptionThrown":  # erreurs de la console : comptées pour le rapport
                self.erreurs.append(msg["params"]["exceptionDetails"].get("text", "exception"))
            elif msg.get("method") == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
                self.erreurs.append(str(msg["params"].get("args", [{}])[0].get("value", "console.error")))

    def js(self, expr):
        return self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True).get("result", {}).get("value")

    def shot(self, path: Path):
        path.write_bytes(base64.b64decode(self.cmd("Page.captureScreenshot", format="png")["data"]))


def main() -> None:
    out = Path(sys.argv[1])
    url = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000/"
    width = int(sys.argv[3]) if len(sys.argv) > 3 else 1280
    out.mkdir(parents=True, exist_ok=True)
    exe = next(e for e in EDGE if Path(e).exists())
    profile = tempfile.mkdtemp()
    proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--remote-debugging-port=9333",
                             f"--user-data-dir={profile}", f"--window-size={width},860", "about:blank"])
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json"))
                ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        with connect(ws_url, max_size=None) as ws:
            page = Page(ws)
            page.cmd("Page.enable")
            page.cmd("Runtime.enable")
            theme = os.environ.get("CAPTURE_THEME", "")  # light | dark : thème forcé pour la capture
            page.cmd("Emulation.setDeviceMetricsOverride", width=width, height=860, deviceScaleFactor=1, mobile=width < 700)
            page.cmd("Page.navigate", url=f"{url}?lang=fr")
            time.sleep(2)
            page.shot(out / f"connexion_{width}.png")
            mdp = os.environ["AFI_DEMO_MDP"]  # comptes FICTIFS (docs/securite.md)
            page.js(f"fetch('/api/login', {{method: 'POST', headers: {{'Content-Type': 'application/json'}}, "
                    f"body: JSON.stringify({{user_id: 'agent_marches', mot_de_passe: {json.dumps(mdp)}}})}}).then(r => r.status)")
            for lang, questions in QUESTIONS.items():
                page.cmd("Page.navigate", url=f"{url}?lang={lang}")
                time.sleep(2)
                page.js("localStorage.clear()")
                if theme:
                    page.js(f"localStorage.setItem('afi.theme', JSON.stringify('{theme}'))")
                page.cmd("Page.navigate", url=f"{url}?lang={lang}")
                time.sleep(2)
                page.shot(out / f"{lang}_{width}{'_' + theme if theme else ''}_accueil.png")
                for q in questions:
                    page.js(f"send({json.dumps(q)})")
                    for _ in range(60):
                        if not page.js("busy"):
                            break
                        time.sleep(0.5)
                page.js("document.querySelectorAll('details').forEach(d => d.open = false)")
                time.sleep(1)
                page.shot(out / f"{lang}_{width}{'_' + theme if theme else ''}_conversation.png")
            print(f"ERREURS_CONSOLE {len(page.erreurs)} {page.erreurs[:3]}")
    finally:
        proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)
    print("\n".join(str(p) for p in sorted(out.glob(f"*_{width}_*.png"))))


if __name__ == "__main__":
    main()
