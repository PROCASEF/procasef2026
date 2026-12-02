#!/usr/bin/env python3
"""
Prépare les données du web mapping à partir de :
  - bilan.geojson      (communes + statut "bilan", EPSG:32628)
  - Plan d'action Excel (échéancier par commune : 7 critères d'opérationnalisation)

Sorties (dans ce dossier) : communes.js, grappes.js, stats.js
Ce sont des fichiers .js (window.XXX = {...}) pour que index.html fonctionne
aussi en double-clic (file://), sans serveur.

Usage :
    python3 prepare_data.py bilan.geojson Plan_daction.xlsx [limite_grappe.geojson]
Dépendance : openpyxl
"""
import json, math, re, sys, unicodedata, difflib, collections, os
import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
SIMPLIFY_M = 12      # tolérance de simplification (mètres)
DEC = 5              # décimales en degrés (~1 m)

# ---------- utilitaires ----------
def norm(s):
    s = unicodedata.normalize('NFD', str(s))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]', '', s.lower())

def utm28n_to_lonlat(x, y):
    """Inverse UTM (WGS84), zone 28N, méridien central -15°."""
    a, f = 6378137.0, 1 / 298.257223563
    k0, lon0 = 0.9996, math.radians(-15)
    e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    x -= 500000.0
    M = y / k0
    mu = M / (a * (1 - e2/4 - 3*e2**2/64 - 5*e2**3/256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3*e1/2 - 27*e1**3/32) * math.sin(2*mu)
            + (21*e1**2/16 - 55*e1**4/32) * math.sin(4*mu)
            + (151*e1**3/96) * math.sin(6*mu)
            + (1097*e1**4/512) * math.sin(8*mu))
    s, c, t = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    N1 = a / math.sqrt(1 - e2 * s*s)
    T1, C1 = t*t, ep2 * c*c
    R1 = a * (1 - e2) / (1 - e2 * s*s) ** 1.5
    D = x / (N1 * k0)
    lat = phi1 - (N1 * t / R1) * (D**2/2 - (5 + 3*T1 + 10*C1 - 4*C1**2 - 9*ep2) * D**4/24
          + (61 + 90*T1 + 298*C1 + 45*T1**2 - 252*ep2 - 3*C1**2) * D**6/720)
    lon = lon0 + (D - (1 + 2*T1 + C1) * D**3/6
          + (5 - 2*C1 + 28*T1 - 3*C1**2 + 8*ep2 + 24*T1**2) * D**5/120) / c
    return math.degrees(lon), math.degrees(lat)

def dp(points, tol):
    """Douglas-Peucker itératif."""
    if len(points) < 3: return points
    keep = [False] * len(points); keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = points[i], points[j]
        dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy)
        dmax, idx = 0, None
        for k in range(i + 1, j):
            px, py = points[k]
            d = (math.hypot(px - x1, py - y1) if L == 0
                 else abs(dy * (px - x1) - dx * (py - y1)) / L)
            if d > dmax: dmax, idx = d, k
        if idx is not None and dmax > tol:
            keep[idx] = True; stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(points, keep) if k]

def to_ll(points):
    out = []
    for x, y in points:
        lo, la = utm28n_to_lonlat(x, y)
        out.append([round(lo, DEC), round(la, DEC)])
    return out

def simplify_ring(ring, tol):
    r = dp([tuple(p) for p in ring[:-1]] + [tuple(ring[0])], tol)
    if len(r) < 4:  # garde un anneau valide
        r = [tuple(p) for p in ring]
    return r

# ---------- critères ----------
def yes(v):
    return v is not None and str(v).strip().lower().startswith('oui')

CRITERES = [  # (clé, libellé court, fonction)
    ('reception', 'Réception du bureau',    lambda r: r[7] == 'Réceptionné'),
    ('mobilier',  'Mobilier de bureau',     lambda r: r[8] == 'Livré'),
    ('materiel',  'Matériel informatique',  lambda r: r[9] == 'Livré'),
    ('internet',  'Internet',               lambda r: yes(r[10]) or 'star link' in str(r[10] or '').lower() and yes(r[10])),
    ('electricite', 'Électricité',          lambda r: yes(r[12])),
    ('sifcom',    'Déploiement du SIFCOM',  lambda r: r[14] == 'déployé'),
    ('donnees',   'Intégration des données',lambda r: r[15] == 'Données intégrées'),
]
GRAPPES = {  # libellé normalisé -> libellé propre
    'valleedufleuvesenegaletferlo': 'Vallée du fleuve et Ferlo',
    'valleedufleuvesenegalferlo': 'Vallée du fleuve et Ferlo',
    'bassinarachidier': 'Bassin arachidien',
    'casamancenaturelle': 'Casamance naturelle',
    'granddakar': 'Grand Dakar',
    'boundou': 'Boundou',
}
def grappe_label(s):
    n = norm(s or '')
    for k, v in GRAPPES.items():
        if n.startswith(k[:8]): return v
    return None

