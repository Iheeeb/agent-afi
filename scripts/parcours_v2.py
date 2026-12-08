"""Parcours complet de la nouvelle interface (/v2) dans Edge sans fenêtre (protocole DevTools, comme parcours_ui.py).

connexion -> question -> voix -> réponse -> palette -> historique -> thème -> déconnexion ; 0 erreur console, 0 violation CSP.
Usage : python scripts/parcours_v2.py [url] [largeur] [dossier_captures]
Micro simulé par Edge (--use-fake-device-for-media-stream) : un bip, donc « aucun texte » attendu. Comptes FICTIFS.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

sys.path.insert(0, os.path.dirname(__file__))
from capture_ui import EDGE, Page  # noqa: E402

# Saisie compatible React : setter natif + événement input. Clic par sélecteur ou par libellé ARIA.
AIDES = """
window.setv = (sel, v) => { const el = document.querySelector(sel);
  const proto = el.tagName === 'SELECT' ? HTMLSelectElement : el.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement;
  Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(el, v);
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', {bubbles: true})); };
window.btn = (lab) => [...document.querySelectorAll('button')].find(b => b.offsetParent !== null &&
  ((b.getAttribute('aria-label') || '').startsWith(lab) || b.textContent.trim().startsWith(lab)));
window.__csp = []; document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.violatedDirective));
"""


def attendre(page, expr, s=90):
    for _ in range(int(s * 4)):
        if page.js(expr):
            return True
        time.sleep(0.25)
    return False


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001/v2/"
    largeur = int(sys.argv[2]) if len(sys.argv) > 2 else 1440
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    profil = tempfile.mkdtemp()
    exe = next(p for p in EDGE if os.path.exists(p))
    proc = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=9335", f"--user-data-dir={profil}",
                             "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                             f"--window-size={largeur},900", "about:blank"])
    res = []

    def ok(nom, cond, detail=""):
        res.append((nom, bool(cond), detail))
        print(("OK  " if cond else "KO  ") + nom + (f" ({detail})" if detail else ""), flush=True)

    def shot(nom):
        if out:
            page.shot(out / f"{largeur}-{nom}.png")

    try:
        for _ in range(50):
            try:
                ws_url = next(t["webSocketDebuggerUrl"] for t in json.load(urllib.request.urlopen("http://127.0.0.1:9335/json"))
                              if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        with connect(ws_url, max_size=None) as ws:
            page = Page(ws)
            page.cmd("Page.enable")
            page.cmd("Runtime.enable")
            page.cmd("Page.addScriptToEvaluateOnNewDocument", source=AIDES)
            page.cmd("Emulation.setDeviceMetricsOverride", width=largeur, height=900, deviceScaleFactor=1, mobile=largeur < 700)
            page.cmd("Page.navigate", url=url)
            time.sleep(1.5)
            page.js("fetch('/api/logout', {method: 'POST'})")
            page.cmd("Page.navigate", url=url)
            ok("écran de connexion", attendre(page, "!!document.querySelector('#login-mdp') && document.querySelector('#login-user').options.length > 0", 15))
            shot("1-connexion")
            mdp = json.dumps(os.environ["AFI_DEMO_MDP"])
            page.js(f"setv('#login-user', 'agent_marches'); setv('#login-mdp', {mdp}); btn('Se connecter').click()")
            ok("connexion", attendre(page, "!!document.querySelector('#saisie')", 15))
            ok("accueil : 4 cas de démo", page.js("[...document.querySelectorAll('main section li button')].length") == 4)
            shot("2-accueil")
            q = "Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?"
            page.js(f"setv('#saisie', {json.dumps(q)})")
            page.js("btn('Envoyer').click()")
            t0 = time.time()
            ok("réponse affichée", attendre(page, "document.querySelectorAll('main article').length >= 1", 90), f"{time.time() - t0:.1f} s")
            ok("réponse sans erreur", not page.js("!!document.querySelector('main [role=alert]')"))
            ok("étiquette juridique en clair", page.js("/Base légale|Contractuel|Interne AFI|Recommandation/.test(document.querySelector('main article').textContent)"))
            page.js("btn('Détails') && btn('Détails').click()")
            ok("bouton Détails : agent, langue, temps", attendre(page, "/Agent :.*Langue :.*Temps :/s.test(document.querySelector('main article dl')?.textContent || '')", 3))
            shot("3-reponse")
            page.js("btn('Dicter').click()")
            ok("micro : enregistrement", attendre(page, "btn('Arrêter')?.getAttribute('aria-pressed') === 'true' && document.body.textContent.includes('Enregistrement')", 10))
            time.sleep(2.5)
            shot("4-micro")
            page.js("btn('Arrêter').click()")
            ok("micro : transcription puis retour", attendre(page, "!!btn('Dicter') && !btn('Dicter').disabled && !document.body.textContent.includes('Transcription locale en cours')", 60),
               page.js("[...document.querySelectorAll('[role=status]')].map(e => e.textContent).join(' | ').slice(0, 120)"))
            page.cmd("Input.dispatchKeyEvent", type="keyDown", key="k", code="KeyK", modifiers=2, windowsVirtualKeyCode=75)
            ok("palette Ctrl+K", attendre(page, "!!document.querySelector('[aria-label=\"Palette de commandes\"]')", 5),
               f"{page.js('document.querySelectorAll(\"[role=option]\").length')} entrées")
            shot("5-palette")
            page.cmd("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
            ok("palette fermée par Échap", attendre(page, "!document.querySelector('[aria-label=\"Palette de commandes\"]')", 5))
            if largeur < 1024:
                page.js("btn('Ouvrir les conversations').click()")
                time.sleep(0.6)
            liste = "[...document.querySelectorAll('nav[aria-label=Conversations] li button')]"
            ok("historique : conversation listée", attendre(page, f"{liste}.some(b => b.textContent.startsWith({json.dumps(q[:20])}))", 10))
            shot("6-historique")
            page.js("btn('Nouvelle conversation').click()")
            time.sleep(0.5)
            if largeur < 1024:
                page.js("btn('Ouvrir les conversations').click()")
                time.sleep(0.6)
            page.js(f"{liste}.find(b => b.textContent.startsWith({json.dumps(q[:20])})).click()")
            ok("historique : conversation rouverte", attendre(page, "document.querySelectorAll('main article').length >= 1", 10))
            avant = page.js("document.documentElement.dataset.theme")
            page.js("btn('Passer au thème').click()")
            ok("bascule du thème", page.js("document.documentElement.dataset.theme") != avant, page.js("document.documentElement.dataset.theme"))
            shot("7-theme")
            page.js("btn('Passer au thème').click()")
            page.js("btn('Se déconnecter').click()")
            ok("déconnexion", attendre(page, "!!document.querySelector('#login-mdp')", 10))
            ok("rien de l'utilisateur précédent à l'écran", not page.js("!!document.querySelector('nav[aria-label=Conversations]')"))
            ok("débordement horizontal nul", page.js("document.documentElement.scrollWidth <= innerWidth"))
            ok("0 violation CSP", not page.js("window.__csp.length"), f"{page.js('window.__csp')}")
            ok("0 erreur de console", not page.erreurs, f"{page.erreurs[:3]}")
    finally:
        proc.terminate()
        shutil.rmtree(profil, ignore_errors=True)
    print(f"PARCOURS {sum(r[1] for r in res)}/{len(res)} ({largeur} px)")


if __name__ == "__main__":
    main()
