/* Web mapping – Bureaux fonciers communaux (PROCASEF)
 * Données : window.DATA_COMMUNES, DATA_GRAPPES, DATA_STATS (dossier data/)
 */
(function () {
  'use strict';

  // ---------- Configuration ----------
  var STATUTS = {
    operationnelle:     { label: 'Opérationnelles',                color: '#3f9e2f', sub: '7/7 critères' },
    partielle:          { label: 'Partiellement opérationnelles',  color: '#f7a600', sub: '4 à 6 critères' },
    non_operationnelle: { label: 'Non opérationnelles',            color: '#e2231a', sub: '0 à 3 critères' },
    non_construit:      { label: 'Bureaux non construits',         color: '#3b3b3b', sub: '' }
  };
  var ORDRE = ['operationnelle', 'partielle', 'non_operationnelle', 'non_construit'];
  var CRITERES = {
    reception: 'Réception du bureau', mobilier: 'Mobilier de bureau', materiel: 'Matériel informatique',
    internet: 'Internet', electricite: 'Électricité', sifcom: 'Déploiement du SIFCOM', donnees: 'Intégration des données'
  };

  var stats = window.DATA_STATS, communes = window.DATA_COMMUNES, grappesGeo = window.DATA_GRAPPES;

  // ---------- Utilitaires ----------
  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pct(v, base) { return (100 * v / base).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %'; }
  function level(p) { return p >= 70 ? 'lvl-hi' : (p >= 30 ? 'lvl-mid' : 'lvl-lo'); }

  // ---------- État ----------
  var state = { grappe: null, visible: { operationnelle: true, partielle: true, non_operationnelle: true, non_construit: true } };

  // ---------- Carte ----------
  var map = L.map('map', { zoomSnap: 0.25, minZoom: 5, maxZoom: 18 });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
  }).addTo(map);
  L.control.scale({ metric: true, imperial: false, position: 'bottomright' }).addTo(map);

  map.createPane('limites'); map.getPane('limites').style.zIndex = 450; map.getPane('limites').style.pointerEvents = 'none';

  function baseStyle(f) {
    var p = f.properties, on = state.visible[p.statut] && (!state.grappe || p.grappe === state.grappe);
    return {
      fillColor: STATUTS[p.statut].color, fillOpacity: on ? 0.82 : 0.0,
      color: '#fff', weight: on ? 0.9 : 0, opacity: on ? 1 : 0, interactive: on
    };
  }

  var communesLayer = L.geoJSON(communes, {
    style: baseStyle,
    onEachFeature: function (f, layer) {
      layer.bindTooltip(esc(f.properties.commune), { sticky: true, className: 'tip' });
      layer.bindPopup(function () { return popupHtml(f.properties); }, { maxWidth: 320 });
      layer.on('mouseover', function () { if (layer.options.interactive) { layer.setStyle({ weight: 2.5, color: '#111' }); layer.bringToFront(); limitesNoir.bringToFront(); } });
      layer.on('mouseout', function () { communesLayer.resetStyle(layer); });
    }
  }).addTo(map);

  // Limites des grappes : trait noir épais, avec un fin liseré blanc pour rester lisible sur le fond OSM
  var limStyle = { lineJoin: 'round', lineCap: 'round', fill: false };
  var limitesHalo = L.geoJSON(grappesGeo.limites, { pane: 'limites', interactive: false,
    style: Object.assign({ color: '#ffffff', weight: 6.5, opacity: 0.75 }, limStyle) });
  var limitesNoir = L.geoJSON(grappesGeo.limites, { pane: 'limites', interactive: false,
    style: Object.assign({ color: '#000000', weight: 3.5, opacity: 1 }, limStyle) });
  var limites = L.layerGroup([limitesHalo, limitesNoir]).addTo(map);

  // Noms des grappes (placés à l'intérieur de chaque grappe)
  var labelsLayer = L.layerGroup(grappesGeo.labels.map(function (g) {
    return L.marker([g.lat, g.lng], {
      interactive: false, keyboard: false, pane: 'limites',
      icon: L.divIcon({ className: 'grappe-name', html: '<span>' + esc(g.nom) + '</span>', iconSize: [0, 0] })
    });
  })).addTo(map);

  var bounds = communesLayer.getBounds();
  function fitAll() { map.fitBounds(bounds, { padding: [20, 20] }); }
  fitAll();

  // ---------- Popup ----------
  function popupHtml(p) {
    var s = STATUTS[p.statut];
    var h = '<div class="pop"><h4>' + esc(p.commune) + '</h4>' +
      '<div class="where">' + [p.arrondissement, p.departement, p.region].filter(Boolean).map(esc).join(' · ') +
      (p.grappe ? '<br>Grappe : ' + esc(p.grappe) : '') + '</div>' +
      '<span class="badge badge--' + p.statut + '" style="background:' + s.color + '">' + esc(s.label) + '</span>';
    if (p.statut === 'non_construit') {
      h += '<div>Bureau foncier non construit : critères non évalués.</div>';
    } else {
      var detail = { internet: p.internet, electricite: p.electricite, donnees: p.donnees };
      h += '<ul>';
      Object.keys(CRITERES).forEach(function (k) {
        var ok = p.criteres[k];
        h += '<li class="' + (ok ? 'y' : 'n') + '"><span class="mk">' + (ok ? '✓' : '✗') + '</span>' + esc(CRITERES[k]) +
          (detail[k] ? '<small>' + esc(detail[k]) + '</small>' : '') + '</li>';
      });
      h += '</ul><div class="score">' + p.nb_criteres + ' / 7 critères remplis</div>';
      if (p.travaux != null && p.travaux < 1) h += '<div class="note">Avancement des travaux : ' + Math.round(p.travaux * 100) + ' %</div>';
    }
    if (p.commentaire) h += '<div class="note">' + esc(p.commentaire) + '</div>';
    return h + '</div>';
  }

  // ---------- Filtres ----------
  function refresh() {
    communesLayer.setStyle(baseStyle);
    ORDRE.forEach(function (k) {
      var el = document.querySelector('[data-kpi="' + k + '"]'); if (el) el.classList.toggle('is-off', !state.visible[k]);
      var cb = document.querySelector('#legend input[data-s="' + k + '"]'); if (cb) cb.checked = state.visible[k];
    });
    Array.prototype.forEach.call(document.querySelectorAll('#grappes tbody tr'), function (tr) {
      tr.classList.toggle('is-active', tr.dataset.g === state.grappe);
    });
  }

  function selectGrappe(name) {
    state.grappe = (state.grappe === name) ? null : name;
    refresh();
    if (state.grappe) {
      var b = L.latLngBounds([]);
      communesLayer.eachLayer(function (l) { if (l.feature.properties.grappe === state.grappe) b.extend(l.getBounds()); });
      if (b.isValid()) map.flyToBounds(b, { padding: [30, 30], duration: 0.8 });
    } else fitAll();
  }

  // ---------- Panneau : KPI ----------
  var nat = stats.national, base = stats.base_analyse;
  $('meta').textContent = 'Communes ciblées par le PROCASEF (' + nat.communes + '), dont ' + nat.non_construit +
    ' non construits – base d\'analyse : ' + base + ' communes – situation au ' + stats.date;

  $('kpis').innerHTML = ORDRE.map(function (k) {
    var s = STATUTS[k], v = nat[k];
    return '<button type="button" class="kpi kpi--' + { operationnelle: 'ok', partielle: 'part', non_operationnelle: 'ko', non_construit: 'nc' }[k] +
      '" data-kpi="' + k + '" title="Afficher / masquer sur la carte"><div class="kpi__n">' + v + '</div>' +
      (k !== 'non_construit' ? '<div class="kpi__pct">' + pct(v, base) + '</div>' : '<div class="kpi__pct">&nbsp;</div>') +
      '<div class="kpi__lbl">' + s.label + '</div><div class="kpi__sub">' + (s.sub || '&nbsp;') + '</div></button>';
  }).join('');
  Array.prototype.forEach.call(document.querySelectorAll('[data-kpi]'), function (el) {
    el.addEventListener('click', function () { var k = el.dataset.kpi; state.visible[k] = !state.visible[k]; refresh(); });
  });

  // ---------- Panneau : tableau des grappes ----------
  $('grappes').querySelector('tbody').innerHTML = stats.grappes.map(function (g) {
    return '<tr data-g="' + esc(g.nom) + '"><td>' + esc(g.nom) + '</td><td>' + g.communes + '</td><td class="c-ok">' + g.operationnelle +
      '</td><td class="c-part">' + g.partielle + '</td><td class="c-ko">' + g.non_operationnelle + '</td><td>' + g.non_construit + '</td></tr>';
  }).join('');
  $('grappes').querySelector('tfoot').innerHTML = '<tr><td>Total</td><td>' + nat.communes + '</td><td>' + nat.operationnelle +
    '</td><td>' + nat.partielle + '</td><td>' + nat.non_operationnelle + '</td><td>' + nat.non_construit + '</td></tr>';
  Array.prototype.forEach.call(document.querySelectorAll('#grappes tbody tr'), function (tr) {
    tr.addEventListener('click', function () { selectGrappe(tr.dataset.g); });
  });

  // ---------- Panneau : critères ----------
  $('criteres').innerHTML = stats.criteres.map(function (c) {
    var p = 100 * c.valeur / c.base, lv = level(p);
    return '<div class="crit"><div class="crit__row"><span class="crit__name">' + esc(c.libelle) + '</span><span class="crit__pct ' + lv + '">' +
      pct(c.valeur, c.base) + '</span></div><div class="bar"><i class="' + lv + '" style="width:' + p.toFixed(1) + '%"></i></div>' +
      '<div class="crit__count">' + c.valeur + ' / ' + c.base + ' communes</div></div>';
  }).join('');

  // ---------- Légende ----------
  $('legend').innerHTML = '<h3>Bilan</h3>' + ORDRE.map(function (k) {
    return '<label><input type="checkbox" data-s="' + k + '" checked><span class="sw" style="background:' + STATUTS[k].color +
      '"></span>' + STATUTS[k].label + '<span class="n">' + nat[k] + '</span></label>';
  }).join('') + '<hr><label><input type="checkbox" id="chk-limites" checked><span class="sw sw--line"></span>Limites des grappes</label>' +
    '<label><input type="checkbox" id="chk-noms" checked><span class="sw sw--txt">Aa</span>Noms des grappes</label>';
  Array.prototype.forEach.call(document.querySelectorAll('#legend input[data-s]'), function (cb) {
    cb.addEventListener('change', function () { state.visible[cb.dataset.s] = cb.checked; refresh(); });
  });
  $('chk-limites').addEventListener('change', function (e) { e.target.checked ? limites.addTo(map) : map.removeLayer(limites); });
  $('chk-noms').addEventListener('change', function (e) { e.target.checked ? labelsLayer.addTo(map) : map.removeLayer(labelsLayer); });
  L.DomEvent.disableClickPropagation($('legend')); L.DomEvent.disableScrollPropagation($('legend'));
  L.DomEvent.disableClickPropagation(document.querySelector('.map-tools'));

  // ---------- Recherche ----------
  var byName = {};
  communes.features.map(function (f) { return f.properties.commune; }).sort(function (a, b) { return a.localeCompare(b, 'fr'); })
    .forEach(function (n) { byName[n.toLowerCase()] = n; });
  $('communes-list').innerHTML = Object.keys(byName).map(function (k) { return '<option value="' + esc(byName[k]) + '">'; }).join('');
  $('search').addEventListener('change', function () {
    var q = this.value.trim().toLowerCase(); if (!q) return;
    var hit = null;
    communesLayer.eachLayer(function (l) { if (!hit && l.feature.properties.commune.toLowerCase() === q) hit = l; });
    if (!hit) communesLayer.eachLayer(function (l) { if (!hit && l.feature.properties.commune.toLowerCase().indexOf(q) === 0) hit = l; });
    if (hit) {
      state.grappe = null; state.visible[hit.feature.properties.statut] = true; refresh();
      map.fitBounds(hit.getBounds(), { maxZoom: 11, padding: [40, 40] });
      hit.openPopup(hit.getBounds().getCenter());
    }
  });
  $('reset').addEventListener('click', function () {
    state.grappe = null; ORDRE.forEach(function (k) { state.visible[k] = true; });
    $('search').value = ''; map.closePopup(); refresh(); fitAll();
  });

  refresh();
  window.addEventListener('resize', function () { map.invalidateSize(); });
})();
