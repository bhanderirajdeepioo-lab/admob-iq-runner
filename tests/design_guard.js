// design_guard.js — the D23 design guard (check C-U6), shared by the browser checks: tests/accounts_ui_check.js (one company's
// screens, Accounts & Apps with every fold open) and tests/company_switch_check.js (All companies). Loaded before the check in
// its outer page; window.__DG(W, sleep) → { facts, design, openAll, screens } for the dashboard in the same-origin iframe window W
// (taken once the page is in). Example data only.
window.__DG = (W, sleep) => {
  const D = W.document, ev = s => (W.__iqEval || W.eval)(s);   // the page's own top-level names, read through __iqEval (D22)
  const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });   // (a closed <details> keeps its content laid out, unseen)
  const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();
  // D23 design guard (check C-U6): what a reader meets with every fold of a screen open — a raw technical id outside an id chip
  // (.tid / .tag / code), a text dump (an element's own text stringing 3+ " · " / ", " / " | " pieces with an id / package /
  // ENUM_NAME in it), an app's name with no logo in its own part of the screen, a part or a line of text sticking out sideways
  // or cut off by a box
  const ID = /ca-app-pub-\d{10,}[~/]\d+|\b(?:accounts|properties|projects|customers|dataStreams)\/\d{3,}|\b\d+:\d{3,}:(?:android|ios|web):[0-9a-f]{4,}|\bpub-\d{10,}\b/;
  // a package: every part starts with a letter (com.example.app; a version — v1.8.1 — is not one)
  const TECH = new RegExp(ID.source + '|\\b[a-z][a-z0-9_]*(?:\\.[a-z][a-z0-9_]*){2,}\\b|\\b[A-Z]{2,}(?:_[A-Z]+)+\\b');
  const CHIP = '.tid,.tag,code,input,textarea,select,option,script,style,svg', LOGO = '.aicon,img,.rs-av', CN = '[data-cn-t],#cn-root';
  // the names an app goes by (the dashboard's apps, and inside Connect the AdMob apps / GA4 properties its logins found) and
  // the Google Ads customer ids those logins found (a bare number: only these, so a count or a sum is never taken for an id)
  const facts = () => { const f = JSON.parse(ev(`(()=>{ const C0=typeof CNS==='undefined'?null:CNS;
      const rows=C0?[].concat(...Object.values(C0.by).map(L=>(L&&Array.isArray(L.connections))?L.connections:[]),Object.values(C0.rows||{})):[];
      const F=rows.flatMap(c=>c.items||[]).map(it=>it.found||{}), A=F.flatMap(f=>Array.isArray(f.accounts)?f.accounts:[]), Cu=F.flatMap(f=>Array.isArray(f.customers)?f.customers:[]);
      return JSON.stringify({apps:((typeof DATA!=='undefined'&&DATA&&DATA.apps_catalog)||[]).map(x=>x.app_name).filter(Boolean),
        cn:A.flatMap(a=>(a.apps||[]).map(x=>x.name).concat((a.properties||[]).map(p=>p.name))).filter(Boolean),
        ads:Cu.concat(Cu.flatMap(c=>c.children||[])).map(c=>String(c.id||'')).filter(x=>/^\\d{6,}$/.test(x))}); })()`));
    const both = n => [n, n.split(' · ')[0]];
    return { apps: new Set(f.apps.flatMap(both)), cn: new Set(f.apps.concat(f.cn).flatMap(both)),
      ads: f.ads.flatMap(x => [x, x.replace(/^(\d{3})(\d{3})(\d+)$/, '$1-$2-$3')]) }; };
  const where = e => e ? e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].map(c => '.' + c).join('') : '';
  const ownT = e => [...e.childNodes].filter(x => x.nodeType === 3).map(x => x.nodeValue).join('');
  function design(root, F) {
    const ids = [], dump = [], noIcon = [], seen = new Set();
    // a screen-reader-only text (inside a 1 px box that hides its overflow: rv-vh, rs-cw) is never seen — not a finding
    const sr = e => { for (let a = e; a && a !== root.parentElement; a = a.parentElement) { const r = a.getBoundingClientRect();
      if (r.width <= 1 && r.height <= 1 && /hidden|clip/.test(W.getComputedStyle(a).overflowX)) return true; } return false; };
    // inside an app the top bar carries its logo + name and the hub hides that app's own logo on its pages (hubIcoCss): its name is covered
    const open = D.body.classList.contains('hub-app') ? String(ev("typeof APP==='string'?APP:''")) : '', mine = new Set(open ? [open, open.split(' · ')[0]] : []);
    // (an id is read in an element's own text, its text nodes joined: an id a <wbr> splits into two text nodes is still one id)
    const named = [];
    for (const e of [root, ...root.querySelectorAll('*')]) { if (!vis(e) || e.closest(CHIP)) continue;
      const own = ownT(e), t = own.replace(/\s+/g, ' ').trim(), m = ID.exec(own) || F.ads.find(x => own.includes(x));
      if (m && !sr(e)) ids.push((typeof m === 'string' ? m : m[0]) + ' — ' + txt(e).slice(0, 80));
      if (e === root) continue;
      if ((own.match(/ · |, | \| /g) || []).length >= 3 && TECH.test(own) && !sr(e)) dump.push(t.slice(0, 100));
      if (t && !mine.has(t) && (e.closest(CN) ? F.cn : F.apps).has(t) && !sr(e)) named.push(e); }
    // a name's own part: the largest box around it (up to 3 levels) that holds no other app name — its logo must be in there
    // (another row's logo next door does not count)
    const part = e => { let r = e; for (let i = 0; i < 3; i++) { const p = r.parentElement; if (!p || p === root || named.some(o => o !== e && p.contains(o))) break; r = p; } return r; };
    for (const e of named) { const t = ownT(e).replace(/\s+/g, ' ').trim();
      if (!part(e).querySelector(LOGO) && !seen.has(t)) { seen.add(t); noIcon.push(t + ' (' + where(e) + ' in ' + where(e.parentElement) + ')'); } }
    // sideways: past the screen's edge, or cut off by a box that hides its overflow (a scrolling box — a wide table's — is fine;
    // so is a line the page shortens on purpose: an ellipsis / line clamp) — each element, and each line of text (a text that
    // runs out of its own element is cut by a clipping box while the element's own box still fits); a line of text also up /
    // down (v: more than a quarter of the line outside a box that hides its overflow — a font's own line box may poke out a bit)
    const de = D.documentElement, cw = de.clientWidth;
    const clip = (r, from, v) => { let x = true, y = !!v; const tol = Math.max(3, r.height / 4);
      for (let a = from; a && a !== D.body && (x || y); a = a.parentElement) { const cs = W.getComputedStyle(a), lc = cs.webkitLineClamp !== 'none';
        if (x) { if (/auto|scroll/.test(cs.overflowX)) x = false;
          else if (/hidden|clip/.test(cs.overflowX)) { if (cs.textOverflow === 'ellipsis' || lc) x = false;
            else { const b = a.getBoundingClientRect(); if (r.right > b.right + 1 || r.left < b.left - 1) return 'cut'; } } }
        if (y) { if (/auto|scroll/.test(cs.overflowY)) y = false;
          else if (/hidden|clip/.test(cs.overflowY)) { if (lc) y = false;
            else { const b = a.getBoundingClientRect(); if (r.bottom > b.bottom + tol || r.top < b.top - tol) return 'cut'; } } } }
      return x && (r.right > cw + 1 || r.left < -1); };
    const wide = [...root.querySelectorAll('*')].map(x => { const r = x.getBoundingClientRect(); return [x, r.width && vis(x) ? clip(r, x.parentElement) : false]; })
      .filter(([x, o]) => o && !sr(x)).slice(0, 5).map(([x, o]) => (o === 'cut' ? 'cut: ' : '') + where(x) + ' ' + txt(x).slice(0, 40));
    const rg = D.createRange(), tw2 = D.createTreeWalker(root, W.NodeFilter.SHOW_TEXT);
    for (let n; (n = tw2.nextNode()) && wide.length < 8;) { const e = n.parentElement;
      if (!e || !n.nodeValue.trim() || e.closest('svg,select,option,script,style,textarea') || !vis(e)) continue;
      rg.selectNodeContents(n);
      for (const r of rg.getClientRects()) { const o = r.width ? clip(r, e, 1) : false;
        if (o && !sr(e)) { wide.push((o === 'cut' ? 'cut text: ' : 'text: ') + where(e) + ' ' + n.nodeValue.trim().slice(0, 40)); break; } } }
    if (de.scrollWidth > cw) wide.unshift('page ' + de.scrollWidth + ' > ' + cw);
    // a panel (an app's drawer) scrolls on its own: sideways it never should
    if (root.matches('[role=dialog]') && root.scrollWidth > root.clientWidth + 1) wide.unshift('panel ' + root.scrollWidth + ' > ' + root.clientWidth);
    return { ids: ids.slice(0, 8), dump: dump.slice(0, 8), noIcon: noIcon.slice(0, 8), wide };
  }
  // every fold of a screen / panel open: its <details>, and the button expanders (aria-expanded="false": "details on tap", a
  // row that opens) each tapped once, then the folds they drew. (An accordion keeps only its last one open: the others were
  // looked at by no one — a known limit.)
  const openAll = async root => { for (const d of root.querySelectorAll('details')) if (!d.open) d.open = true;
    for (const b of [...root.querySelectorAll('[aria-expanded="false"]')].filter(vis)) {
      if (b.isConnected && b.getAttribute('aria-expanded') === 'false' && !b.closest('a[href]')) { try { b.click(); } catch (e) {} await sleep(150); } }
    for (const d of root.querySelectorAll('details')) if (!d.open) d.open = true;
    await sleep(300); };
  // every screen: each All-apps tab, each tab of one app, each left-nav page (Alerts too; Accounts & Apps tab by tab), each drill
  // screen a tap opens — every fold of it open, then the guard; then the panel its first row opens (an app's drawer, Review's full
  // card) the same way, as "<screen> · panel"
  async function screens() {
    const out = {}, pages = JSON.parse(ev("JSON.stringify(Object.keys(typeof HUB_PAGE==='object'&&HUB_PAGE||{}))")), app = ev("((DATA.apps_catalog||[])[0]||{}).app_name||''");
    const go = async (k, js, want) => { try { ev(js); } catch (e) { out[k] = { error: String(e).slice(0, 120) }; return; }
      await sleep(900); const scr = D.querySelector('.screen.on'); if (!scr) { out[k] = { error: 'no screen' }; return; }
      if (want && scr.dataset.screen !== want) { out[k] = { error: 'not on screen: ' + want }; return; }
      await openAll(scr); const s2 = D.querySelector('.screen.on'); out[k] = s2 ? design(s2, facts()) : { error: 'no screen after the expanders' };
      // (D24, C-U7) a screen in tabs (Accounts & Apps): each other tab too, a tap on it, every fold of it open — as "<screen> · <tab>"
      const on0 = s2 ? s2.dataset.aa : '';   // (the tab it opened on: looked at above)
      for (const b of s2 ? [...s2.querySelectorAll('.aa-tabs [role=tab]')] : []) { if (b.id === 'aa-t-' + on0) continue;
        b.click(); await sleep(300); const s3 = D.querySelector('.screen.on');
        if (!s3 || s3.dataset.aa !== b.id.replace(/^aa-t-/, '')) { out[k + ' · ' + b.id] = { error: 'the tab did not open' }; continue; }
        await openAll(s3); out[k + ' · ' + s3.dataset.aa] = design(s3, facts()); }
      const op = s2 && [...s2.querySelectorAll('[data-go], #rs-root [data-rsgo], #rs-root tbody tr[data-key]')].find(vis);
      if (!op) return;
      try { op.click(); } catch (e) {} await sleep(900);
      const dw = [...D.querySelectorAll('[role=dialog][aria-hidden="false"]')].find(vis);
      // (its slide-in done, as a reader sees it: a panel mid-slide sits past the edge)
      const settle = () => { for (const a of dw.getAnimations({ subtree: true })) try { a.finish(); } catch (e) {} };
      if (dw) { settle(); await openAll(dw); settle(); out[k + ' · panel'] = design(dw, facts()); }
      D.dispatchEvent(new W.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); await sleep(400); };
    for (const t of JSON.parse(ev("JSON.stringify(hubTabs(''))"))) await go('all/' + t, "hubGo('','" + t + "')");
    if (app) for (const t of JSON.parse(ev('JSON.stringify(hubTabs(' + JSON.stringify(app) + '))'))) await go('app/' + t, 'hubGo(' + JSON.stringify(app) + ",'" + t + "')");
    for (const p of pages.concat(['alerts'])) await go('page/' + p, "hubNavPage('" + p + "')");   // + the left-nav Alerts (not a HUB_PAGE)
    // the drill screens a tap opens inside its tab: Date-wise (Overview's / an App Report's "View more →"), an ad unit's Report
    // card (a Revenue row), 📡 Bid requests (Overview's tile), Countries (Install value's "Country Strategy" link)
    await go('drill/datewise', "openDateWise('')", 'datewise');
    if (app) await go('drill/datewise-app', 'openDateWise(' + JSON.stringify(app) + ')', 'datewise');
    const pl = ev("JSON.stringify(((DATA.placements||[])[0]||{}).id||'')");
    if (JSON.parse(pl)) await go('drill/reportcard', 'goPlacement(' + pl + ')', 'reportcard');
    await go('drill/bidreq', 'bqOpen()', 'bidreq');
    await go('drill/countries', "show('countries')", 'countries');
    ev("hubNavPage('settings')"); await sleep(600);
    return out;
  }
  return { facts, design, openAll, screens };
};