STATUTS = {'Operationnelles': 'operationnelle', 'partiellement Operationnelles': 'partielle',
           'Non Operationnelles': 'non_operationnelle', 'Non Construit': 'non_construit'}

def main(bilan_path, xlsx_path):
    bil = json.load(open(bilan_path, encoding='utf-8'))
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    rows = [r for r in wb.worksheets[0].iter_rows(min_row=2, values_only=True) if r[5]]

    # --- rapprochement Excel <-> géométries (nom exact, région en cas d'homonymes, puis approx.) ---
    feats = bil['features']
    unused = list(range(len(rows)))
    match = {}
    def key(i): return norm(rows[i][5])
    def pick(cands, p):
        c2 = [i for i in cands if norm(rows[i][1]) == norm(p['REGION'])]
        return c2[0] if c2 else None
    for names in (('NOM_COMMUN',), ('Commune',)):
        for fi, f in enumerate(feats):
            if fi in match: continue
            p = f['properties']
            if not p[names[0]]: continue
            i = pick([i for i in unused if key(i) == norm(p[names[0]])], p)
            if i is not None: match[fi] = i; unused.remove(i)
    for fi, f in enumerate(feats):
        if fi in match: continue
        p = f['properties']; k = norm(p['NOM_COMMUN'] or p['Commune'])
        pool = [i for i in unused if norm(rows[i][1]) == norm(p['REGION'])] or unused
        best = difflib.get_close_matches(k, [key(i) for i in pool], n=1, cutoff=0.6)
        if best:
            i = [i for i in pool if key(i) == best[0]][0]
            match[fi] = i; unused.remove(i)
            print(f'  rapprochement approx. : {p["NOM_COMMUN"]!r} ~ {rows[i][5]!r}')
    print('géométries sans ligne Excel :', [feats[i]['properties']['Commune'] for i in range(len(feats)) if i not in match])
    print('lignes Excel sans géométrie :', [rows[i][5] for i in unused])

    # grappe de repli (fichier limite_grappe) pour les lignes Excel sans grappe
    fallback, lim_feats = {}, []
    if len(sys.argv) > 3:
        lim_feats = json.load(open(sys.argv[3], encoding='utf-8'))['features']
        for f in lim_feats:
            q = f['properties']; fallback[q['OBJECTID_1']] = grappe_label(q['Grappe'])

    out_feats, edges, grappe_of = [], collections.Counter(), {}
    for fi, f in enumerate(feats):
        p = f['properties']; r = rows[match[fi]] if fi in match else None
        crit = {k: bool(fn(r)) for k, _, fn in CRITERES} if r else {k: False for k, _, _ in CRITERES}
        n = sum(crit.values())
        statut = STATUTS[p['bilan']]
        # Règle « 7/7 critères » : une commune n'est opérationnelle que si les 7 critères sont remplis
        if statut == 'operationnelle' and n < 7: statut = 'partielle'
        grappe = grappe_label(r[0]) if r and r[0] else None
        if not grappe:  # ligne Excel sans grappe : on reprend celle du fichier limite_grappe
            grappe = fallback.get(p['OBJECTID_1'])
        grappe_of[fi] = grappe
        # géométrie
        polys, geom_ll = f['geometry']['coordinates'], []
        for poly in polys:
            rings = [to_ll(simplify_ring(ring, SIMPLIFY_M)) for ring in poly]
            geom_ll.append(rings)
            for ring in poly:
                for a, b in zip(ring, ring[1:]):
                    edges[(tuple(sorted([tuple(a), tuple(b)])))] += 0  # init
        props = {
            'commune': (p['Commune'] or p['NOM_COMMUN']).strip(),
            'region': (p['REGION'] or '').title(), 'departement': (p['DEPT_12'] or '').title(),
            'arrondissement': (p['ARRONDISSE'] or '').replace('AR. ', '').title(),
            'grappe': grappe, 'statut': statut, 'nb_criteres': n if statut != 'non_construit' else None,
            'criteres': crit if statut != 'non_construit' else None,
            'travaux': r[6] if r else None,
            'internet': (str(r[10]).strip() if r and r[10] else None),
            'electricite': (str(r[12]).strip() if r and r[12] else None),
            'donnees': (str(r[15]).strip() if r and r[15] else None),
            'commentaire': (str(r[18]).strip() if r and r[18] else None),
        }
        out_feats.append({'type': 'Feature', 'properties': props,
                          'geometry': {'type': 'MultiPolygon', 'coordinates': geom_ll}})

    # --- limites de grappes : dissolution du fichier limite_grappe (champ Grappe) ---
    # on garde les arêtes extérieures ou séparant deux grappes différentes
    src = lim_feats or feats
    edge_owner = collections.defaultdict(list)
    cent = collections.defaultdict(list)
    for f in src:
        q = f['properties']; g = grappe_label(q.get('Grappe')) if lim_feats else grappe_of[feats.index(f)]
        xs, ys = [], []
        for poly in f['geometry']['coordinates']:
            for ring in poly:
                for a_, b_ in zip(ring, ring[1:]):
                    edge_owner[tuple(sorted([tuple(a_), tuple(b_)]))].append(g)
            xs += [pt[0] for pt in poly[0]]; ys += [pt[1] for pt in poly[0]]
        cent[g].append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
    border = [e for e, own in edge_owner.items() if len(own) == 1 or (len(own) == 2 and own[0] != own[1])]
    # étiquette : centre de la commune la plus proche du barycentre de la grappe (donc à l'intérieur)
    labels = []
    for g, pts in cent.items():
        mx, my = sum(p_[0] for p_ in pts) / len(pts), sum(p_[1] for p_ in pts) / len(pts)
        cx, cy = min(pts, key=lambda p_: (p_[0] - mx) ** 2 + (p_[1] - my) ** 2)
        lo, la = utm28n_to_lonlat(cx, cy)
        labels.append({'nom': g, 'lng': round(lo, 4), 'lat': round(la, 4), 'communes': len(pts)})
    adj = collections.defaultdict(list)
    for i, (a, b) in enumerate(border): adj[a].append(i); adj[b].append(i)
    used, lines = set(), []
    def walk(start_pt, ei):
        pts = [start_pt]; cur = start_pt
        while True:
            used.add(ei); a, b = border[ei]; nxt = b if a == cur else a
            pts.append(nxt); cur = nxt
            nxt_edges = [e for e in adj[cur] if e not in used]
            if len(adj[cur]) != 2 or not nxt_edges: break
            ei = nxt_edges[0]
        return pts
    for pt, es in adj.items():
        if len(es) != 2:
            for e in es:
                if e not in used: lines.append(walk(pt, e))
    for e in range(len(border)):
        if e not in used: lines.append(walk(border[e][0], e))
    g_lines = [to_ll(dp(l, SIMPLIFY_M)) for l in lines]
    grappes_geo = {'limites': {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'MultiLineString', 'coordinates': g_lines}}]},
        'labels': labels}

    # --- statistiques ---
    P = [f['properties'] for f in out_feats]
    order = ['Grand Dakar', 'Bassin arachidien', 'Vallée du fleuve et Ferlo', 'Casamance naturelle', 'Boundou']
    def count(sub): 
        c = collections.Counter(p['statut'] for p in sub)
        return {'communes': len(sub), 'operationnelle': c['operationnelle'], 'partielle': c['partielle'],
                'non_operationnelle': c['non_operationnelle'], 'non_construit': c['non_construit']}
    base = [p for p in P if p['statut'] != 'non_construit']
    crit_stats = [{'cle': k, 'libelle': l, 'valeur': sum(1 for p in base if p['criteres'][k]), 'base': len(base)}
                  for k, l, _ in CRITERES]
    stats = {'national': count(P), 'base_analyse': len(base),
             'grappes': [dict(nom=g, **count([p for p in P if p['grappe'] == g])) for g in order],
             'criteres': crit_stats, 'date': '12 novembre 2026'}
    print(json.dumps(stats, ensure_ascii=False, indent=1))

    def dump(name, var, obj):
        with open(os.path.join(HERE, name), 'w', encoding='utf-8') as fh:
            fh.write(f'window.{var} = ' + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + ';\n')
    dump('communes.js', 'DATA_COMMUNES', {'type': 'FeatureCollection', 'features': out_feats})
    trace = os.path.join(HERE, 'limites_grappes_trace.json')
    if os.path.exists(trace):   # limites « territoire entier » tracées par trace_limites.py
        grappes_geo = json.load(open(trace, encoding='utf-8'))
    dump('grappes.js', 'DATA_GRAPPES', grappes_geo)
    dump('stats.js', 'DATA_STATS', stats)

if __name__ == '__main__':
    main(*sys.argv[1:3])
