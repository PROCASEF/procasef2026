#!/usr/bin/env python3
"""Télécharge Leaflet (JS, CSS et images) dans lib/leaflet/ pour que la carte
fonctionne sans dépendre d'un CDN.

Usage :  python3 fetch_leaflet.py            (Leaflet 1.9.4 par défaut)
         python3 fetch_leaflet.py 1.9.4
Ne nécessite que la bibliothèque standard de Python.
"""
import os, sys, urllib.request

VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.9.4"
DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", "leaflet")
FILES = [
    "leaflet.css", "leaflet.js",
    "images/layers.png", "images/layers-2x.png",
    "images/marker-icon.png", "images/marker-icon-2x.png", "images/marker-shadow.png",
]
BASES = [  # miroirs essayés dans l'ordre
    "https://unpkg.com/leaflet@{v}/dist/{f}",
    "https://cdn.jsdelivr.net/npm/leaflet@{v}/dist/{f}",
    "https://cdnjs.cloudflare.com/ajax/libs/leaflet/{v}/{f}",
]

def download(rel):
    last = None
    for base in BASES:
        url = base.format(v=VERSION, f=rel)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return url, r.read()
        except Exception as e:  # essaie le miroir suivant
            last = e
    raise RuntimeError(f"Échec du téléchargement de {rel} : {last}")

def main():
    for rel in FILES:
        url, data = download(rel)
        path = os.path.join(DEST, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        print(f"OK  {rel:30s} {len(data):>8d} octets  <- {url}")
    print(f"\nLeaflet {VERSION} installé dans {DEST}")

if __name__ == "__main__":
    main()
