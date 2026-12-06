// accounts_ui_check.js — the C-U1 checker for ⚙️ Accounts & Apps (D20). tests/test_accounts_ui.py serves it with the engine's mock
// build and made-up /api/* answers, and headless Chrome runs it in an outer page: each case loads the dashboard in a same-origin
// iframe of the case's width (the iframe's width is the page's viewport, so the phone CSS applies), drives the screen the way a
// tap does (element.click()), and the report is written to <pre id="cu1"> for --dump-dom. Example data only.
(async () => {
  const OUT = { cases: {}, errors: [] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 150) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(100); } return null; };
  const CASES = [['owner', 375, 812], ['owner', 1000, 900], ['owner', 1470, 900], ['partner_admin', 375, 812], ['partner_admin', 1470, 900],
    ['partner_lock', 375, 812], ['partner_lock', 1470, 900],   // (D23) a locked partner admin: its "Data not ready" page
    // (D28, C-U11) back from Google (?cn=ok&row=<its line>): the owner with a new Gmail's line for Partner D, Partner A's admin with
    // its own; the owner back from a Reconnect of a line already confirmed
    ['owner_ret', 1470, 900], ['partner_ret', 375, 812], ['owner_ok', 1000, 900],
    // (D26b, C-U12) the owner's own Google Ads card (Partner A the root company): at 375 / 1000 / 1470; back from its Connect with a new
    // line waiting for its Haan; back from a refused one (its flash)
    ['owner_mcc', 375, 812], ['owner_mcc', 1000, 900], ['owner_mcc', 1470, 900], ['owner_mccret', 1000, 900], ['owner_mccerr', 1470, 900]];
  for (const [who, w, h] of CASES) {
    const name = who + '_' + w, R = OUT.cases[name] = { errors: [] };
    document.cookie = 'cu1=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}   // each case starts clean (the page keeps unsaved ticks there)
    // (D26b) the card's Connect was the click before the trip to Google (what cnClick keeps for the way back)
    if (/^owner_mcc(ret|err)$/.test(who)) try { sessionStorage.setItem('cn_t', 'partner-a'); sessionStorage.setItem('cn_o', '1'); } catch (e) {}
    // (D24, C-U7) the tab this browser picked last: the wide owner page opens on it ($ rate); a partner's admin, and (D27) an owner
    // whose browser picked 👥 Users before it went, remembered a tab the page does not have → its first tab
    try { if (name === 'owner_1470') localStorage.setItem('aa_tab', 'fx'); if (who === 'partner_admin' || name === 'owner_1000') localStorage.setItem('aa_tab', 'users'); } catch (e) {}
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:' + h + 'px;border:0;display:block';
    const loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = who === 'owner_mccret' ? '/?cn=ok&row=cn_rowo0123456789ab' : who === 'owner_mccerr' ? '/?cn_err=denied'
      : who === 'owner_ok' ? '/?cn=ok&row=cn_rowa0123456789ab' : /_ret$/.test(who) ? '/?cn=ok&row=cn_rowp0123456789ab' : '/';
    document.body.appendChild(f);
    await Promise.race([loaded, sleep(30000)]);
    try { await run(f, who, w, R); } catch (e) { R.errors.push(String((e && e.stack) || e)); }
    f.remove();
    await sleep(300);
  }
  const pre = document.createElement('pre');
  pre.id = 'cu1';
  pre.textContent = JSON.stringify(OUT);
  document.body.appendChild(pre);

  async function run(f, who, w, R) {
    const W = f.contentWindow, ev = s => (W.__iqEval || W.eval)(s);   // the page's own top-level names (const / let too): D22 runs them inside one function, read through __iqEval
    const lock = who === 'partner_lock';   // its data refused: the lock card with Connect below it, no dashboard
    if (!await until(() => lock ? W.document.querySelector('#cn-root .cn-row') : ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen')"))) throw new Error('no dashboard');
    const D = W.document;   // (taken once the page is in: before its load the frame holds an empty about:blank document)
    const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });   // (a closed <details> keeps its content laid out, unseen)
    const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();   // innerText: a row's parts apart
    const S = () => D.querySelector('.screen.on[data-screen=settings]');
    const { facts, design, openAll, screens } = window.__DG(W, sleep);   // the D23 design guard (check C-U6): tests/design_guard.js
    if (lock) {   // (C-U6) the locked partner's page, every fold open: the guard, the lock card's run lines, Connect, Logout
      const C = D.getElementById('content'); await sleep(500); await openAll(C);
      R.ready = true; R.folds = { all: C.querySelectorAll('details').length, open: C.querySelectorAll('details[open]').length };
      R.design = design(C, facts());
      R.lock = { card: txt(D.getElementById('lock-run')), pill: txt(C.querySelector('.ac-hd .pill')), connect: vis(C.querySelector('#cn-root form button[type=submit]')),
        logins: C.querySelectorAll('#cn-root details.cn-row').length, logout: vis(D.querySelector('a[href="/cdn-cgi/access/logout"]')),
        tabs: !!D.querySelector('.aa-tabs'), aa: !!D.querySelector('[data-aa]'),   // (C-U7) no tab row here: nothing hidden behind a tab
        sw: D.documentElement.scrollWidth, cw: D.documentElement.clientWidth };
      return;
    }
    const q = s => S() && S().querySelector(s);
    const tap = async (e, ms = 400) => { e.click(); await sleep(ms); };
    const type = (e, v) => { e.value = v; e.dispatchEvent(new W.Event('input', { bubbles: true })); };
    // (D28, C-U11) what the page sends (its own fetch), and the browser's own confirm() never used: counted, answered "no"
    const sent = [], f0 = W.fetch;
    W.fetch = function (u, o) { if (o && /^post$/i.test(o.method || '')) sent.push(new W.URL(String(u), W.location.href).pathname); return f0.apply(this, arguments); };
    let nConfirm = 0; W.confirm = () => { nConfirm++; return false; };
    ev("typeof hubNavPage==='function'?hubNavPage('settings'):show('settings')");
    const owner = who.startsWith('owner');
    R.ready = !!await until(() => owner
      ? q('#pu-root details[data-ac-k^="t:"]') && q('#pu-root [data-pu-edit]') && q(who.startsWith('owner_mcc') ? '#cn-own .cn-os .pill' : '[data-cn-s] .pill') && q('details[data-ac-k^="acc:"]')
      : q('#cn-root form') && q('details[data-ac-k^="acc:"]'));
    if (!R.ready) throw new Error('the screen never filled: ' + JSON.stringify({ screen: !!S(), pu: !!q('#pu-root'), rows: !!q('#pu-root details[data-ac-k^="t:"]'),
      users: !!q('#pu-root [data-pu-edit]'), cn: !!q('[data-cn-s] .pill'), acc: !!q('details[data-ac-k^="acc:"]'), cnRoot: !!q('#cn-root form') }));
    await sleep(500);
    R.ownCard = !!D.getElementById('cn-own');   // (D26b) the owner's own Google Ads card: the owner page with one root company only

    // (D24, check C-U7) the screen in tabs, one part at a time: each read below is made in the tab that holds what it reads (a tap on
    // the tab, as a reader does); the screen-wide reads walk every tab
    const tabIds = () => [...S().querySelectorAll('.aa-tabs [role=tab]')].map(b => b.id.replace(/^aa-t-/, ''));
    const inTab = async k => { const b = q('#aa-t-' + k); if (b && b.getAttribute('aria-selected') !== 'true') await tap(b, 300); };
    const T = tabIds(), tabs = T.length ? T : [''];

    // (D28, C-U11) the page's own "Pakka?" box: what it says, its look (the design guard on it), that it fits the window and holds
    // the focus; ask(): a tap → the box, the page under it unmoved → "Ruko" (or Esc) sends nothing (a switch goes back), the focus
    // back on the tapped control → a tap again → "Haan" sends it; plain(): a tap that goes straight on (no box)
    const box = () => D.getElementById('pk-layer'), mv = (e, y0, s0) => [Math.round((e.getBoundingClientRect().top - y0) * 10) / 10, Math.round(W.scrollY - s0)];
    // the keys that scroll, pressed on the box as it opens (at its top): which the page lets through — a box with more to show lets
    // the "down" ones scroll it, every other one is held (the page under it never moves); Space on a button presses it
    const keys = P => { const free = [];
      for (const [k, sh, on] of [['ArrowDown'], ['PageDown'], ['End'], [' '], ['ArrowUp'], ['PageUp'], ['Home'], [' ', 1], [' ', 0, 1]]) {
        const ev = new W.KeyboardEvent('keydown', { key: k, shiftKey: !!sh, bubbles: true, cancelable: true });
        (on ? P.querySelector('.pk-act button') : P).dispatchEvent(ev);
        if (!ev.defaultPrevented) free.push((on ? 'btn:' : '') + (sh ? 'shift+' : '') + (k === ' ' ? 'Space' : k)); }
      return { scroll: P.scrollHeight > P.clientHeight + 1, free }; };
    // a box with more to show (made short here): at its top the "down" keys scroll it, at its end the "up" ones — the rest held
    const tall = b => { const P = b.querySelector('.pk-box'), h = P.style.maxHeight; P.style.maxHeight = '120px';
      const top = keys(P); P.scrollTop = P.scrollHeight; const end = keys(P); P.scrollTop = 0; P.style.maxHeight = h; return { top, end }; };
    const read = b => { const P = b.querySelector('.pk-box'), r = P.getBoundingClientRect();
      return { title: txt(b.querySelector('#pk-h')), who: txt(b.querySelector('.pk-who')), notes: [...b.querySelectorAll('.pk-note')].map(txt),
        btns: [...b.querySelectorAll('.pk-act button')].map(txt), focus: P.contains(D.activeElement), keys: keys(P),
        fits: r.top >= -1 && r.left >= -1 && r.bottom <= W.innerHeight + 1 && r.right <= W.innerWidth + 1, design: design(P, facts()) }; };
    R.pk = {}; R.nobox = {};
    const ask = async (k, e, haan = true, esc = false) => {
      if (!e) { R.pk[k] = 'missing'; return; }
      for (let d = e.closest('details'); d; d = d.parentElement.closest('details')) if (!d.open) d.open = true;
      W.scrollTo(0, e.getBoundingClientRect().top + W.scrollY - W.innerHeight * 0.55); await sleep(200);   // mid-page
      const y0 = e.getBoundingClientRect().top, s0 = W.scrollY, n0 = sent.length, was = e.checked;
      e.focus({ preventScroll: true }); e.click();
      const b = await until(box, 30); if (!b) { R.pk[k] = 'no box'; return; }
      const a = R.pk[k] = read(b); a.moved = mv(e, y0, s0);
      if (esc) D.dispatchEvent(new W.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); else b.querySelector('[data-pk="0"]').click();
      await sleep(400);
      a.ruko = { gone: !box(), sent: sent.slice(n0), back: e.type === 'checkbox' ? e.checked === was : null, focus: D.activeElement === e, moved: mv(e, y0, s0) };
      if (!haan) return;
      e.click(); const b2 = await until(box, 30); if (!b2) { a.haan = 'no box'; return; }
      b2.querySelector('[data-pk="1"]').click();
      a.haan = (await until(() => sent.length > n0 && sent.slice(n0), 30)) || [];
    };
    const plain = async (k, e, ms = 1200) => { const n0 = sent.length; e.click(); await sleep(200); const b = !!box(); await sleep(ms); R.nobox[k] = { box: b, sent: sent.slice(n0) }; };
    if (who.startsWith('owner_mcc')) return mcc();
    if (who !== 'owner' && who !== 'partner_admin') return back();

    // (D26b, C-U12) the owner's own Google Ads (MCC) card: above the tab bar, on screen in every tab, in no company's row; its closed line
    // (its name + a pill per state) opens by a tap where it is (the page never jumps); every fold in it open: the design guard, nothing
    // sideways; its Connect Google Ads only, on the root company; the root company's own Connect without Google Ads and without the
    // card's lines; a card line's Disconnect asks in the page's box ("Owner · sab partners"; Ruko: nothing sent). owner_mccret: back
    // from Google, its new line's box, then Haan; owner_mccerr: a refused Connect's flash in the card, not in the root company's row
    async function mcc() {
      const C = () => D.getElementById('cn-own'), dt = () => C().querySelector(':scope > details'), sm = () => dt().querySelector(':scope > summary');
      const bar = () => q('.aa-tabs'), pills = () => [...sm().querySelectorAll('.pill')].map(txt), blk = () => C().querySelector('[data-cn-t]');
      const rb = () => q('#pu-root [data-cn-t="partner-a"]'), lines = b => [...b.querySelectorAll('details.cn-row:not([data-cn-k$="|m"])')].map(d => d.getAttribute('data-cn-k'));
      const M = R.mcc = { title: txt(sm().querySelector('h3')), inScreen: S().contains(C()), inRow: !!C().closest('#pu-root,details[data-ac-k^="t:"]') };
      M.above = !!bar() && !!(C().compareDocumentPosition(bar()) & 4) && C().getBoundingClientRect().bottom <= bar().getBoundingClientRect().top + 1;
      M.tabs = {}; for (const k of T) { await inTab(k); M.tabs[k] = vis(sm()); }
      await inTab('partners');
      if (who === 'owner_mccret') {
        const b = await until(box, 150); if (!b) throw new Error('no Connect box');
        M.ret = { first: Object.assign(read(b), { secs: [...b.querySelectorAll('.cn-sec')].map(s => [txt(s.querySelector('.cn-sh')), txt(s.querySelector('.cn-km'))].filter(Boolean).join(' | ')) }),
          open: dt().open, wait: pills() };
        const n0 = sent.length; b.querySelector('[data-pk="1"]').click(); await until(() => sent.length > n0, 30); await sleep(1500);
        M.ret.after = { gone: !box(), sent: sent.slice(n0), toast: txt(D.getElementById('btoast')), pills: pills(), lines: lines(blk()) };
        return; }
      if (who === 'owner_mccerr') { M.err = { open: dt().open, card: txt(blk()), root: rb() ? txt(rb()) : null }; return; }
      M.closed = { open: dt().open, pills: pills() };
      W.scrollTo(0, 0); await sleep(150);
      const y0 = sm().getBoundingClientRect().top, s0 = W.scrollY; await tap(sm(), 400);
      M.tapped = { open: dt().open, dy: Math.round((sm().getBoundingClientRect().top - y0) * 10) / 10, ds: Math.round(W.scrollY - s0) };
      await openAll(C()); await sleep(300);
      M.design = design(C(), facts());
      const cw = D.documentElement.clientWidth;
      M.wide = { sw: D.documentElement.scrollWidth, cw, sticks: [...C().querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > cw + 1 || r.left < -1); }).length };
      M.form = [...blk().querySelectorAll('form')].map(f => [f.getAttribute('action'), f.getAttribute('method'), [...f.querySelectorAll('input')].map(i => i.type + ':' + i.name + '=' + i.value), txt(f.querySelector('button'))]);
      M.hint = txt(blk().querySelector('.cn-hint')); M.line = txt(C().querySelector('.ac-in > .ac-line'));
      M.lines = lines(blk()); M.match = !!blk().querySelector('details[data-cn-k$="|m"]');
      M.logins = [...blk().querySelectorAll('details.cn-row')].map(d => ({ name: txt(d.querySelector('summary .ac-nm')), pills: [...d.querySelector('summary').querySelectorAll('.pill')].map(txt) }));
      M.root = rb() && { ticks: [...rb().querySelectorAll('input[name=p]')].map(i => i.value), lines: lines(rb()), match: !!rb().querySelector('details[data-cn-k$="|m"]') };
      await ask('oaDisc', C().querySelector('[data-cn-del="cn_rowm0123456789ab"]'), false);
      R.browserConfirm = nConfirm;
    }

    // back from Google (?cn=ok&row=<id>): the line's box, once the lists are read. A new Gmail's line waits for its "Haan" — the owner
    // closes the box (✕: nothing sent, the line says it waits, its partner's row too), taps the line's "Pakka karein" and says Haan;
    // the partner's admin says Nahi (the line goes). A line already confirmed (owner_ok): "Theek hai" only, nothing sent.
    async function back() {
      const P0 = 'cn_rowp0123456789ab', lq = id => '[data-cn-k="' + id + '"]';
      const b = await until(box, 150); if (!b) throw new Error('no Connect box');
      R.ret = { tall: tall(b), first: Object.assign(read(b), { secs: [...b.querySelectorAll('.cn-sec')].map(s => [txt(s.querySelector('.cn-sh')), txt(s.querySelector('.cn-km'))].filter(Boolean).join(' | ')),
        accts: [...b.querySelectorAll('.cn-gh')].map(txt) }) };
      const n0 = sent.length;
      if (who === 'owner_ok') { b.querySelector('[data-pk="1"]').click(); await sleep(800); R.ret.after = { gone: !box(), sent: sent.slice(n0) };
        // a user's Save that changes nothing (its Edit, the role as it was): straight on, no box
        await inTab('partners'); await tap(q('[data-pu-edit="viewer@example.test"][data-t="partner-a"]'), 400); await plain('same', q('[data-pu-save="partner-a"]')); return; }
      if (who === 'partner_ret') {
        b.querySelector('[data-pk="0"]').click(); await until(() => sent.length > n0, 30); await sleep(1000);
        R.ret.after = { gone: !box(), sent: sent.slice(n0), toast: txt(D.getElementById('btoast')), line: !!q(lq(P0)) };
        const o = q(lq('cn_rowq0123456789ab'));   // the owner's line for this company, waiting: it says so; only the owner answers it
        R.ret.ownerLine = o && { pills: [...o.querySelector('summary').querySelectorAll('.pill')].map(txt), note: txt(o.querySelector('.cn-do')),
          ok: !!o.querySelector('[data-cn-ok]'), del: !!o.querySelector('[data-cn-del]') };
        return; }
      b.querySelector('.pk-x').click(); await sleep(400);
      R.ret.closed = { gone: !box(), sent: sent.slice(n0) };
      await inTab('partners');
      const row = () => q('details[data-ac-k="t:partner-d"]'), ln = () => q(lq(P0));
      if (!row().open) await tap(row().querySelector('summary'), 300);
      if (!ln().open) await tap(ln().querySelector('summary'), 300);
      const pills = () => [...ln().querySelector('summary').querySelectorAll('.pill')].map(txt), tips = () => [...ln().querySelector('summary').querySelectorAll('.pill[title]')].map(p => p.title);
      R.ret.wait = { row: txt(row().querySelector('summary')), pills: pills(), tips: tips(), note: txt(ln().querySelector('.cn-do')), ok: vis(ln().querySelector('[data-cn-ok="' + P0 + '"]')),
        data: [...row().querySelectorAll('.ac-line')].map(txt).find(t => t.startsWith('⏳ Pehla data')) || '', design: design(row(), facts()) };
      ln().querySelector('[data-cn-ok]').click(); const b2 = await until(box, 30);
      R.ret.again = b2 && { title: txt(b2.querySelector('#pk-h')), btns: [...b2.querySelectorAll('.pk-act button')].map(txt) };
      if (!b2) return;
      b2.querySelector('[data-pk="1"]').click(); await until(() => sent.length > n0, 30); await sleep(1500);
      R.ret.after = { gone: !box(), sent: sent.slice(n0), toast: txt(D.getElementById('btoast')), pills: ln() ? pills() : null, tips: ln() ? tips() : null, row: txt(row().querySelector('summary')) };
    }
    R.tabs ={ ids: T, start: S().dataset.aa || '', parts: {}, labels: {}, sel: {}, heads: {} };
    const bar = q('.aa-tabs');
    if (bar) R.tabs.bar = { sw: bar.scrollWidth, cw: bar.clientWidth, btnH: [...bar.querySelectorAll('[role=tab]')].map(b => Math.round(b.getBoundingClientRect().height)),
      logout: !!(bar.parentElement && bar.parentElement.querySelector(':scope > a[href="/cdn-cgi/access/logout"]')) };
    for (const k of T) {
      await inTab(k);
      const b = q('#aa-t-' + k), wd = b.querySelector('.aa-wd');
      R.tabs.parts[k] = [...new Set([...S().querySelectorAll('[data-aa-p]')].filter(vis).map(p => p.getAttribute('data-aa-p')))];   // the parts on screen
      R.tabs.labels[k] = { wide: vis(wd), name: vis(wd) ? wd.firstChild.textContent : txt(b.querySelector('.aa-nr')), n: (b.querySelector('.aa-c') || {}).textContent || '', nv: vis(b.querySelector('.aa-c')),
        part: (q('[data-aa-p="' + k + '"] > .ac-hd > .ac-n') || {}).textContent || '' };   // (the count its part's own hidden title row carries)
      R.tabs.sel[k] = [...S().querySelectorAll('.aa-tabs [aria-selected=true]')].map(x => x.id.replace(/^aa-t-/, ''));
      R.tabs.heads[k] = [...S().querySelectorAll('[data-aa-p] > .ac-hd, #cn-root > h3')].filter(vis).map(txt);   // a part's own title row: none (the tab names it)
    }
    // a tab panel per part, named by its tab; each tab controls its part
    R.tabs.panels = [...S().querySelectorAll('[data-aa-p]')].map(p => [p.getAttribute('data-aa-p'), p.getAttribute('role'), p.getAttribute('aria-labelledby')]);
    R.tabs.controls = [...S().querySelectorAll('.aa-tabs [role=tab]')].map(b => { const p = D.getElementById(b.getAttribute('aria-controls')); return p ? p.getAttribute('data-aa-p') : null; });
    if (T.length) {   // the screen built again (a tick, a save: rerenderSettings; the 5-minute reload: rerender): the same tab, and this
      // browser remembers it — a new screen element each time (a real rebuild, not the old one shown again)
      const k = T[T.length - 1]; await inTab(k);
      const s0 = S(); ev('rerenderSettings()'); await sleep(400); const s1 = S(), a1 = s1 ? s1.dataset.aa || '' : '';
      ev('rerender()'); await sleep(800); const s2 = S();
      R.tabs.redraw = [k, a1, s2 ? s2.dataset.aa || '' : '', W.localStorage.getItem('aa_tab'), !!s1 && s1 !== s0 && !!s2 && s2 !== s1];
      await inTab(T[0]);
    }

    // one row each; a row's details only after a tap on it
    const rowsOf = sel => [...S().querySelectorAll(sel)].map(d => ({ text: txt(d.querySelector('summary') || d), h: Math.round((d.querySelector('summary') || d).getBoundingClientRect().height),
      line: [...d.querySelectorAll('.ac-line')].map(x => x.textContent).join(' | ') }));   // D26: a partner's lines (its failed run's too)
    await inTab('partners'); R.partners = rowsOf('#pu-root details.ac-row[data-ac-k^="t:"]');
    await inTab('accounts'); R.accounts = rowsOf('details.ac-row[data-ac-k^="acc:"]');
    const firstT = q('#pu-root details[data-ac-k^="t:"]'), firstA = q('details[data-ac-k^="acc:"]');
    await inTab('partners');
    const closedT = !!firstT && !firstT.open && !vis(firstT.querySelector('.ac-grid')) && !vis(firstT.querySelector('.ac-urow'));
    if (firstT) await tap(firstT.querySelector('summary'));
    // (D27) its users inside it; an "OTP on" partner has its pill alone (the OTP line + 🔄 only when something is wrong)
    const openedT = !!firstT && firstT.open && vis(firstT.querySelector('.ac-grid')) && vis(firstT.querySelector('.ac-urow')) && vis(firstT.querySelector('[data-cn-t] form'))
      && !firstT.querySelector('[data-pu-acc]');
    await inTab('accounts');
    R.closed = { partner: closedT, account: !firstA.open && !vis(firstA.querySelector('.ac-app')) };
    await tap(firstA.querySelector('summary'));
    R.opened = { partner: openedT, account: firstA.open && vis(firstA.querySelector('.ac-app')) };
    // every other fold open, tab by tab — the forms, the second partner, and (D23) the folds inside them too: each Connect login, its
    // IDs, the Match (the D20 check opened the rows only, so the raw Kya mila inside never met it) — and a $ rate row in Edit. (A fold
    // no tab shows stays shut: the count below then fails.)
    for (const k of tabs) { await inTab(k); for (const d of S().querySelectorAll('details')) if (!d.open && vis(d.querySelector('summary'))) await tap(d.querySelector('summary'), 150); }
    // (D27) each partner's users inside its row (a user of two partners in both), read on screen with the rows open
    await inTab('partners');
    R.users = [...S().querySelectorAll('#pu-root details[data-ac-k^="t:"] .ac-urow')].filter(r => r.querySelector('[data-pu-edit]')).map(r => ({
      text: txt(r), h: Math.round(r.getBoundingClientRect().height), edit: vis(r.querySelector('[data-pu-edit]')), del: vis(r.querySelector('[data-pu-del]')),
      t: r.querySelector('[data-pu-edit]').getAttribute('data-t') }));    await inTab('fx');
    const fxEd = q('[data-fxm-ed]');
    R.fxEdit = !!fxEd;
    if (fxEd) await tap(fxEd);
    R.fxInput = vis(q('#fxm-in'));
    await sleep(300);
    R.folds = { all: S().querySelectorAll('details').length, open: S().querySelectorAll('details[open]').length };
    // the guard's own id rule on a known case: an id a <wbr> splits outside a chip is one finding; the same id inside a chip none
    const pr = D.createElement('div'), pid = 'properties/<wbr>' + '7'.repeat(9);
    pr.innerHTML = '<p>' + pid + '</p><p><span class="tid">' + pid + '</span></p>'; S().appendChild(pr);
    R.selfId = design(pr, facts()).ids.length; pr.remove();

    // (C-U7) a tap on a tab, scrolled down the longest tab (every fold open) till the tab row sits at the window's top: the row stays
    // where it is on screen (a shorter tab would otherwise pull the page up under the reader); scrolled back up, the blank held for
    // it goes (the screen ends at its own end, or at the window's bottom)
    if (T.length > 1) {
      const lens = {}; for (const k of T) { await inTab(k); lens[k] = S().getBoundingClientRect().height; }
      const long = T.reduce((a, k) => (lens[k] > lens[a] ? k : a), T[0]), short = T.reduce((a, k) => (lens[k] < lens[a] ? k : a), T[0]);
      const barY = () => q('.aa-tabs').getBoundingClientRect().top;
      const down = async () => { await inTab(long); W.scrollTo(0, 0); S().style.minHeight = ''; await sleep(150); W.scrollTo(0, barY() + W.scrollY - 8); await sleep(250); };
      R.jump = { long, short, lens: Object.fromEntries(T.map(k => [k, Math.round(lens[k])])), taps: [] };
      await down();
      for (const k of T.filter(x => x !== long).concat([long])) {
        const y0 = barY(), sy = W.scrollY; await tap(q('#aa-t-' + k), 350); R.jump.taps.push([k, Math.round((barY() - y0) * 10) / 10, Math.round(sy)]); }
      await down(); await tap(q('#aa-t-' + short), 350);
      // the screen built again while that blank is held (a tick, a save: rerenderSettings; the 5-minute reload: rerender): nothing
      // under the reader moves, and the blank is still held
      const y1 = barY(); ev('rerenderSettings()'); await sleep(400); const y2 = barY(); ev('rerender()'); await sleep(800); const y3 = barY();
      R.jump.rebuild = [Math.round((y2 - y1) * 10) / 10, Math.round((y3 - y1) * 10) / 10, !!S().style.minHeight];
      // (headless Chrome on its virtual clock sends no scroll event for a scrollTo: the one a browser sends as the reader scrolls up)
      const held = S().style.minHeight; W.scrollTo(0, 0); W.dispatchEvent(new W.Event('scroll')); await sleep(500);
      const end = Math.max(...[...S().children].filter(vis).map(c => c.getBoundingClientRect().bottom));
      R.jump.release = { held: !!held, bottom: Math.round(S().getBoundingClientRect().bottom), end: Math.round(end), vh: W.innerHeight, y: W.scrollY };
    }

    // the screen-wide reads, in every tab (what more than one tab shows — the tab row — counted once)
    const rect = e => e.getBoundingClientRect(), flow = s => W.getComputedStyle(s).position !== 'absolute';
    const beside = e => { const r = rect(e); return [...e.parentElement.children].filter(s => s !== e && vis(s) && flow(s) && rect(s).width)
      .filter(s => { const q = rect(s); return q.bottom > r.top + 1 && q.top < r.bottom - 1; }); };   // the in-flow siblings on its line
    const split = e => [...e.childNodes].some(n => { if (n.nodeType !== 3 || !n.textContent.trim()) return false;   // a text run on 2+ lines
      const g = D.createRange(); g.selectNodeContents(n); const Q = [...g.getClientRects()].filter(x => x.width); return Q.some(x => x.top >= Q[0].bottom - 1); });
    const ALONE = ['.cn-row>summary .ac-nm', '.cn-row>summary .ac-sub', '.ac-sm:has(>.tid)>.ac-nm', '.ac-sm:has(.pill)>.ac-sub:last-child', '.ac-urow>.ac-nm', '.cn-idn'];
    const yMid = r => (r.top + r.bottom) / 2, line1 = e => { const g = D.createRange(); g.selectNodeContents(e); return [...g.getClientRects()].find(x => x.width) || rect(e); };
    const de = D.documentElement, cw = de.clientWidth, scrolls = e => { for (let a = e.parentElement; a && a !== D.body; a = a.parentElement) {
      if (/auto|scroll|hidden|clip/.test(W.getComputedStyle(a).overflowX)) return true; } return false; };
    const title = txt(D.getElementById('tb-title'));
    const look = () => {
      // (C-U6) Connect: each Google login one row (its name + a pill per product), each app one line with its logo, every id in a chip
      const cn = [...S().querySelectorAll('[data-cn-t],#cn-root')].find(x => x.querySelector('.cn-row') && vis(x));
      return {
        design: design(S(), facts()),
        cn: cn ? {
          logins: [...cn.querySelectorAll('details.cn-row:not([data-cn-k$="|m"])')].map(d => ({ name: txt(d.querySelector('summary .ac-nm')),
            pills: [...d.querySelector('summary').querySelectorAll('.pill')].map(txt), h: Math.round(d.querySelector('summary').getBoundingClientRect().height) })),
          apps: cn.querySelectorAll('.cn-app').length, appsNoLogo: [...cn.querySelectorAll('.cn-app')].filter(a => !a.querySelector(':scope > .aicon')).map(txt),
          // each login's Apps: one line per app — its name | its package | its pills
          lines: [...cn.querySelectorAll('details.cn-row:not([data-cn-k$="|m"])')].map(d => [...d.querySelectorAll('.cn-apps .cn-app')].map(a =>
            [txt(a.querySelector('.cn-nm')), txt(a.querySelector('.cn-pk')), [...a.querySelectorAll('.pill')].map(txt).join(' ')].join(' | '))),
          chips: cn.querySelectorAll('.tid').length, match: [...cn.querySelectorAll('details[data-cn-k$="|m"] .cn-app')].map(a => txt(a.querySelector('.cn-nm')) + ' | ' + [...a.querySelectorAll('.pill')].map(txt).join(' ')),
        } : null,
        // (D23 design, C-U6) the designer's layout rules, measured on the real layout (every fold open)
        lay: {
          // a phone: a row's name (its "by" / count line too) alone on its line, whatever the text's length
          alone: Object.fromEntries(ALONE.map(sel => { const E = [...S().querySelectorAll(sel)].filter(vis);
            return [sel, [E.length, E.filter(e => beside(e).length).map(e => txt(e).slice(0, 40))]]; })),
          // an IDs row: [its logo left of the name, its chips' box from the name's left edge (never under the logo), that box's x,
          // every chip inside that box (a chip that wraps stays in the chips' column), the name on its first chip's line (beside
          // it: the middles of the first lines of the name and the chip ≤ 4 px apart — not in the middle of 2+ chip lines; on a
          // phone the name has its own line)]
          idr: [...S().querySelectorAll('.cn-idr')].filter(vis).map(r => { const ic = r.querySelector(':scope>.cn-ic'), n = r.querySelector(':scope>.cn-idn'), g = r.querySelector(':scope>.cn-idv'), c = [...r.querySelectorAll('.tid')];
            return [!!ic && rect(ic).right <= rect(n).left + 1, !!g && rect(g).left >= rect(n).left - 1, g ? Math.round(rect(g).left - rect(r).left) : null,
              !!g && c.length > 0 && c.every(x => rect(x).left >= rect(g).left - 1),
              !c.length || rect(c[0]).top >= rect(n).bottom - 1 || Math.abs(yMid(line1(n)) - yMid(line1(c[0]))) <= 4]; }),
          chipSplit: [...S().querySelectorAll('.tid')].filter(vis).filter(split).map(txt),        // an id breaks only at its <wbr>
          fxMonth: [...S().querySelectorAll('tr[data-fxm]>td.nm')].filter(vis).map(split),        // a $ rate month on one line
          gh: [...S().querySelectorAll('.cn-gh')].filter(vis).map(e => W.getComputedStyle(e).fontWeight),   // a quiet account line
        },
        ctl: [...S().querySelectorAll('input:not([type=hidden]),select,button,textarea')].filter(vis),
        // nothing sticks out sideways (every fold open)
        sw: de.scrollWidth,
        sticks: [...S().querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > cw + 1 || r.left < -1) && !scrolls(e); })
          .slice(0, 5).map(e => e.tagName.toLowerCase() + '.' + [...e.classList].join('.') + ' ' + txt(e).slice(0, 40)),
        // the screen's name once: the top bar, never again on the screen
        titleN: [...S().querySelectorAll('*')].filter(e => vis(e) && txt(e) === title && ![...e.children].some(c => txt(c) === title)).length,
        heads: [...S().querySelectorAll('h1,h2')].filter(vis).map(txt),
      };
    };
    const LK = []; for (const k of tabs) { await inTab(k); await sleep(100); LK.push(look()); }
    const cat = f => [...new Set(LK.flatMap(f))], lays = LK.map(x => x.lay);
    R.design = { ids: cat(x => x.design.ids).slice(0, 8), dump: cat(x => x.design.dump).slice(0, 8), noIcon: cat(x => x.design.noIcon).slice(0, 8), wide: cat(x => x.design.wide) };
    R.cn = LK.map(x => x.cn).find(Boolean) || null;
    R.lay = {
      alone: w <= 480 ? Object.fromEntries(ALONE.map(sel => [sel, [lays.reduce((a, l) => a + l.alone[sel][0], 0), lays.flatMap(l => l.alone[sel][1])]])) : null,
      idr: lays.flatMap(l => l.idr), chipSplit: lays.flatMap(l => l.chipSplit), fxMonth: lays.flatMap(l => l.fxMonth), gh: [...new Set(lays.flatMap(l => l.gh))],
    };

    // no browser-default control: a light box, black text, an outset / inset border, or a checkbox the browser draws
    const rgb = s => { const m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)/.exec(s); return m ? [+m[1], +m[2], +m[3], m[4] == null ? 1 : +m[4]] : null; };
    const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
    const ctl = cat(x => x.ctl);
    R.controls = ctl.length;
    R.kinds = [...new Set(ctl.map(e => e.tagName.toLowerCase() + (e.type && e.tagName === 'INPUT' ? ':' + e.type : '')))].sort();
    R.bad = [];
    for (const e of ctl) {
      const cs = W.getComputedStyle(e), why = [], box = e.type === 'checkbox' || e.type === 'radio';
      if (box) { if (cs.appearance !== 'none') why.push('drawn by the browser (appearance ' + cs.appearance + ')'); }
      else {
        const bg = rgb(cs.backgroundColor), fg = rgb(cs.color);
        if (!bg || !fg) why.push('colour ' + cs.backgroundColor + ' / ' + cs.color);
        else {
          if (bg[3] >= 0.5 && Math.min(bg[0], bg[1], bg[2]) >= 200) why.push('light box ' + cs.backgroundColor);
          if (lum(fg) < 0.2) why.push('dark text ' + cs.color);
        }
        if (/outset|inset/.test(cs.borderTopStyle)) why.push('default border ' + cs.borderTopStyle);
      }
      if (why.length) R.bad.push(e.outerHTML.slice(0, 120) + ' — ' + why.join(', '));
    }
    R.width = { sw: Math.max(...LK.map(x => x.sw)), cw, inner: W.innerWidth };
    R.sticksOut = cat(x => x.sticks).slice(0, 5);
    R.title = title;
    R.titleOnScreen = Math.max(...LK.map(x => x.titleN));
    R.headings = cat(x => x.heads);

    // D20b: owner wording stays off a partner's $ rate row; the strip keeps no App / Period / month (this page reads none) so the company picker fits
    await inTab('fx'); R.fxHead = txt(q('#fxm-card .ac-in > .muted'));
    R.strip = { shown: ['apk', 'rangectl', 'rangecustom', 'rangemon', 'smp-pick'].filter(id => { const e = D.getElementById(id); return e && W.getComputedStyle(e).display !== 'none'; }), screen: D.body.getAttribute('data-screen') };
    const tp = D.getElementById('tpick'); tp.innerHTML = '<option>Partner A</option><option>Partner B</option>'; tp.style.display = '';
    const tbar = D.querySelector('.topbar'), tr = tp.getBoundingClientRect();
    R.strip.tpick = { left: Math.round(tr.left), right: Math.round(tr.right), cw, shown: vis(tp), barSW: tbar.scrollWidth, barCW: tbar.clientWidth };
    tp.style.display = 'none';

    if (!owner) {
      if (w !== 1000) R.screens = await screens();
      R.logout = vis(D.querySelector('a[href="/cdn-cgi/access/logout"]'));
      await inTab('connect'); R.connect = vis(q('#cn-root form button[type=submit]'));
      // (D28) its own Gmail's line: Disconnect asks first in the page's box — Esc: nothing sent
      await ask('disc', q('#cn-root [data-cn-del="cn_rowb0123456789ab"]'), false, true); R.browserConfirm = nConfirm;
      R.puRoot = !!D.getElementById('pu-root');
      await inTab('accounts'); R.saveVisible = [...S().querySelectorAll('button')].filter(b => vis(b) && /Save/.test(b.textContent)).map(txt);
      return;
    }

    // hooks: each action of the old screen is still on it
    const has = s => !!q(s);
    R.hooks = {
      seatLine: txt(D.getElementById('seatbn')), addPartner: has('[data-pu-tadd]') && has('#pu-tid') && has('#pu-tname') && has('#pu-thost'),
      addUser: has('[data-pu-save]') && has('[data-pu-uf="email"]') && has('[data-pu-uf="role"]'), edit: has('[data-pu-edit]'), del: has('[data-pu-del]'),
      userForms: [...S().querySelectorAll('details[data-ac-k^="uf:"]')].map(d => d.getAttribute('data-ac-k') + '|' + (d.querySelector('[data-pu-save]') || { dataset: {} }).dataset.puSave),
      otp: S().querySelectorAll('[data-pu-acc]').length, sections: S().querySelectorAll('input[data-pt][data-ps]').length,
      connect: [...S().querySelectorAll('[data-cn-t] form')].map(x => x.getAttribute('action') + '|' + x.getAttribute('method') + '|' + (x.querySelector('input[name=tenant]') || {}).value),
      appTicks: S().querySelectorAll('.ac-app input[type=checkbox]').length, selectAll: has('button[onclick*="appPickAll"]'),
      saveNames: has('button[onclick="accNameSave()"]'), saveApps: has('button[onclick="appPickSave()"]'), accName: has('input[id^="accname-"]'),
      fxSave: has('button[onclick^="fxmSave"]'),
    };
    // (C-U7) each of them on screen in one of the tabs: every action of the old screen in reach
    const HOOK = { addPartner: '[data-pu-tadd]', addUser: '[data-pu-save]', edit: '[data-pu-edit]', del: '[data-pu-del]', otp: '[data-pu-acc]',
      sections: 'input[data-pt][data-ps]', connect: '[data-cn-t] form', appTicks: '.ac-app input[type=checkbox]', selectAll: 'button[onclick*="appPickAll"]',
      saveNames: 'button[onclick="accNameSave()"]', saveApps: 'button[onclick="appPickSave()"]', accName: 'input[id^="accname-"]', fxSave: 'button[onclick^="fxmSave"]' };
    R.reach = {};
    for (const k of T) { await inTab(k); for (const [h, sel] of Object.entries(HOOK)) if ([...S().querySelectorAll(sel)].some(vis)) (R.reach[h] = R.reach[h] || []).push(k); }

    // a tapped switch / tick stays where it was when the screen is drawn again
    const mid = (e) => { W.scrollTo(0, e.getBoundingClientRect().top + W.scrollY - W.innerHeight * 0.55); };
    const stay = async (sel, ms = 1200, k) => {
      const e = q(sel); if (!e) return 'missing ' + sel;
      mid(e); await sleep(200);
      const y0 = e.getBoundingClientRect().top, sy0 = W.scrollY;
      if (k) await ask(k, e); else e.click();   // (D28) a section switch asks first: Ruko, then Haan
      await until(() => !e.isConnected, 40);
      await sleep(ms);
      const n = q(sel); if (!n) return 'gone ' + sel;
      return { dy: Math.round((n.getBoundingClientRect().top - y0) * 10) / 10, scrolled: sy0 > 0, rebuilt: !e.isConnected };
    };
    const sw = [...S().querySelectorAll('input[data-pt][data-ps]')].filter(x => !x.disabled), swPick = sw[Math.floor(sw.length / 2)];
    R.stay = {};
    await inTab('partners'); if (swPick) R.stay.section = await stay('input[data-pt="' + swPick.dataset.pt + '"][data-ps="' + swPick.dataset.ps + '"]', 1200, 'section');
    const ticks = [...S().querySelectorAll('.ac-app input[onchange^="appPickToggle"]')], tk = ticks[Math.floor(ticks.length / 2)];
    await inTab('accounts'); if (tk) R.stay.app = await stay('input[onchange="' + tk.getAttribute('onchange') + '"]', 600);

    // the actions, each through the page's own handlers (the local server records what reaches it); (D28, C-U11) one that changes a
    // company asks first in the page's own box (ask: Ruko sends nothing, Haan sends it); Connect, 🔄 OTP and the Save buttons go
    // straight on (plain)
    await inTab('partners');
    type(q('#pu-tid'), 'partner-c'); type(q('#pu-tname'), 'Partner C'); type(q('#pu-thost'), 'c');   // (D25: the name alone, the domain follows)
    await ask('tadd', q('[data-pu-tadd]')); await sleep(1200);
    // (D27) a user's Edit / Save / Delete in the row of the partner it is drawn in (read where a reader sees it: the Partners tab)
    await tap(q('[data-pu-edit="viewer@example.test"][data-t="partner-a"]'), 400);
    const uf = q('details[data-ac-k="uf:partner-a"]');
    R.editForm = { email: !!q('[data-pu-uf="email"][data-t="partner-a"]'), role: q('[data-pu-uf="role"][data-t="partner-a"]').value, open: uf.open, sum: txt(uf.querySelector('summary')) };
    q('[data-pu-uf="role"][data-t="partner-a"]').value = 'partner_admin';    // (D28) its role changed: asked first
    await ask('role', q('[data-pu-save="partner-a"]')); await sleep(1200);
    type(q('[data-pu-uf="email"][data-t="partner-b"]'), 'new.user@example.test');   // (D28) a new user of Partner B: asked first
    await ask('uadd', q('[data-pu-save="partner-b"]')); await sleep(1200);
    await ask('remove', q('[data-pu-del="staff@example.test"][data-t="partner-b"]')); await sleep(1200);   // a staff of A and B: off B only
    await ask('delete', q('[data-pu-del="viewer@example.test"][data-t="partner-a"]')); await sleep(1200);   // its only company: deleted
    await plain('otp', q('[data-pu-acc="partner-b"]'));
    // Connect leaves for Google at once: its form's own submit (caught here before the frame leaves) — no box
    let went = null; const stop = e => { went = !e.defaultPrevented; e.preventDefault(); };
    D.addEventListener('submit', stop); q('[data-cn-t="partner-a"] form').requestSubmit(); await sleep(300); D.removeEventListener('submit', stop);
    R.nobox.connect = { box: !!box(), went };
    await inTab('accounts');
    const nm = q('input[id^="accname-"]'); type(nm, 'Main Demo');
    await plain('names', q('button[onclick="accNameSave()"]'));
    await plain('apps', q('button[onclick="appPickSave()"]'));
    await inTab('fx');
    if (!q('#fxm-in') && q('[data-fxm-ed]')) await tap(q('[data-fxm-ed]'));
    if (q('#fxm-in')) { q('#fxm-in').value = '86.40'; await plain('fx', q('button[onclick^="fxmSave"]')); }
    await inTab('partners');
    await ask('disc', q('[data-cn-del="cn_rowb0123456789ab"]')); await sleep(1200);   // a Gmail's Connect line: Disconnect
    R.browserConfirm = nConfirm;

    if (w <= 480) {   // the account named above, drawn again: its name alone on line 1, its id chip after it
      ev("typeof hubNavPage==='function'?hubNavPage('settings'):show('settings')"); await sleep(800); await inTab('accounts');
      const E = [...S().querySelectorAll('.ac-sm:has(>.tid)>.ac-nm')].filter(vis); R.named = [E.length, E.filter(e => beside(e).length).map(txt)]; }
    if (w !== 1000) R.screens = await screens();
    if (w === 1470) {   // the two other left-nav screens that drew their name again under the top bar: no longer
      R.hub = {};
      for (const p of ['alerts', 'reco']) {
        ev("hubNavPage('" + p + "')");
        await sleep(800);
        const scr = D.querySelector('.screen.on'), h = scr && scr.querySelector(':scope > h2.sc:first-child');
        R.hub[p] = { screen: scr ? scr.dataset.screen : '', ownName: h ? (vis(h) ? txt(h) : '') : 'none drawn' };
      }
    }
  }
})().catch(e => { const pre = document.createElement('pre'); pre.id = 'cu1'; pre.textContent = JSON.stringify({ errors: [String(e)] }); document.body.appendChild(pre); });
