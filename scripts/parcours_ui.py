"""Parcours complet dans Edge sans fenêtre : connexion -> question -> voix -> réponse -> historique -> déconnexion.

Usage : uv run python scripts/parcours_ui.py [url] [largeur]
Vérifie aussi : 0 erreur de console, aucun bouton visible sans action (« bouton mort »), palette Ctrl+K, thème.
Micro simulé par Edge (--use-fake-device-for-media-stream) : un bip, donc « aucune parole » attendu.
Comptes FICTIFS (docs/securite.md).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

from websockets.sync.client import connect

sys.path.insert(0, os.path.dirname(__file__))
from capture_ui import EDGE, Page  # noqa: E402


def attendre(page, expr, s=90):
    for _ in range(int(s * 4)):
        if page.js(expr):
            return True
        time.sleep(0.25)
    return False


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
    largeur = int(sys.argv[2]) if len(sys.argv) > 2 else 1440
    profil = tempfile.mkdtemp()
    exe = next(p for p in EDGE if os.path.exists(p))
    proc = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=9334", f"--user-data-dir={profil}",
                             "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                             f"--window-size={largeur},900", "about:blank"])
    res = []

    def ok(nom, cond, detail=""):
        res.append((nom, bool(cond), detail))
        print(("OK  " if cond else "KO  ") + nom + (f" ({detail})" if detail else ""), flush=True)

    try:
        for _ in range(50):
            try:
                ws_url = next(t["webSocketDebuggerUrl"] for t in json.load(urllib.request.urlopen("http://127.0.0.1:9334/json"))
                              if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        with connect(ws_url, max_size=None) as ws:
            page = Page(ws)
            page.cmd("Page.enable")
            page.cmd("Runtime.enable")
            page.cmd("Emulation.setDeviceMetricsOverride", width=largeur, height=900, deviceScaleFactor=1, mobile=largeur < 700)
            page.cmd("Page.navigate", url=url)
            time.sleep(2)
            page.js("localStorage.clear(); fetch('/api/logout', {method: 'POST'})")
            page.cmd("Page.navigate", url=url)
            ok("écran de connexion", attendre(page, "!document.querySelector('#login').hidden", 10))
            mdp = json.dumps(os.environ["AFI_DEMO_MDP"])
            page.js(f"document.querySelector('#login-user').value='agent_marches'; document.querySelector('#login-mdp').value={mdp};"
                    "document.querySelector('#login-form').requestSubmit()")
            ok("connexion", attendre(page, "document.querySelector('#login').hidden", 10))
            q = "Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?"
            page.js(f"document.querySelector('#saisie').value={json.dumps(q)}; document.querySelector('#envoyer').click()")
            t0 = time.time()
            ok("réponse affichée", attendre(page, "!busy && document.querySelectorAll('.msg.bot .md').length >= 1", 90),
               f"{time.time() - t0:.1f} s")
            ok("réponse sans erreur", not page.js("!!document.querySelector('.msg.bot [role=alert]')"))
            page.js("document.querySelector('#micro').click()")
            ok("micro : enregistrement", attendre(page, "!document.querySelector('#micetat').hidden && "
                                                         "document.querySelector('#micro').getAttribute('aria-pressed')==='true'", 10))
            time.sleep(2.5)
            page.js("document.querySelector('#micro').click()")
            ok("micro : transcription puis retour", attendre(page, "!document.querySelector('#micro').disabled && "
                                                                   "document.querySelector('#micetat').hidden", 60),
               page.js("document.querySelector('#toast').textContent"))
            page.cmd("Input.dispatchKeyEvent", type="keyDown", key="k", code="KeyK", modifiers=2, windowsVirtualKeyCode=75)
            ok("palette Ctrl+K", attendre(page, "!document.querySelector('#palette-fond').hidden", 5),
               f"{page.js('document.querySelectorAll(\"#palette-liste li\").length')} entrées")
            page.cmd("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
            ok("palette fermée par Échap", attendre(page, "document.querySelector('#palette-fond').hidden", 5))
            ok("historique : conversation listée", attendre(page, "[...document.querySelectorAll('#convs .conv-titre')]"
                                                                  f".some(b => b.textContent.startsWith({json.dumps(q[:20])}))", 10))
            page.js("document.querySelector('#nouvelle').click()")
            page.js("document.querySelector('#convs .conv-titre').click()")
            ok("historique : conversation rouverte", attendre(page, "document.querySelectorAll('.msg.bot').length >= 1", 10))
            avant = page.js("document.querySelector('#theme').getAttribute('aria-pressed')")
            page.js("document.querySelector('#theme').click()")
            ok("bascule du thème", page.js("document.querySelector('#theme').getAttribute('aria-pressed')") != avant,
               page.js("document.documentElement.dataset.theme"))
            page.js("document.querySelector('#theme').click()")
            morts = page.cmd("Runtime.evaluate", includeCommandLineAPI=True, returnByValue=True, expression="""
              [...document.querySelectorAll('button')].filter(b => b.offsetParent !== null && b.type !== 'submit')
                .filter(b => !Object.keys(getEventListeners(b)).length).map(b => b.id || b.textContent.trim().slice(0, 20))
            """)["result"].get("value")
            ok("aucun bouton mort", not morts, f"{morts}")
            page.js("document.querySelector('#deconnexion').click()")
            ok("déconnexion", attendre(page, "!document.querySelector('#login').hidden", 10))
            ok("rien de l'utilisateur précédent à l'écran", page.js("document.querySelectorAll('#convs .conv').length === 0"))
            ok("0 erreur de console", not page.erreurs, f"{page.erreurs[:3]}")
    finally:
        proc.terminate()
        shutil.rmtree(profil, ignore_errors=True)
    print(f"PARCOURS {sum(r[1] for r in res)}/{len(res)} ({largeur} px)")


if __name__ == "__main__":
    main()
