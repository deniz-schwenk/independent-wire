// Suche im Archiv. Lädt eine Datei und filtert im Browser, kein Dienst von außen.
(async () => {
const $ = s => document.querySelector(s), root = $('#arch');
const E = ['aq', 'at', 'am', 'ac'].map(i => $('#' + i)), K = ['q', 'theme', 'month', 'from'];
let A, lim = 30;
try { const r = await fetch(root.dataset.src); if (!r.ok) throw r.status; A = await r.json() } catch (x) { $('#an').textContent = 'Error ' + x; return }
const lo = x => x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''), nm = x => lo(x).replace(/ß/g, 'ss');
const esc = x => String(x).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const date = d => d[0].slice(3, 13), mon = m => A.months[+m.slice(5, 7) - 1] + ' ' + m.slice(0, 4);
const day = d => { const [, m, t] = date(d).split('-').map(Number); return A.lang === 'de' ? `${t}.${m}.` : `${t} ${A.months[m - 1].slice(0, 3)}` };
const cnt = (n, k) => `${n} ${A.t[k][n === 1 ? 0 : 1]}`, theme = d => d[3] < 0 ? '' : A.themes[d[3]][1];
const nT = A.themes.map(() => 0), nC = A.countries.map(() => 0);
A.d.forEach(d => { if (d[3] >= 0) nT[d[3]]++; d[4].forEach(i => nC[i]++); d.n = nm([d[1], d[2], theme(d), ...d[4].map(i => A.countries[i]), ...d[5].map(i => A.outlets[i])].join(' \n ')) });
const opt = (e, all, l) => e.innerHTML = `<option value="">${esc(all)}</option>` + l.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
opt(E[1], A.t.all_themes, A.themes.map((x, i) => [x[0], `${x[1]} (${nT[i]})`]));
opt(E[2], A.t.all_months, [...new Set(A.d.map(d => date(d).slice(0, 7)))].map(m => [m, mon(m)]));
opt(E[3], A.t.all_countries, A.countries.map((x, i) => [x, x, nC[i]]).filter(x => x[2] > 2).sort((a, b) => a[0].localeCompare(b[0], A.lang)));
const mark = (x, w) => { if (!w.length) return esc(x); const n = lo(x); if (n.length !== x.length) return esc(x); const f = [];
  lo(E[0].value).split(/\s+/).filter(q => q.length > 1).forEach(q => { for (let i = n.indexOf(q); i > -1; i = n.indexOf(q, i + q.length)) for (let j = 0; j < q.length; j++) f[i + j] = 1 });
  let o = '', on = false; for (let i = 0; i < x.length; i++) { if (!!f[i] !== on) { o += on ? '</mark>' : '<mark>'; on = !on } o += esc(x[i]) } return o + (on ? '</mark>' : '') };
const list = () => {
  const [q, t, m, c] = E.map(e => e.value), w = nm(q).split(/\s+/).filter(x => x.length > 1), ti = A.themes.findIndex(x => x[0] === t), ci = A.countries.indexOf(c);
  const r = A.d.filter(d => (!t || d[3] === ti) && (!m || date(d).startsWith(m)) && (!c || d[4].includes(ci)) && w.every(x => d.n.includes(x)));
  $('#an').textContent = r.length ? cnt(r.length, 'dossier') : A.t.none; $('#ax').hidden = !(q || t || m || c);
  let o = '', g = '';
  r.slice(0, lim).forEach(d => {
    const M = date(d).slice(0, 7); if (M !== g) { o += (g ? '</ul>' : '') + `<h2>${mon(M)}</h2><ul>`; g = M }
    const hd = nm(d[1]), miss = w.filter(x => !hd.includes(x) && !nm(theme(d)).includes(x));
    const why = miss.length && (d[2] && miss.some(x => nm(d[2]).includes(x)) ? mark(d[2], w) : mark([...d[5].map(i => A.outlets[i]), ...d[4].map(i => A.countries[i])].filter(x => miss.some(y => nm(x).includes(y))).slice(0, 4).join(', '), w));
    o += `<li><span>${day(d)}</span><div><a href="${esc(d[7])}">${mark(d[1], w)}</a>${why ? `<p>${why}</p>` : ''}<p>${d[3] < 0 ? '' : `<a href="?theme=${esc(A.themes[d[3]][0])}">${esc(theme(d))}</a>, `}${cnt(d[6], 'sources')}</p></div></li>` });
  $('#al').innerHTML = o + (g ? '</ul>' : ''); const x = r.length - lim; $('#amore').hidden = x < 1; $('#amore').textContent = A.t.more.replace('{n}', Math.min(60, x)) };
const read = () => { const p = new URLSearchParams(location.search); E.forEach((e, i) => e.value = p.get(K[i]) || ''); lim = 30; list() };
E.forEach((e, i) => e.addEventListener(i ? 'change' : 'input', () => { lim = 30; const p = new URLSearchParams(); E.forEach((x, j) => x.value && p.set(K[j], x.value)); history.replaceState(null, '', location.pathname + (p + '' ? '?' + p : '')); list() }));
$('#af').addEventListener('submit', e => e.preventDefault());
$('#amore').onclick = () => { lim += 60; list() };
$('#ax').onclick = () => { history.replaceState(null, '', location.pathname); read(); E[0].focus() };
addEventListener('popstate', read); read();
})();
