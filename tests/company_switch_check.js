// company_switch_check.js — the C-U5 checker (D22). tests/test_company_switch.py serves the engine's mock build as company A (/),
// a renamed, re-valued copy as company B (/t/partner-b/) and All companies (/t/all/), with made-up /api/* answers; headless Chrome
// loads this in an outer page, each case opens the dashboard in a same-origin iframe, picks companies in the top bar's picker the
// way a tap does and writes the report to <pre id="cu5">. The run's clock is virtual. Example data only.
(async () => {
  const OUT = { cases: {}, errors: [] };
  const NAMES = { A: ['Puzzle Blast', 'Photo Editor Pro'], B: ['Rocket Racer', 'Chess Master'] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 400, ms = 100) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(ms); } return null; };
  // the switch-equivalence rules of the real-data check (_work/d22_runs, calibrated by two fresh loads): render counters and the
  // clock are not content
  const RULES = [
    s => s.replace(/\b(id|for|aria-controls|aria-labelledby|aria-describedby|list)="([^"]*)"/g, (m, a, v) => a + '="' + v.replace(/\d+/g, '#') + '"'),
    s => s.replace(/(href="#|url\(#)([^")]*)/g, (m, a, v) => a + v.replace(/\d+/g, '#')),
    s => s.replace(/\b\d+\s*(?:s|sec|secs|min|mins|minute|minutes|m|h|hr|hrs|hour|hours|ghante|din|d|day|days)\s*(?:pehle|ago)\b/gi, 'T ago').replace(/\b(?:abhi abhi|just now|abhi)\b/gi, 'T now'),
    s => s.replace(/(animation[a-z-]*|transition[a-z-]*|will-change)\s*:[^;"]*;?/gi, '')];
  const norm = s => RULES.reduce((t, r) => r(t), s).replace(/\s+/g, ' ').trim();
  const ON = EventTarget.prototype.addEventListener;   // this page's own: the dashboard's shell takes back what its own pages add
  const CASES = [['chain', '/', 1300], ['phone', '/', 375], ['inflight', '/', 1300], ['backsave', '/', 1300], ['gc', '/', 1300], ['ectitle', '/', 1300],
    ['guard_all', '/t/all/', 375], ['guard_all_w', '/t/all/', 1470],   // (D23: the design guard over All companies)
    ['aatab', '/', 1300]];   // (D24: Accounts & Apps' open tab across a switch)
  const loads = async c => (await (await fetch('/__count?case=' + c)).json()).loads;

  function frame(f, R) {   // the helpers for one iframe (its document changes on a refresh; the window handle stays)
    const W = f.contentWindow, D = () => W.document, q = id => D().getElementById(id);
    const ev = s => (W.__iqEval || W.eval)(s);
    const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });
    const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();
    const watch = () => ON.call(W, 'error', e => R.pageErrors.push(String(e.message)));
    const names = () => { const t = D().body.innerText; return { A: NAMES.A.filter(n => t.includes(n)), B: NAMES.B.filter(n => t.includes(n)) }; };
    const pickOf = () => { const p = q('tpick'); return p && p.selectedIndex >= 0 ? p.options[p.selectedIndex].text : null; };
    // where the top bar's parts sit (the tab row, the picker, the bar's height) and which of the company's own parts show
    const geo = () => { const r = e => { if (!e) return null; const x = e.getBoundingClientRect(); return [Math.round(x.left), Math.round(x.top), Math.round(x.width), Math.round(x.height)]; };
      return { bar: r(q('hub-bar')), pick: r(q('tpick')), tb: r(D().querySelector('.topbar')) }; };
    const shown = () => { const hd = D().querySelector('.topbar>div:first-of-type'), af = hd ? W.getComputedStyle(hd, '::after') : null;
      return { fresh: vis(q('freshness')), title: vis(q('tb-title')), appName: vis(q('apk-nm')), skeleton: !!af && af.animationName === 'iqshim', holdCss: !!q('iqhold'), fxRate: vis(q('fx-rate')) }; };
    const SNAP = () => { const h = e => (e ? e.innerHTML : '∅');
      return norm(['SCREEN', h(D().querySelector('.screen.on')), 'BAR', h(q('hub-bar')), 'TITLE', h(q('tb-title')), 'SUB', h(q('tb-sub')), 'PICK', pickOf() || '∅'].join('\n§§\n')); };
    const state = () => { const hp = ev('hubParse(location.hash)');
      return { path: W.location.pathname, hash: W.location.hash, hashKey: hp ? hp.key : null, hashTab: hp ? hp.tab : null, app: ev('APP'), tab: ev('HUB.tab'),
        inHub: ev('HUB.inHub'), pick: pickOf(), pickVis: vis(q('tpick')), title: txt(q('tb-title')), apps: [...ev('(DATA.apps||[]).map(a=>a.name)')].sort(),
        names: names(), t0: W.performance.timeOrigin, doc: W.__iqDoc, gen: W.__iqGen, url: W.location.pathname + W.location.hash, geo: geo(), shown: shown(),
        range: ev('RANGE'), fx: ev('kR') === W.kR && ev('fxM') === W.fxM && ev('show') === W.show }; };   // (fx: the ₹-rate helpers on the window are this instance's)
    // the first moment after a pick (no await in between): what the owner sees while the new company's data is on its way
    const held = () => { const b = q('bootload');
      return { boot: b ? txt(b) : null, pageLoader: [...D().querySelectorAll('h2')].map(txt).filter(t => /loading/i.test(t)), pick: pickOf(),
        pickVis: vis(q('tpick')), bar: q('hub-bar') && !q('hub-bar').hidden ? txt(q('hub-bar')) : null, barInert: !!(q('hub-bar') && q('hub-bar').inert),
        hubOn: D().body.classList.contains('hub-on'), path: W.location.pathname, hash: W.location.hash, names: names(), t0: W.performance.timeOrigin, doc: W.__iqDoc,
        geo: geo(), shown: shown() }; };
    const ready = (path, also) => until(() => W.location.pathname === path && D().readyState === 'complete' && !q('bootload') && q('tpick') && q('tpick').options.length >= 3 &&
      ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen.on')&&HUB.boot") && (!also || also()));
    const settle = async () => { let a = SNAP(); for (let i = 0; i < 40; i++) { await sleep(600); const b = SNAP(); if (a === b) return b; a = b; } return null; };
    const pick = v => { const s = q('tpick'); s.value = v; s.dispatchEvent(new W.Event('change', { bubbles: true })); return held(); };
    const open = async (app, tab) => { ev('hubGo(' + JSON.stringify(app) + ',' + JSON.stringify(tab) + ')'); await until(() => ev('APP===' + JSON.stringify(app) + '&&HUB.tab===' + JSON.stringify(tab))); await settle(); };
    return { W, D, ev, watch, state, held, ready, settle, pick, open, SNAP };
  }

  async function iframe(path, w) {
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:900px;border:0;display:block';
    const loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = path;
    document.body.appendChild(f);
    await Promise.race([loaded, sleep(30000)]);
    return f;
  }

  for (const [name, path, w] of CASES) {
    const R = OUT.cases[name] = { errors: [], pageErrors: [] };
    document.cookie = 'cu5=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}
    const f = await iframe(path, w);
    try { await run(f, name, w, R); } catch (e) { R.errors.push(String((e && e.stack) || e)); }
    f.remove();
    await sleep(300);
  }
  const pre = document.createElement('pre');
  pre.id = 'cu5';
  pre.textContent = JSON.stringify(OUT);
  document.body.appendChild(pre);

  async function run(f, name, w, R) {
    const F = frame(f, R), { W, ev } = F;
    F.watch();
    if (name.startsWith('guard')) {   // D23 (C-U6): the design guard (tests/design_guard.js) over All companies — A and B joined in the page
      if (!await F.ready('/t/all/')) throw new Error('All never loaded');
      await F.settle();
      R.allN = ev("typeof ALLN==='number'?ALLN:null"); R.apps = [...ev('(DATA.apps||[]).map(a=>a.name)')].sort();
      R.screens = await window.__DG(W, sleep).screens();
      R.kyaMila = W.document.querySelectorAll('.screen.on [data-cn-t] .cn-app').length;   // (screens() ends on Accounts & Apps, every fold open)
      return;
    }
    if (name === 'inflight') {   // A's data file is still on its way when B is picked: it arrives after B's screen and writes nothing
      R.waited = await (await fetch('/__wait?case=inflight')).json();   // the server holds A's dashboard request (no timer runs meanwhile)
      R.t0 = W.performance.timeOrigin;
      W.__iqGo('/t/partner-b/#home/all/overview');
      R.drawn = await new Promise(res => { const D = W.document, ok = () => W.location.pathname === '/t/partner-b/' && !D.getElementById('bootload') && !!D.querySelector('.screen.on');
        if (ok()) return res(true); const mo = new MutationObserver(() => { if (ok()) { mo.disconnect(); res(true); } }); mo.observe(D.documentElement, { childList: true, subtree: true }); });
      R.release = await (await fetch('/__release?case=inflight')).json();   // now A's data arrives
      await sleep(3000);
      if (!await F.ready('/t/partner-b/')) throw new Error('B never settled');
      R.after = F.state(); R.after.snap = await F.settle();
      R.loads = await loads(name);
      return;
    }
    if (!await F.ready('/')) throw new Error('A never loaded');
    if (name === 'aatab') {   // (D24, C-U7) the open tab of Accounts & Apps stays across a company switch, All companies, back and a refresh
      const tabOf = () => { const s = W.document.querySelector('.screen.on[data-screen=settings]'); if (!s) return null;
        return { path: W.location.pathname, on: s.dataset.aa || '', sel: [...s.querySelectorAll('.aa-tabs [aria-selected=true]')].map(b => b.id.replace(/^aa-t-/, '')),
          parts: [...new Set([...s.querySelectorAll('[data-aa-p]')].filter(e => e.checkVisibility()).map(e => e.getAttribute('data-aa-p')))],
          counts: Object.fromEntries([...s.querySelectorAll('.aa-tabs [role=tab]')].map(b => { const k = b.id.replace(/^aa-t-/, ''), c = b.querySelector('.aa-c'),
            n = s.querySelector('[data-aa-p="' + k + '"] > .ac-hd > .ac-n'); return [k, [c ? c.textContent : '', n ? n.textContent : '', !!c && c.checkVisibility()]]; })) }; };   // (each tab's count · its part's · on screen)
      const settings = async () => { if (!tabOf()) ev("hubNavPage('settings')"); await until(() => { const t = tabOf(); return t && t.sel.length; }); await sleep(600); return tabOf(); };
      R.start = await settings();
      W.document.querySelector('#aa-t-accounts').click(); await sleep(400); R.tapped = tabOf();   // (this mock has no $ rate table: no $ rate tab)
      F.pick('/t/partner-b/'); if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded'); R.b = await settings();
      F.pick('/t/all/'); if (!await F.ready('/t/all/')) throw new Error('All never loaded'); R.all = await settings();
      F.pick('/'); if (!await F.ready('/')) throw new Error('A never came back'); R.a = await settings();
      W.location.reload(); await sleep(500); if (!await F.ready('/')) throw new Error('the refresh never loaded'); R.reload = await settings();
      return;
    }
    if (name === 'backsave') {   // a Back onto another company: the view being left is saved under its own company, not the arriving one
      R.a = F.state();
      F.pick('/t/partner-b/'); if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded'); await F.settle();
      const rs = W.document.getElementById('rangesel'); rs.value = '7d'; rs.dispatchEvent(new W.Event('change', { bubbles: true })); await F.settle();
      R.b = F.state();
      W.history.back(); if (!await F.ready('/')) throw new Error('Back never reached A'); await F.settle();
      R.back = F.state();
      R.saved = { a: JSON.parse(W.localStorage.getItem('navstate') || 'null'), b: JSON.parse(W.localStorage.getItem('navstate:partner-b') || 'null') };
      R.loads = await loads(name);
      return;
    }
    if (name === 'gc') {   // after a switch nothing keeps the old company's data or code alive (Chrome runs with --js-flags=--expose-gc)
      if (typeof window.gc !== 'function') throw new Error('no gc(): Chrome needs --js-flags=--expose-gc');
      // (real time between the looks: the clock here is virtual and does not wait for the device's own store, caches; async = in a task of its
      // own: a plain gc() also takes what lies on the calling stack for a reference, and 1 run in 10 kept the old company that way)
      const sweep = async () => { for (let i = 0; i < 25 && refs.some(r => r.deref() !== undefined); i++) { await fetch('/__nap'); await window.gc({ type: 'major', execution: 'async' }); } };
      let refs = [new WeakRef(ev('DATA')), new WeakRef(ev('hubParse'))];   // A's data and one of A's functions
      F.pick('/t/partner-b/'); if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded'); await F.settle();
      await sweep(); R.aFreed = refs.map(r => r.deref() === undefined);
      refs = [new WeakRef(ev('DATA')), new WeakRef(ev('hubParse'))];   // B's
      F.pick('/t/all/'); if (!await F.ready('/t/all/')) throw new Error('All never loaded'); await F.settle();
      await sweep(); R.bFreed = refs.map(r => r.deref() === undefined);
      refs = null;
      R.loads = await loads(name);
      return;
    }
    if (name === 'ectitle') {   // eCPM's one-app view on the list (the title says "eCPM · <app>"): that name never shows while B loads
      await F.open('', 'ecpm'); ev("ecApp('Puzzle Blast')"); await F.settle();
      R.a = F.state();
      R.h = F.pick('/t/partner-b/');
      if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded');
      R.b = F.state(); await F.settle();
      R.loads = await loads(name);
      return;
    }
    if (name === 'phone') {   // the phone's top bar holds while B loads, then B's All apps on the same tab
      await F.open('Puzzle Blast', 'overview');
      R.a = F.state();
      R.h = F.pick('/t/partner-b/');
      if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded');
      R.b = F.state(); await F.settle();
      R.loads = await loads(name);
      return;
    }
    // ---- chain: A → B → All companies → A on different tabs and apps, one page load the whole time ----
    R.loads0 = await loads(name);
    // an inline handler (on...="…", in the page or the app's own markup) names the app's functions through the window: none of
    // them may be a name a window already has (the handler would reach the window's own, e.g. stop / open / print)
    const page = W.document.getElementById('iqapp').content.querySelector('script').textContent + W.document.body.outerHTML, ids = new Set();
    for (const m of page.matchAll(/\bon[a-z]{3,20}\s*=\s*(\\?["'`])/g)) { const i = m.index + m[0].length, j = page.indexOf(m[1], i); if (j < 0) continue;
      for (const t of page.slice(i, Math.min(j, i + 600)).replace(/\$\{[^}]*\}/g, ' ').match(/[A-Za-z_$][\w$]*/g) || []) ids.add(t); }
    R.handlerNames = ids.size;
    R.clash = [...ids].filter(n => Object.prototype.hasOwnProperty.call(window, n)).filter(n => { try { return ev(n) !== W[n]; } catch (e) { return false; } });
    await F.open('Puzzle Blast', 'revenue');
    R.a1 = F.state();
    const spA = W.scrollTo, fcA = W.HTMLElement.prototype.focus;   // A's scroll layer wraps these two
    R.h1 = F.pick('/t/partner-b/');                       // 1. B has no Puzzle Blast: B's All apps, Revenue
    if (!await F.ready('/t/partner-b/')) throw new Error('B never loaded');
    R.b1 = F.state(); R.b1.snap = await F.settle();
    // what A's instance wrapped is back to the browser's own, and B wrapped it afresh: a code scroll counts on B's layer (not A's,
    // which would keep A's whole page — its data too — alive and let B's layer undo B's own scrolls)
    const i0 = ev('SP.st.intent'); W.scrollTo(W.scrollX, W.scrollY); const i1 = ev('SP.st.intent');
    R.own = { aScroll: W.scrollTo === spA, aFocus: W.HTMLElement.prototype.focus === fcA, bScroll: !!W.scrollTo.__sp, bFocus: !!W.HTMLElement.prototype.focus.__sp, counted: i1 > i0 };
    await F.open('Rocket Racer', 'overview');
    R.b2 = F.state();
    R.h2 = F.pick('/t/all/');                             // 2. an app open + "All companies" picked: All's list, Overview
    if (!await F.ready('/t/all/')) throw new Error('All never loaded');
    R.all1 = F.state(); R.all1.snap = await F.settle();
    await F.open('Rocket Racer', 'overview');             // 3. All: an open app shows its company in the picker …
    R.allB = F.state();
    ev('hubExit()'); await until(() => ev("APP===''")); await F.settle();
    R.allList = F.state();                                //    … back on the list, "All companies"
    await F.open('Puzzle Blast', 'revenue');
    R.allA = F.state();
    const g0 = W.__iqGen;
    F.pick('/t/all/'); await until(() => ev("APP===''")); await F.settle();
    R.allPickAll = Object.assign(F.state(), { sameInstance: W.__iqGen === g0 });   // "All companies" with an app open: All's list, no switch
    await F.open('Photo Editor Pro', 'revenue');
    R.allC = F.state();
    R.h4 = F.pick('/t/partner-b/');                       // 4. All (A's app open) → B: B has no such app, B's All apps on Revenue
    if (!await F.ready('/t/partner-b/')) throw new Error('B never came back');
    R.b3 = F.state(); R.b3.snap = await F.settle();
    R.h5 = F.pick('/');                                   // 5. B → A on the same tab
    if (!await F.ready('/')) throw new Error('A never came back');
    R.a2 = F.state(); R.a2.snap = await F.settle();
    R.loads1 = await loads(name);
    W.history.back();                                     // 6. Back: B, Revenue; Back again: All with Photo Editor Pro; Forward: B
    if (!await F.ready('/t/partner-b/')) throw new Error('Back never reached B');
    await F.settle(); R.back1 = F.state();
    W.history.back();
    if (!await F.ready('/t/all/', () => ev("APP==='Photo Editor Pro'"))) throw new Error('Back never reached All');
    await F.settle(); R.back2 = F.state();
    W.history.forward();
    if (!await F.ready('/t/partner-b/')) throw new Error('Forward never reached B');
    await F.settle(); R.fwd = F.state();
    R.loads2 = await loads(name);
    const reloaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    W.location.reload();                                  // 7. a refresh: the same company and tab (a real load: a new document)
    await Promise.race([reloaded, sleep(30000)]);
    F.watch();
    if (!await F.ready('/t/partner-b/')) throw new Error('the refresh never loaded');
    R.refresh = F.state(); R.refresh.snap = await F.settle();
    R.loads3 = await loads(name);
    f.remove();                                           // 8. each company's screen after a pick = a fresh load of its address
    R.fresh = {};
    for (const k of ['b1', 'all1', 'b3', 'a2']) {
      const g = await iframe(R[k].url, w), G = frame(g, R);
      G.watch();
      const p = R[k].path;
      R.fresh[k] = (await G.ready(p)) ? Object.assign(G.state(), { snap: await G.settle() }) : null;
      g.remove();
      await sleep(300);
    }
  }
})().catch(e => { const pre = document.createElement('pre'); pre.id = 'cu5'; pre.textContent = JSON.stringify({ errors: [String(e)] }); document.body.appendChild(pre); });
