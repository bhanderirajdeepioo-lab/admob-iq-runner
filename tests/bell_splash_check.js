// bell_splash_check.js — checks C-U14 (D29: the lines over the page live in the top bar's 🔔) and C-U15 (D30: the HELSY Reports
// splash while the dashboard opens). tests/test_bell_splash.py serves the engine's mock build as company A (/), a renamed copy as
// company B (/t/partner-b/) and All companies (/t/all/), with made-up /api/* answers per case: the owner, a partner's admin and
// viewer, a locked partner, data that fails to load, data that comes late. Headless Chrome loads this in an outer page; each case
// opens the dashboard in a same-origin iframe (a cookie names the case) and the report goes to <pre id="bs">. ?m= vt: the virtual
// clock (most checks) · rt: the real clock (the splash while the data is late) · rm: reduced motion. Example data only.
(async () => {
  const M = new URLSearchParams(location.search).get('m') || 'vt';
  const OUT = { mode: M, cases: {}, errors: [] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 600, ms = 50) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(ms); } return null; };
  const ON = EventTarget.prototype.addEventListener;   // this page's own (the dashboard's shell takes back what its own pages add)
  const CASES = {
    vt: [['own_375', '/', 375], ['own_1000', '/', 1000], ['own_1470', '/', 1470], ['ownb_375', '/t/partner-b/', 375], ['all_1470', '/t/all/', 1470],
      ['admin_375', '/', 375], ['viewer_1470', '/', 1470], ['switch_1300', '/', 1300],
      // (where the top bar's controls take two or three lines — this mock's 🔔 goes to a line of its own at ~1001–1021 px: it must never share the tab row's line)
      ['wide_1004', '/', 1004], ['wide_1012', '/', 1012], ['wide_1020', '/', 1020], ['wide_1080', '/', 1080]],
    // the real clock: every splash time and place (on the virtual clock a later iframe's CSS clock and a page without frames stand still)
    rt: [['rt_own_375', '/', 375], ['rt_fast_1000', '/', 1000], ['rt_own_1470', '/', 1470], ['rt_ownb_375', '/t/partner-b/', 375], ['rt_all_1470', '/t/all/', 1470],
      ['admin_rt_375', '/', 375], ['viewer_rt_1470', '/', 1470], ['rt_slow_375', '/', 375], ['lock_375', '/', 375], ['fail_1470', '/', 1470], ['nojs_375', '/', 375], ['nojs_1470', '/', 1470],
      ['switchsp_1300', '/', 1300]],   // (needs the splash still up at the first screen: the virtual clock runs past it while the data is unpacked)
    rm: [['rm_375', '/', 375]] }[M] || [];

  const R4 = e => { if (!e) return null; const x = e.getBoundingClientRect(); return { l: +x.left.toFixed(1), t: +x.top.toFixed(1), r: +x.right.toFixed(1), b: +x.bottom.toFixed(1) }; };
  function splashGeo(W, sp) {
    const g = s => sp.querySelector(s), cs = e => W.getComputedStyle(e), D = W.document, mid = D.elementFromPoint(W.innerWidth / 2, W.innerHeight / 2);
    return { vw: W.innerWidth, vh: W.innerHeight, sp: R4(sp), inn: R4(g('.sp-in')), mk: R4(g('.sp-mk svg')), nm: R4(g('.sp-nm')), bar: R4(g('.sp-bar')),
      txt: sp.textContent.replace(/\s+/g, ' ').trim(), z: +cs(sp).zIndex, first: D.body.firstElementChild === sp, top: !!(mid && mid.closest('#splash')),
      rm: W.matchMedia('(prefers-reduced-motion: reduce)').matches,
      anim: { out: cs(sp).animationName, outDur: cs(sp).animationDuration, outDelay: cs(sp).animationDelay, inn: cs(g('.sp-in')).animationName, bar: cs(g('.sp-bar i')).animationName } };
  }
  // the splash, read from the outer page every 10 ms from the moment its iframe is made (ms after it was first seen fully up):
  // fade = its opacity starts to drop · gone = unseen (hidden / transparent / taken out) · out = taken out of the page · ready = the
  // loader replaced (the first screen, the lock card or the error note) · back = up again after it went; geo: 300 ms after the first sight
  function watchSplash(f) {
    const S = { first: null, fade: null, gone: null, out: null, ready: null, back: false, geo: null, boot: null, shown: false };   // shown: ever drawn
    let on = true, t0 = null;   // t0: on the iframe's own clock, the moment the splash's spOut animation started (else first seen)
    let A = null, anchored = false;
    (async () => { while (on) { await sleep(10); if (!on) break; try { const D = f.contentDocument, W = f.contentWindow, t = W.performance.now();
      if (D && W && D.URL && D.URL !== 'about:blank') {
        const sp = D.getElementById('splash');
        const gone = () => { const b = D.getElementById('bootload'); S.boot = !!b && b.checkVisibility({ visibilityProperty: true }); };
        if (sp) { const cs = W.getComputedStyle(sp), op = +cs.opacity, up = cs.visibility !== 'hidden' && op > 0.01; if (up && cs.display !== 'none') S.shown = true;
          if (t0 == null && up && op > 0.99) { A = sp.getAnimations().find(x => x.animationName === 'spOut') || null; t0 = t; S.first = 0; S.clock = 'seen'; S.seenAt = Math.round(t); }
          if (t0 != null && !anchored && A && A.startTime != null && S.fade == null) { anchored = true; t0 = A.startTime; S.clock = 'anim'; S.anim0 = Math.round(A.startTime); }
          if (t0 != null) { const d = Math.round(t - t0);
            if (S.fade == null && (op < 0.99 || !up)) S.fade = d;
            if (S.gone == null && !up) { S.gone = d; gone(); } else if (S.gone != null && up) S.back = true;
            if (S.geo == null && d >= 300) S.geo = splashGeo(W, sp); } }
        else if (t0 != null && S.out == null) { const d = Math.round(t - t0); S.out = d; if (S.fade == null) S.fade = d; if (S.gone == null) { S.gone = d; gone(); } }
        if (t0 != null && S.ready == null && D.readyState !== 'loading' && !D.getElementById('bootload')) S.ready = Math.round(t - t0);
      } } catch (e) { S.err = String(e).slice(0, 200); } } })();
    return { S, stop: () => { on = false; } };
  }

  function frame(f, R) {   // the helpers for one iframe (its document changes on a reload; the window handle stays)
    const W = f.contentWindow, D = () => W.document, q = id => D().getElementById(id);
    const ev = s => W.__iqEval(s);
    const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });
    const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();
    const watch = () => ON.call(W, 'error', e => R.pageErrors.push(String(e.message)));
    const ready = () => until(() => D().readyState === 'complete' && !q('bootload') && ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen.on')&&HUB.boot"));
    const bell = () => { const b = q('nt-bell'), n = q('nt-n'), p = q('nt-pop');
      return { shown: vis(b), n: vis(n) ? n.textContent : '', label: b && b.getAttribute('aria-label'), exp: b && b.getAttribute('aria-expanded'), on: !!b && b.classList.contains('on'),
        open: vis(p), scrim: vis(q('nt-scrim')), hd: txt(q('nt-new')), none: vis(q('nt-none')),
        rows: [...D().querySelectorAll('#nt-pop #banner .banner')].map(e => ({ cls: e.className.replace(/\bnt-(?:d|last)\b/g, '').replace(/\s+/g, ' ').trim(),
          ic: txt(e.querySelector('.nt-ic')), t: txt(e.querySelector('.nt-t')), raw: e.textContent, vis: vis(e) })) }; };
    const page = () => [...D().querySelectorAll('#content .banner')].filter(vis).map(e => e.className + ' | ' + txt(e));
    const click = e => { if (!e) throw new Error('nothing to click'); e.dispatchEvent(new W.MouseEvent('click', { bubbles: true, cancelable: true, view: W })); };
    const key = k => (D().activeElement || D().body).dispatchEvent(new W.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }));
    const box = e => { if (!e) return null; const x = e.getBoundingClientRect(); return { l: Math.round(x.left), t: Math.round(x.top), r: Math.round(x.right), b: Math.round(x.bottom) }; };
    const geo = () => { const tb = D().querySelector('.topbar'), bb = D().querySelector('.botbar');
      return { vw: W.innerWidth, vh: W.innerHeight, bell: box(q('nt-bell')), n: vis(q('nt-n')) ? box(q('nt-n')) : null, pop: vis(q('nt-pop')) ? box(q('nt-pop')) : null,
        tb: box(tb), h1: box(q('tb-title')), hub: vis(q('hub-bar')) ? box(q('hub-bar')) : null, bot: bb && W.getComputedStyle(bb).display !== 'none' ? box(bb) : null, y: Math.round(W.scrollY),
        ctl: [...D().querySelectorAll('.topbar>*, .topbar>.tb-ctl>*')].filter(e => vis(e) && !e.matches('.tb-ctl, .spacer, #nt-bell, #hub-bar'))
          .map(e => ({ id: e.id || e.className || e.tagName, ...box(e) })) }; };   // (the bar's other parts: the 🔔 must overlap none)
    // what a build writes over the page — sample data / nothing yet aside — as plain text, line by line (the words the 🔔 must carry)
    const want = () => ev(`(()=>{ const d=document.createElement('div'); d.innerHTML=(DATA.is_demo||DATA.empty?'':faultBannersHtml())
        +(SEC_FAILED.length?'<div class="banner fault">⚠️ Ye section load nahi ho paya: '+SEC_FAILED.join(', ')+' — page reload karo</div>':'')+(isAll()?allLinesHtml():'')+(ME&&ME.admin_api?seatLineHtml():'');
      return JSON.stringify([...d.querySelectorAll('.banner')].map(e=>e.textContent)); })()`);
    return { W, D, q, ev, vis, txt, watch, ready, bell, page, click, key, geo, want };
  }
  const alerts = F => { const t = F.q('tab-alert'), h = F.q('nav-alert-h');
    return { n: String(F.ev('alertsBadgeN()')), tab: t ? t.textContent : null, side: h ? h.textContent : null }; };
  // after the splash: a tap on the bell reaches the bell, the page scrolls, the bell takes the focus
  const afterSplash = F => { const D = F.D(), W = F.W, b = F.q('nt-bell'), r = b && b.getBoundingClientRect(), at = r ? D.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
    W.scrollTo(0, 200); const y = Math.round(W.scrollY); W.scrollTo(0, 0);
    let foc = false; if (b) { b.focus(); foc = D.activeElement === b; b.blur(); }
    return { gone: !D.getElementById('splash'), tap: !!(at && b && b.contains(at)), y, foc }; };

  // the 🔔: full = every step of C-U14 (own_375) · look = red + amber rows with an app button, the panel's look (the owner, 1000 / 1470)
  // · light = the build's own lines as they come (a company's view, All companies, a partner: often "No notifications")
  async function bellFlow(F, R, mode) {
    const { W, q, ev, click, key } = F, dg = window.__DG(W, sleep), tick = () => sleep(150);
    // a background refresh's redraw; it puts the reader back in a frame callback, which the virtual clock may run seconds later: here at once
    const RF = 'const __y=window.scrollY; HB.mute++; REFRESH_SILENT=true; try{ render(); silentScrollRestore(__y); }finally{ HB.mute--; REFRESH_SILENT=false; } window.scrollTo(0,__y); 1';
    await until(() => ev('!(ME&&ME.admin_api)||!!SEATS'), 40);   // (the login seats' line has its own request: the bell is read after its answer)
    R.start = F.bell(); R.page0 = F.page(); R.alerts0 = alerts(F); R.want0 = JSON.parse(F.want());
    await sleep(900); W.scrollTo(0, 260);   // the reader down the page
    if (mode !== 'light') {
      ev(`dataCheckLinks=function(){ const a=(DATA.apps_catalog||[])[0]||{}, n=a.app_name||'App';
          return '<button type="button" class="dc-go" data-dcgo="app~x" data-dcday="2026-07-20">'+appIconId('app~x',n,18)+'<span>'+n+'</span><small>1 din</small></button>'; };
        window.__dcgo=null; dcGo=function(a,d){ window.__dcgo=[a,d]; };
        DATA.is_demo=false; DATA.build_faults=[{kind:'step',steps:[{name:'roi',error:'KeyError'},{name:'be guard',error:'DataWarning'}]}]; `
        + (R.secFail ? "SEC_FAILED.push('roi'); " : '') + RF);   // (one case: a section that failed to load, too)
      await tick(); }
    R.lines = F.bell(); R.page1 = F.page(); R.want1 = JSON.parse(F.want()); R.geo1 = F.geo();
    await sleep(900); R.y0 = Math.round(W.scrollY);
    click(q('nt-bell')); await tick();
    R.opened = F.bell(); R.geoOpen = F.geo(); R.focusPanel = F.D().activeElement === q('nt-pop');
    R.guardPop = dg.design(q('nt-pop'), dg.facts()); R.guardBar = dg.design(F.D().querySelector('.topbar'), dg.facts());
    if (mode === 'full') { ev(RF); await tick(); R.refreshOpen = F.bell(); }   // the 5-minute refresh with the panel open
    key('Escape'); await tick(); R.closedEsc = F.bell(); R.yEsc = Math.round(W.scrollY); R.focusBell = F.D().activeElement === q('nt-bell');
    if (mode !== 'full') return;
    ev(RF); await tick(); R.refreshSeen = F.bell();                                      // the same lines again: still seen
    ev('if(SEATS) SEATS.used=47; ' + RF); await tick(); R.digits = F.bell();                  // a number changed: not a new line
    R.keySame = ev("ntKey({textContent:'⚠️ Partner A ka data 5 min purana'})===ntKey({textContent:'⚠️ Partner A ka data 125 min purana'})");
    ev("DATA.build_faults[0].steps.push({name:'gads spend',error:'KeyError'}); " + RF); await tick(); R.newLine = F.bell();   // a new line
    click(q('nt-bell')); await tick(); R.reopen = F.bell();
    click(q('nt-scrim')); await tick(); R.closedOut = F.bell(); R.yOut = Math.round(W.scrollY);   // a tap outside
    click(q('nt-bell')); await tick(); click(q('nt-bell')); await tick(); R.closedBell = F.bell(); R.yBell = Math.round(W.scrollY);
    click(q('nt-bell')); await tick();
    const go = F.D().querySelector('#nt-pop .dc-go'); R.goBtn = !!go; click(go); await tick(); R.dcgo = W.__dcgo; R.closedGo = F.bell();
    click(q('nt-bell')); await tick(); const before = F.bell().rows.length;
    click(F.D().querySelector('#nt-pop .dc-seen')); await tick();
    R.seen = { before, after: F.bell(), stored: Object.values(JSON.parse(W.localStorage.getItem('iq_dc_seen_v1') || '{"items":{}}').items || {}).map(e => !!e.seen) };
    key('Escape'); await tick();
    R.alerts1 = alerts(F); R.store = Object.keys(JSON.parse(W.localStorage.getItem('iq_nt_seen_v1') || '{}'));
  }

  // a company switch (D22): no splash at any moment; the 🔔 keeps its box, inert and without the old company's count, until the new
  // company's first screen; then the new company's count (a line is its words: B's seats line, A's words, was seen on A)
  async function switchFlow(F, R) {
    const { W, q, click } = F;
    click(q('nt-bell')); await sleep(150); click(q('nt-bell')); await sleep(150);
    R.a = { bell: F.bell(), geo: F.geo() };
    const s = q('tpick'); s.value = '/t/partner-b/'; s.dispatchEvent(new W.Event('change', { bubbles: true }));
    const D = F.D(), b = D.getElementById('nt-bell');
    R.held = { splash: !!D.getElementById('splash'), bell: F.geo().bell, inert: !!(b && b.inert), pe: b ? W.getComputedStyle(b).pointerEvents : null, n: F.bell().n, shown: F.vis(b) };
    let saw = false;
    for (let i = 0; i < 4000; i++) { const d = F.D(); if (d.getElementById('splash')) saw = true;
      let ok = false; try { ok = W.location.pathname === '/t/partner-b/' && !d.getElementById('bootload') && F.ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen.on')&&HUB.boot"); } catch (e) {}
      if (ok) break; await sleep(5); }
    R.sawSplash = saw; await sleep(400);
    const b2 = q('nt-bell');
    R.b = { bell: F.bell(), geo: F.geo(), inert: !!(b2 && b2.inert), pe: b2 ? W.getComputedStyle(b2).pointerEvents : null, path: W.location.pathname, splash: !!F.D().getElementById('splash') };
  }

  // a switch while the splash is still up (right after the first screen): it goes at once, out of the old body as well (hanging there,
  // that body — and with it the old company — would stay reachable)
  async function switchEarly(F, R) {
    const sp = F.D().getElementById('splash'); R.spBefore = !!sp && sp.isConnected;
    const s = F.q('tpick'); s.value = '/t/partner-b/'; s.dispatchEvent(new F.W.Event('change', { bubbles: true }));
    R.spAfter = { parent: sp ? sp.parentNode === null : null, inPage: !!F.D().getElementById('splash') };
    if (!await F.ready()) throw new Error('B never drew its first screen');
    R.spB = !!F.D().getElementById('splash'); R.path = F.W.location.pathname;
  }

  async function run(f, name, R, sw) {
    if (name.startsWith('nojs')) { await sleep(2800); const D = f.contentDocument, b = D.getElementById('bootload'), W = f.contentWindow, mid = D.elementFromPoint(W.innerWidth / 2, W.innerHeight / 2);
      R.boot = !!b && b.checkVisibility({ visibilityProperty: true }); R.code = typeof W.__iqEval;
      R.through = !!mid && !mid.closest('#splash'); return; }   // its CSS end alone lets a tap through to the page
    const F = frame(f, R); F.watch();
    if (name.startsWith('lock') || name.startsWith('fail')) {
      if (!await until(() => !F.q('bootload'))) throw new Error('the loader never went'); await sleep(2800);
      R.note = F.txt(F.q('content')).slice(0, 160); R.lockCard = !!F.D().querySelector('#content .ac-card'); R.bell = F.bell(); return; }
    if (!await F.ready()) throw new Error('the dashboard never drew its first screen');
    if (name.startsWith('switchsp')) return switchEarly(F, R);
    await until(() => sw.S.out != null, 120, 50);
    R.after = afterSplash(F);
    if (M !== 'vt') { if (name === 'rt_own_375') await reloadFlow(f, F, R, sw); return; }
    if (name.startsWith('wide')) { await sleep(600); R.start = F.bell(); R.geo1 = F.geo(); return; }
    if (name.startsWith('switch')) return switchFlow(F, R);
    if (name === 'own_1000') R.secFail = true;
    const mode = name === 'own_375' ? 'full' : name.startsWith('own_') ? 'look' : 'light';
    await bellFlow(F, R, mode);
    if (mode === 'full') await reloadFlow(f, F, R, sw);
  }

  // a reload in the same tab (8 Dec 2026, native feel: "no splash on a return"): no splash again; what was seen stays seen on this device
  async function reloadFlow(f, F, R, sw) {
    sw.stop(); R.splash = sw.S;
    // two seen lines no longer shown, last there 31 and 29 days ago: the first goes at the next open, the second stays
    const ago = n => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10), LS = F.W.localStorage;
    const S0 = JSON.parse(LS.getItem('iq_nt_seen_v1') || '{}'); S0['gone line 31'] = ago(31); S0['gone line 29'] = ago(29); LS.setItem('iq_nt_seen_v1', JSON.stringify(S0));
    R.ago29 = ago(29);
    const sw2 = watchSplash(f), re = new Promise(r => f.addEventListener('load', r, { once: true }));
    F.W.location.reload(); await Promise.race([re, sleep(30000)]);
    const G = frame(f, R); G.watch();
    if (!await G.ready()) throw new Error('the reload never drew its first screen');
    await until(() => sw2.S.out != null, 120, 50); sw2.stop(); R.splash2 = sw2.S; R.reload = G.bell();
    R.store2 = JSON.parse(G.W.localStorage.getItem('iq_nt_seen_v1') || '{}'); R.today = G.ev('new Date().toISOString().slice(0,10)');
  }

  for (const [name, path, w] of CASES) for (let go = 1; go <= 5; go++) {   // (once, but switchsp: again where a busy machine drew the first screen after the splash had gone)
    const R = OUT.cases[name] = { errors: [], pageErrors: [] };
    document.cookie = 'bs=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:' + (w <= 400 ? 812 : 900) + 'px;border:0;display:block';
    if (name.startsWith('nojs')) f.setAttribute('sandbox', 'allow-same-origin');   // no code at all: the splash on its own
    const sw = watchSplash(f), loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = path; document.body.appendChild(f);
    try { await Promise.race([loaded, sleep(30000)]); await run(f, name, R, sw); } catch (e) { R.errors.push(String((e && e.stack) || e)); }
    if (name.startsWith('rt_slow')) R.late = await until(() => !f.contentDocument.getElementById('bootload'), 200, 50) ? true : false;   // the data came after all
    sw.stop(); if (!R.splash) R.splash = sw.S; f.remove(); await sleep(300);
    if (!name.startsWith('switchsp') || R.spBefore) break;
  }
  const pre = document.createElement('pre'); pre.id = 'bs'; pre.textContent = JSON.stringify(OUT); document.body.appendChild(pre);
})().catch(e => { const pre = document.createElement('pre'); pre.id = 'bs'; pre.textContent = JSON.stringify({ errors: [String(e)], cases: {} }); document.body.appendChild(pre); })
  .finally(() => fetch('/__done').catch(() => {}));   // (the real-clock run: the outer page's held image ends, so its load — and the dump — come)
