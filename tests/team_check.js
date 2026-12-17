// team_check.js — the D35 T1 + D35b page checker. tests/test_team_frontend.py serves the page (frontend/index.html) at /team/ with
// made-up /team/api/me answers and team First open files, and at / for the owner (the engine's mock build) with a made-up /api/team/admin/*;
// headless Chrome loads this in an outer page, each case opens the page in a same-origin iframe, drives it the way a tap does and
// writes the report to <pre id="tm">. Before a /team/ case this page leaves what an owner's visit leaves on a shared device (iq-*
// stores, a service worker, the owner's saved view) so the case can say what the team page did to them. Example data only.
(async () => {
  const OUT = { cases: {}, errors: [] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 150, ms = 100) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(ms); } return null; };
  const CASES = [['owner', '/#team', 1280], ['owner_375', '/#team', 375], ['partner', '/#team', 1280],
    ['team5', '/team/', 1280], ['team1_375', '/team/', 375], ['team0', '/team/', 1280], ['team401', '/team/', 1280], ['team403', '/team/', 1280]];
  const LS0 = { navstate: '{"s":"overview","t":1}', iq2: '1', curview: 'inr', iq_seen: 'x' };   // an owner's saved view on this device
  const dumpLS = () => JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]));
  // a store / service-worker call runs on the real clock while the run's own clock is virtual (a timer would pass at once): its
  // answer is waited for with real 100 ms server waits (a request in flight holds the virtual clock), at most 5 s
  const real = () => fetch('/__wait');
  const T = async (p, what, R) => { let done = false, v = null; p.then(x => { done = true; v = x; }, e => { done = true; R.errors.push(what + ': ' + e); });
    for (let i = 0; i < 50 && !done; i++) await real(); if (!done) R.errors.push('timeout: ' + what); return v; };
  for (const [name, path, w] of CASES) {
    const R = OUT.cases[name] = { errors: [] };
    document.cookie = 'tm=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}
    const team = name.startsWith('team');
    if (team) {   // the owner's leftovers on a shared phone
      for (const k of Object.keys(LS0)) localStorage.setItem(k, LS0[k]);
      for (const c of ['iq-files', 'iq-dash', 'iq-page']) await T(caches.open(c).then(x => x.put('/x-' + c, new Response('kept'))), 'cache ' + c, R);
      await T(caches.open('other-store'), 'cache other', R);
      await T(navigator.serviceWorker.register('/__sw.js'), 'sw register', R);
      R.before = { caches: ((await T(caches.keys(), 'keys', R)) || []).sort(), sw: ((await T(navigator.serviceWorker.getRegistrations(), 'regs', R)) || []).length, ls: dumpLS() };
    }
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:900px;border:0;display:block';
    const loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = path;
    document.body.appendChild(f);
    await Promise.race([loaded, sleep(30000)]);
    try { await (team ? runTeam : runOwner)(f, name, w, R); } catch (e) { R.errors.push(String((e && e.stack) || e)); }
    if (team) {   // (the page's own clean-up runs on the real clock too: given up to 5 s)
      for (let i = 0; i < 50; i++) { const k = (await T(caches.keys(), 'keys', R)) || [], g = (await T(navigator.serviceWorker.getRegistrations(), 'regs', R)) || [];
        if (!k.some(x => /^iq-/.test(x)) && !g.length) break; await real(); }
      R.after = { caches: ((await T(caches.keys(), 'keys', R)) || []).sort(), sw: ((await T(navigator.serviceWorker.getRegistrations(), 'regs', R)) || []).length, ls: dumpLS() };
      try { R.res = f.contentWindow.performance.getEntriesByType('resource').map(e => e.name); } catch (e) { R.res = ['?']; }
    }
    R.reqs = await (await fetch('/__log?case=' + name)).json();
    f.remove();
    for (const r of (await T(navigator.serviceWorker.getRegistrations(), 'regs', R)) || []) await T(r.unregister(), 'unregister', R);
    await sleep(300);
  }
  const pre = document.createElement('pre');
  pre.id = 'tm';
  pre.textContent = JSON.stringify(OUT);
  document.body.appendChild(pre);

  function kit(f, R) {
    const W = f.contentWindow, D = W.document, ev = s => (W.__iqEval || W.eval)(s);
    R.pageErrors = []; W.addEventListener('error', e => R.pageErrors.push(String(e.message)));
    W.alert = () => { W.__alerted = 1; };
    const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });
    const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();
    const top = e => e ? Math.round(e.getBoundingClientRect().top * 10) / 10 : null;
    const yes = async () => { const b = await until(() => D.querySelector('#pk-layer [data-pk="1"]'), 40); const box = b ? txt(D.querySelector('#pk-layer .pk-box')) : null; if (b) { b.click(); } await sleep(700); return box; };
    const wide = () => ({ sw: D.documentElement.scrollWidth, cw: D.documentElement.clientWidth });
    return { W, D, ev, vis, txt, top, yes, wide };
  }

  async function runOwner(f, name, w, R) {
    const { W, D, ev, vis, txt, top, yes, wide } = kit(f, R);
    if (!await until(() => ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen')"), 200)) throw new Error('no dashboard');
    await sleep(1200);
    const scr = () => { const o = D.querySelector('.screen.on'); return o ? o.dataset.screen : ''; };
    R.landed = scr(); R.hash = W.location.hash;
    R.navTeam = vis(D.querySelector('#hub-nav [data-hnav="team"]'));
    if (name === 'partner') { R.teamScreen = !!D.querySelector('.screen[data-screen=team]'); R.tmRoot = !!D.getElementById('tm-root');
      ev("hubNavPage('more')"); await sleep(600); R.moreTile = !!D.querySelector('#more-grid [data-more="team"]');
      ev("show('team')"); await sleep(400); R.forced = scr(); return; }
    const root = () => D.getElementById('tm-root');
    if (!await until(() => root() && root().querySelector('[data-tm-ed]'), 100)) throw new Error('no people list');
    const T = () => D.querySelector('.screen.on[data-screen=team]');
    const g = window.__DG(W, sleep);
    if (name === 'owner_375') {
      R.width = wide();
      const b0 = root().querySelector('[data-tm-ed="dev1"]'), y0 = top(b0);
      b0.click(); await sleep(500);
      R.editStays = [y0, top(root().querySelector('[data-tm-ed="dev1"]'))];
      const s0 = root().querySelector('.tm-seg button[data-m="view"]:not(.on)'); const y1 = top(s0), k = s0 && s0.getAttribute('data-tm-acc');
      if (s0) { s0.click(); R.box = await yes(); await sleep(600); R.segStays = [y1, top(root().querySelector('.tm-seg button[data-tm-acc="' + k + '"][data-m="view"]'))]; }
      await g.openAll(T()); R.dg = g.design(T(), g.facts()); R.width2 = wide();
      ev("hubNavPage('more')"); await sleep(600); R.moreTile = !!D.querySelector('#more-grid [data-more="team"]');
      return;
    }
    // ---- the 1280 owner: the list, the login link, the office card, every write
    const card = () => root().querySelector('.ac-card.tm-office');
    R.rows = [...root().querySelectorAll('.ac-card:first-child .ac-urow')].map(r => txt(r));
    R.title = txt(D.getElementById('tb-title'));
    R.imgs = root().querySelectorAll('img').length; R.xssText = root().innerText.includes('<img src=x onerror=alert(1)>');
    const ln = root().querySelector('[data-tm-copy]'); R.link = txt(ln && ln.closest('.ac-line')); R.linkHref = ln && ln.closest('.ac-line').querySelector('a').getAttribute('href');
    R.otp = /OTP|cdn-cgi|Cloudflare policy/.test(root().innerHTML);
    R.office0 = txt(card());
    // ✏️ the first person: the editor (name, senior, 💰, 🔑, 🏢, the apps of the owner's First open list)
    const ed = root().querySelector('[data-tm-ed="dev1"]'), y0 = top(ed);
    ed.click(); await sleep(500);
    R.editStays = [y0, top(root().querySelector('[data-tm-ed="dev1"]'))];
    R.pwBtns = txt(root().querySelector('.tm-pw'));
    R.apps = [...root().querySelectorAll('.tm-app')].map(a => ({ n: txt(a.querySelector('.tm-an')), icon: !!a.querySelector('.tm-an .aicon,.tm-an img'),
      keys: [...new Set([...a.querySelectorAll('[data-tm-acc]')].map(b => b.getAttribute('data-tm-acc')))], on: [...a.querySelectorAll('button.on')].map(b => b.getAttribute('data-m')),
      hint: txt(a.querySelector('.tm-fl')) }));
    const off = [...root().querySelectorAll('.tm-app')].find(a => a.querySelector('button.on[data-m=""]'));
    const k1 = off && off.querySelector('[data-tm-acc]').getAttribute('data-tm-acc');
    const vb = root().querySelector('[data-tm-acc="' + k1 + '"][data-m="view"]'), y1 = top(vb);
    vb.click(); R.accBox = await yes(); await sleep(500);
    R.accStays = [y1, top(root().querySelector('[data-tm-acc="' + k1 + '"][data-m="view"]'))];
    R.accOn = root().querySelector('[data-tm-acc="' + k1 + '"][data-m="view"]').getAttribute('aria-pressed');
    // Review held by another person: the server refuses, its words in the toast, nothing changes here
    root().querySelector('[data-tm-acc="' + k1 + '"][data-m="review"]').click(); R.revBox = await yes(); await sleep(300);
    R.toast = txt(D.getElementById('btoast')); R.revOn = root().querySelector('[data-tm-acc="' + k1 + '"][data-m="review"]').getAttribute('aria-pressed');
    // the person's name + 💰
    const nm = root().querySelector('#tm-f-name'); nm.value = 'Dev Uno'; nm.dispatchEvent(new W.Event('input', { bubbles: true }));
    root().querySelector('[data-tm-save]').click(); R.saveBox = await yes(); await sleep(500);
    R.rowsSaved = [...root().querySelectorAll('.ac-urow .ac-nm')].map(txt);
    // 🔑 New password: the box, then the password once (the cred card) until Done
    root().querySelector('[data-tm-ed="dev1"]').click(); await sleep(400);
    root().querySelector('[data-tm-pw="dev1"]').click(); R.pwBox = await yes(); await sleep(500);
    const cr = root().querySelector('.tm-cred'); R.cred = txt(cr); R.credMsg = cr && cr.querySelector('textarea').value;
    R.listPw = ev("JSON.stringify(TMS.d||{}).includes(TMS.cred&&TMS.cred.password)");   // the password: on the card only, never in the list's data
    cr.querySelector('[data-tm-copy]').click();   // (the clipboard answers on the real clock)
    for (let i = 0; i < 50 && !txt(cr.querySelector('[data-tm-cl]')); i++) await real();
    R.copyNote = txt(cr.querySelector('[data-tm-cl]'));
    root().querySelector('[data-tm-cred]').click(); await sleep(300);
    R.credGone = !root().querySelector('.tm-cred'); R.afterDone = root().innerHTML;
    // 🏢 allowed outside the office
    root().querySelector('[data-tm-free="dev1"]').click(); R.freeBox = await yes(); await sleep(500);
    R.rowFree = txt([...root().querySelectorAll('.ac-urow')].find(r => /^Dev Uno/.test(txt(r))));
    // Remove (the D28 box first)
    root().querySelector('[data-tm-rm="dev2"]').click(); R.rmBox = await yes(); await sleep(500);
    R.removed = txt([...root().querySelectorAll('.ac-urow')].find(r => r.innerText.includes('dev2 ·')));
    // the office network: this computer's network (a name typed), one from the tries list, a removal
    const on = card().querySelector('#tm-o-name'); on.value = 'Main office'; on.dispatchEvent(new W.Event('input', { bubbles: true }));
    card().querySelector('[data-tm-net]').click(); R.netBox = await yes(); await sleep(500);
    R.office1 = txt(card());
    const tf = card().querySelector('details[data-ac-k="tm:tries"]'); tf.open = true; await sleep(200);
    R.freeList = txt([...card().querySelectorAll('.ac-urow')].find(r => r.querySelector('[data-tm-free]')));
    const tr = [...tf.querySelectorAll('.ac-urow')].find(r => r.querySelector('[data-tm-net]')); R.tryRow = txt(tr);
    tr.querySelector('[data-tm-net]').click(); await yes(); await sleep(500);
    card().querySelector('[data-tm-unnet="198.51.100.20"]').click(); R.unnetBox = await yes(); await sleep(500);
    // ＋ Add person
    const add = root().querySelector('details[data-ac-k="tm:add"]'); add.open = true; await sleep(200);
    const set = (id, v) => { const x = root().querySelector('#' + id); if (x.type === 'checkbox') x.checked = v; else x.value = v; x.dispatchEvent(new W.Event(x.type === 'checkbox' ? 'change' : 'input', { bubbles: true })); };
    set('tm-a-email', ' New.Person '); set('tm-a-name', 'New Person'); set('tm-a-money', true);
    root().querySelector('[data-tm-add]').click(); R.addBox = await yes(); await sleep(600);
    R.addOpen = !!root().querySelector('details[data-ac-k="tm:add"][open]'); R.addEmail = (root().querySelector('#tm-a-email') || {}).value;
    R.rowsAdded = [...root().querySelectorAll('.ac-urow .ac-nm')].map(txt);
    const cn = root().querySelector('.tm-cred'); R.credNew = txt(cn); R.credNewMsg = cn && cn.querySelector('textarea').value;
    // an empty Add: straight to the server, its refusal shown
    root().querySelector('details[data-ac-k="tm:add"]').open = true; await sleep(100);
    root().querySelector('[data-tm-add]').click(); await sleep(600); R.emptyToast = txt(D.getElementById('btoast'));
    // the Log fold of the first person
    if (!root().querySelector('.tm-ed')) { root().querySelector('[data-tm-ed="dev1"]').click(); await sleep(400); }
    const lg = root().querySelector('details[data-ac-k="tm:log:dev1"]'); if (lg) { lg.open = true; await sleep(200); }
    R.log = lg ? [...lg.querySelectorAll('.ac-line')].map(txt) : null;
    // away and back: the hash follows the page; the More tile opens it
    ev('hubHome()'); await sleep(900); R.awayHash = W.location.hash; R.away = scr();
    ev("hubNavPage('more')"); await sleep(700);
    const tile = D.querySelector('#more-grid [data-more="team"]'); R.moreTile = txt(tile);
    if (tile) { tile.click(); await sleep(800); }
    R.back = [scr(), W.location.hash];
    W.history.back(); await sleep(900); R.backStep = [scr(), W.location.hash];
    const t2 = D.querySelector('#more-grid [data-more="team"]'); if (t2) { t2.click(); await sleep(900); }
    // the design guard with every fold open (C-U6)
    await g.openAll(T()); R.dg = g.design(T(), g.facts()); R.width = wide();
    R.alerted = !!W.__alerted;
  }

  async function runTeam(f, name, w, R) {
    const { W, D, ev, vis, txt, wide } = kit(f, R);
    const done = await until(() => D.querySelector('#content .note') || D.querySelector('.screen.on[data-screen=firstopen] #fo-tb, .screen.on[data-screen=firstopen] .fo-card'), 200);
    if (!done) throw new Error('nothing drawn');
    await sleep(1500);
    R.teammode = D.documentElement.classList.contains('teammode');
    R.note = txt(D.querySelector('#content .note,#screens > .note'));
    R.noteHtml = (D.querySelector('#content .note,#screens > .note') || {}).innerHTML || '';
    R.top = txt(D.querySelector('.tm-top'));
    R.logout = vis(D.querySelector('.tm-top button[onclick="tmLogout()"]'));
    R.brandVis = [...D.querySelectorAll('aside .brand .nm,.tm-brand')].filter(vis).map(txt);
    R.title = txt(D.getElementById('tb-title'));
    R.nav = [...D.querySelectorAll('aside button,aside a,.botbar button,.hamb')].filter(vis).map(txt);
    R.ctl = [...D.querySelectorAll('.topbar .tb-ctl > *,#freshness,#tzchip,#nt-bell,.hub-bar')].filter(vis).map(e => e.id || e.className);
    R.picker = [...(D.getElementById('appsel') || { options: [] }).options].map(o => o.text);
    if (name === 'team0') {   // Logout: the POST, then the login form (this mock serves the page again)
      const gone = new Promise(r => f.addEventListener('load', r, { once: true }));
      D.querySelector('.tm-top button[onclick="tmLogout()"]').click(); await Promise.race([gone, sleep(20000)]); await sleep(1500);
      R.afterLogout = f.contentWindow.location.pathname; return;
    }
    if (!D.querySelector('.screen.on[data-screen=firstopen]')) return;
    const S = () => D.querySelector('.screen.on[data-screen=firstopen]');
    if (!await until(() => S().querySelector('#fo-tb tr[data-fo-app]'), 100)) throw new Error('no First open table');
    const all = S().innerHTML;
    R.rows = [...S().querySelectorAll('#fo-tb tr[data-fo-app]')].map(r => r.getAttribute('data-fo-app'));
    R.rowIcons = [...S().querySelectorAll('#fo-tb tr[data-fo-app] .fo-nm')].every(c => c.querySelector('.aicon,img'));
    R.parts = { chips: all.includes('data-fo-filt'), status: all.includes('data-fo-sort="rank"'), usual: all.includes('data-fo-sort="usual"'), weekly: !!S().querySelector('#fo-wk'),
      update: !!S().querySelector('#fo-up'), yesterday: all.includes('>Yesterday</th>') };
    const g = window.__DG(W, sleep);
    R.dgAll = g.design(S(), g.facts()); R.width = wide();
    // a row tap = that app (the picker and the title follow); the phone's Back = All apps
    const row = S().querySelector('#fo-tb tr[data-fo-app="Beta Lens · Example Dev"]') || S().querySelector('#fo-tb tr[data-fo-app]');
    row.click(); await sleep(900);
    R.app = ev('APP'); R.appView = { crumb: txt(S().querySelector('.fo-crumb')), chip: !!S().querySelector('.fo-crumb .hub-st'), apk: txt(D.getElementById('apk-nm')) };
    await until(() => S().querySelector('#fo-ccbx table'), 40);
    const cc = S().innerHTML;
    R.ccParts = { board: !!S().querySelector('#fo-ccbx table'), chips: cc.includes('data-fo-ccfilt'), status: cc.includes('data-fo-ccsort="rank"') };
    await g.openAll(S()); R.dgApp = g.design(S(), g.facts());
    W.history.back(); await sleep(900); R.backApp = ev('APP'); R.backRows = S().querySelectorAll('#fo-tb tr[data-fo-app]').length;
    // the App picker: only the person's apps
    D.getElementById('apk-btn').click(); await sleep(500);
    R.apkList = [...D.querySelectorAll('#apk-list [role=option]')].map(txt);
    const o = [...D.querySelectorAll('#apk-list [role=option]')].find(x => /Beta Lens/.test(x.innerText));
    if (o) { o.click(); await sleep(900); } R.picked = ev('APP');
  }
})().catch(e => { const pre = document.createElement('pre'); pre.id = 'tm'; pre.textContent = JSON.stringify({ errors: [String(e)] }); document.body.appendChild(pre); });
