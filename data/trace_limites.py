#!/usr/bin/env python3
"""
Reconstitue les LIMITES DE GRAPPES « comme sur la carte QGIS de référence ».

Les fichiers GeoJSON ne contiennent que les 138 communes de la 1re phase ; or la carte de référence
(source/carte_bilan_reference.jpg) délimite le territoire entier de chaque grappe. Ce script :
  1. cale l'image sur les coordonnées UTM 28N en la superposant aux 138 communes (IoU ~ 0,9) ;
  2. isole le territoire de chaque grappe (zone fermée par le trait noir) ;
  3. vectorise son contour et le reprojette en WGS84 ;
  4. écrit limites_grappes_trace.json, repris par prepare_data.py pour produire grappes.js.

Précision : ~200 m (résolution de l'image). Pour un tracé exact, exporter depuis QGIS la couche
des grappes (polygones régions/départements dissous par grappe) et la substituer.

Usage : python3 trace_limites.py source/carte_bilan_reference.jpg source/limite_grappe.geojson
Dépendances : opencv-python, numpy, scipy
"""
import sys, os, json, math, collections
import cv2, numpy as np
from scipy.optimize import minimize
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prepare_data import utm28n_to_lonlat, grappe_label

HERE = os.path.dirname(os.path.abspath(__file__))
F = 0.5                      # échelle de travail de l'image
LINE_HALF = 5                # demi-épaisseur du trait noir (px à F)
SIMPLIFY_PX = 1.2

def main(img_path, lim_path):
    big = cv2.imread(img_path)
    im = cv2.resize(big, None, fx=F * 8000 / big.shape[1], fy=F * 8000 / big.shape[1], interpolation=cv2.INTER_AREA)
    H, W = im.shape[:2]
    feats = json.load(open(lim_path, encoding='utf-8'))['features']
    polys = [(grappe_label(f['properties']['Grappe']), f['properties']['NOM_COMMUN'], [np.array(r) for r in p])
             for f in feats for p in f['geometry']['coordinates']]

    # --- 1. calage : superposition des communes sur les pixels colorés ---
    sm = cv2.resize(im, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA); h, w = sm.shape[:2]
    hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)
    mask = ((hsv[..., 1] > 120) & (hsv[..., 2] > 90)); mask[:int(.45 * h), int(.72 * w):] = False
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    def raster(s, tx, ty, hh, ww):
        m = np.zeros((hh, ww), np.uint8)
        for _, _, p in polys:
            for k, r in enumerate(p):
                pts = np.stack([(r[:, 0] - 300000) * s + tx, -(r[:, 1] - 1500000) * s + ty], 1).round().astype(np.int32)
                cv2.fillPoly(m, [pts], 1 if k == 0 else 0)
        return m.astype(bool)
    allp = np.vstack([p[0] for _, _, p in polys]); ys, xs = np.nonzero(mask)
    s0 = ((xs.max() - xs.min()) / np.ptp(allp[:, 0]) + (ys.max() - ys.min()) / np.ptp(allp[:, 1])) / 2
    t0 = [s0, xs.min() - (allp[:, 0].min() - 300000) * s0, ys.min() + (allp[:, 1].max() - 1500000) * s0]
    cost = lambda v: -float((raster(*v, h, w) & mask).sum()) / float((raster(*v, h, w) | mask).sum())
    sol = minimize(cost, t0, method='Nelder-Mead', options={'xatol': 1e-6, 'fatol': 1e-5,
                   'initial_simplex': [t0, [t0[0] * 1.01, t0[1], t0[2]], [t0[0], t0[1] + 8, t0[2]], [t0[0], t0[1], t0[2] + 8]]})
    print(f'calage : IoU = {-sol.fun:.3f}')
    k = W / w                                  # passage de l'échelle de calage à l'échelle de travail
    s, tx, ty = sol.x[0] * k, sol.x[1] * k, sol.x[2] * k

    # --- 2. territoires = zones non noires fermées par le trait ---
    black = (im.max(axis=2) < 80).astype(np.uint8)
    fx = W / 2295
    inner = np.zeros_like(black); inner[int(70 * fx):int(1590 * fx), int(66 * fx):int(2231 * fx)] = 1
    black = cv2.morphologyEx(black & inner, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    _, lab = cv2.connectedComponents((1 - black).astype(np.uint8), connectivity=4)
    votes = collections.defaultdict(collections.Counter)
    for g, name, p in polys:
        m = np.zeros((H, W), np.uint8); r = p[0]
        pts = np.stack([(r[:, 0] - 300000) * s + tx, -(r[:, 1] - 1500000) * s + ty], 1).round().astype(np.int32)
        cv2.fillPoly(m, [pts], 1); x, y, bw, bh = cv2.boundingRect(pts)
        d = cv2.distanceTransform(m[y:y + bh, x:x + bw], cv2.DIST_L2, 3); yy, xx = np.unravel_index(d.argmax(), d.shape)
        votes[g][int(lab[y + yy, x + xx])] += 1

    # --- 3. vectorisation ---
    def to_ll(px, py):
        e = (px - tx) / s + 300000; n = 1500000 - (py - ty) / s
        lo, la = utm28n_to_lonlat(e, n); return [round(lo, 5), round(la, 5)]
    lines, labels = [], []
    for g, cnt in votes.items():
        cid = cnt.most_common(1)[0][0]
        print(f'{g}: composante {cid} ({cnt[cid]}/{sum(cnt.values())} communes)')
        m = (lab == cid).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))        # efface le texte des étiquettes
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * LINE_HALF + 1,) * 2))  # jusqu'à l'axe du trait
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c in cs:
            if cv2.contourArea(c) < 400: continue
            c = cv2.approxPolyDP(c, SIMPLIFY_PX, True)[:, 0, :]
            ring = [to_ll(x, y) for x, y in c]; lines.append(ring + [ring[0]])
        d = cv2.distanceTransform(m, cv2.DIST_L2, 5); yy, xx = np.unravel_index(d.argmax(), d.shape)
        lo, la = to_ll(xx, yy)
        labels.append({'nom': {'Vallée du fleuve et Ferlo': 'Vallée du fleuve et Ferlo'}.get(g, g), 'lng': lo, 'lat': la})
    out = {'limites': {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'MultiLineString', 'coordinates': lines}}]}, 'labels': labels}
    json.dump(out, open(os.path.join(HERE, 'limites_grappes_trace.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(len(lines), 'contours ;', sum(len(l) for l in lines), 'points')

if __name__ == '__main__':
    main(*sys.argv[1:3])
