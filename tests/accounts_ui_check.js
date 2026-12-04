// accounts_ui_check.js — the C-U1 checker for ⚙️ Accounts & Apps (D20). tests/test_accounts_ui.py serves it with the engine's mock
// build and made-up /api/* answers, and headless Chrome runs it in an outer page: each case loads the dashboard in a same-origin
// iframe of the case's width (the iframe's width is the page's viewport, so the phone CSS applies), drives the screen the way a
// tap does (element.click()), and the report is written to <pre id="cu1"> for --dump-dom. Example data only.
(async () => {
  const OUT = { cases: {}, errors: [] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 150) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(100); } return null; };
  const CASES = [['owner', 375, 812], ['owner', 1000, 900], ['owner', 1470, 900], ['partner_admin', 375, 812], ['partner_admin', 1470, 900],
    ['partner_lock', 375, 812], ['partner_lock', 1470, 900]];   // (D23) a locked partner admin: its "Data not ready" page
  for (const [who, w, h] of CASES) {
    const name = who + '_' + w, R = OUT.cases[name] = { errors: [] };
    document.cookie = 'cu1=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}   // each case starts clean (the page keeps unsaved ticks there)
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:' + h + 'px;border:0;display:block';
    const loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = '/';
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
        sw: D.documentElement.scrollWidth, cw: D.documentElement.clientWidth };
      return;
    }
    const q = s => S() && S().querySelector(s);
    const tap = async (e, ms = 400) => { e.click(); await sleep(ms); };
    const type = (e, v) => { e.value = v; e.dispatchEvent(new W.Event('input', { bubbles: true })); };
    ev("typeof hubNavPage==='function'?hubNavPage('settings'):show('settings')");
    const owner = who === 'owner';
    R.ready = !!await until(() => owner
      ? q('#pu-root details[data-ac-k^="t:"]') && q('#pu-root [data-pu-edit]') && q('[data-cn-s] .pill') && q('details[data-ac-k^="acc:"]')
      : q('#cn-root form') && q('details[data-ac-k^="acc:"]'));
    if (!R.ready) throw new Error('the screen never filled: ' + JSON.stringify({ screen: !!S(), pu: !!q('#pu-root'), rows: !!q('#pu-root details[data-ac-k^="t:"]'),
      users: !!q('#pu-root [data-pu-edit]'), cn: !!q('[data-cn-s] .pill'), acc: !!q('details[data-ac-k^="acc:"]'), cnRoot: !!q('#cn-root form') }));
    await sleep(500);

    // one row each; a row's details only after a tap on it
    const rowsOf = sel => [...S().querySelectorAll(sel)].map(d => ({ text: txt(d.querySelector('summary') || d), h: Math.round((d.querySelector('summary') || d).getBoundingClientRect().height) }));
    R.partners = rowsOf('#pu-root details.ac-row[data-ac-k^="t:"]');
    R.users = [...S().querySelectorAll('#pu-root .ac-urow')].filter(r => r.querySelector('[data-pu-edit]')).map(r => ({
      text: txt(r), h: Math.round(r.getBoundingClientRect().height), edit: !!r.querySelector('[data-pu-edit]'), del: !!r.querySelector('[data-pu-del]') }));
    R.accounts = rowsOf('details.ac-row[data-ac-k^="acc:"]');
    const firstT = q('#pu-root details[data-ac-k^="t:"]'), firstA = q('details[data-ac-k^="acc:"]');
    R.closed = {
      partner: !!firstT && !firstT.open && !vis(firstT.querySelector('.ac-grid')) && !vis(firstT.querySelector('[data-pu-acc]')),
      account: !firstA.open && !vis(firstA.querySelector('.ac-app')),
    };
    if (firstT) await tap(firstT.querySelector('summary'));
    await tap(firstA.querySelector('summary'));
    R.opened = {
      partner: !!firstT && firstT.open && vis(firstT.querySelector('.ac-grid')) && vis(firstT.querySelector('[data-pu-acc]')) && vis(firstT.querySelector('[data-cn-t] form')),
      account: firstA.open && vis(firstA.querySelector('.ac-app')),
    };
    // every other fold open — the forms, the second partner, the $ rate table, and (D23) the folds inside them too: each Connect
    // login, its IDs, the Match (the D20 check opened the rows only, so the raw Kya mila inside never met it) — and a $ rate row in Edit
    for (const d of S().querySelectorAll('details')) if (!d.open) await tap(d.querySelector('summary'), 150);
    const fxEd = q('[data-fxm-ed]');
    R.fxEdit = !!fxEd;
    if (fxEd) await tap(fxEd);
    R.fxInput = vis(q('#fxm-in'));
    await sleep(300);
    R.folds = { all: S().querySelectorAll('details').length, open: S().querySelectorAll('details[open]').length };
    R.design = design(S(), facts());
    // the guard's own id rule on a known case: an id a <wbr> splits outside a chip is one finding; the same id inside a chip none
    const pr = D.createElement('div'), pid = 'properties/<wbr>' + '7'.repeat(9);
    pr.innerHTML = '<p>' + pid + '</p><p><span class="tid">' + pid + '</span></p>'; S().appendChild(pr);
    R.selfId = design(pr, facts()).ids.length; pr.remove();
    // (C-U6) Connect: each Google login one row (its name + a pill per product), each app one line with its logo, every id in a chip
    const cn = [...S().querySelectorAll('[data-cn-t],#cn-root')].find(x => x.querySelector('.cn-row'));
    R.cn = cn ? {
      logins: [...cn.querySelectorAll('details.cn-row:not([data-cn-k$="|m"])')].map(d => ({ name: txt(d.querySelector('summary .ac-nm')),
        pills: [...d.querySelector('summary').querySelectorAll('.pill')].map(txt), h: Math.round(d.querySelector('summary').getBoundingClientRect().height) })),
      apps: cn.querySelectorAll('.cn-app').length, appsNoLogo: [...cn.querySelectorAll('.cn-app')].filter(a => !a.querySelector(':scope > .aicon')).map(txt),
      // each login's Apps: one line per app — its name | its package | its pills
      lines: [...cn.querySelectorAll('details.cn-row:not([data-cn-k$="|m"])')].map(d => [...d.querySelectorAll('.cn-apps .cn-app')].map(a =>
        [txt(a.querySelector('.cn-nm')), txt(a.querySelector('.cn-pk')), [...a.querySelectorAll('.pill')].map(txt).join(' ')].join(' | '))),
      chips: cn.querySelectorAll('.tid').length, match: [...cn.querySelectorAll('details[data-cn-k$="|m"] .cn-app')].map(a => txt(a.querySelector('.cn-nm')) + ' | ' + [...a.querySelectorAll('.pill')].map(txt).join(' ')),
    } : null;

    // (D23 design, C-U6) the designer's layout rules, measured on the real layout (every fold open)
    const rect = e => e.getBoundingClientRect(), flow = s => W.getComputedStyle(s).position !== 'absolute';
    const beside = e => { const r = rect(e); return [...e.parentElement.children].filter(s => s !== e && vis(s) && flow(s) && rect(s).width)
      .filter(s => { const q = rect(s); return q.bottom > r.top + 1 && q.top < r.bottom - 1; }); };   // the in-flow siblings on its line
    const split = e => [...e.childNodes].some(n => { if (n.nodeType !== 3 || !n.textContent.trim()) return false;   // a text run on 2+ lines
      const g = D.createRange(); g.selectNodeContents(n); const Q = [...g.getClientRects()].filter(x => x.width); return Q.some(x => x.top >= Q[0].bottom - 1); });
    const ALONE = ['.cn-row>summary .ac-nm', '.cn-row>summary .ac-sub', '.ac-sm:has(>.tid)>.ac-nm', '.ac-sm:has(.pill)>.ac-sub:last-child', '.ac-urow>.ac-nm', '.cn-idn'];
    const yMid = r => (r.top + r.bottom) / 2, line1 = e => { const g = D.createRange(); g.selectNodeContents(e); return [...g.getClientRects()].find(x => x.width) || rect(e); };
    R.lay = {
      // a phone: a row's name (its "by" / count line too) alone on its line, whatever the text's length
      alone: w <= 480 ? Object.fromEntries(ALONE.map(sel => { const E = [...S().querySelectorAll(sel)].filter(vis);
        return [sel, [E.length, E.filter(e => beside(e).length).map(e => txt(e).slice(0, 40))]]; })) : null,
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
      gh: [...new Set([...S().querySelectorAll('.cn-gh')].filter(vis).map(e => W.getComputedStyle(e).fontWeight))],   // a quiet account line
    };

    // no browser-default control: a light box, black text, an outset / inset border, or a checkbox the browser draws
    const rgb = s => { const m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)/.exec(s); return m ? [+m[1], +m[2], +m[3], m[4] == null ? 1 : +m[4]] : null; };
    const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
    const ctl = [...S().querySelectorAll('input:not([type=hidden]),select,button,textarea')].filter(vis);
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

    // nothing sticks out sideways (every fold open)
    const de = D.documentElement, cw = de.clientWidth, scrolls = e => { for (let a = e.parentElement; a && a !== D.body; a = a.parentElement) {
      if (/auto|scroll|hidden|clip/.test(W.getComputedStyle(a).overflowX)) return true; } return false; };
    R.width = { sw: de.scrollWidth, cw, inner: W.innerWidth };
    R.sticksOut = [...S().querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > cw + 1 || r.left < -1) && !scrolls(e); })
      .slice(0, 5).map(e => e.tagName.toLowerCase() + '.' + [...e.classList].join('.') + ' ' + txt(e).slice(0, 40));

    // the screen's name once: the top bar, never again on the screen
    const title = txt(D.getElementById('tb-title'));
    R.title = title;
    R.titleOnScreen = [...S().querySelectorAll('*')].filter(e => vis(e) && txt(e) === title && ![...e.children].some(c => txt(c) === title)).length;
    R.headings = [...S().querySelectorAll('h1,h2')].filter(vis).map(txt);

    // D20b: owner wording stays off a partner's $ rate row; the strip keeps no App / Period / month (this page reads none) so the company picker fits
    R.fxHead = txt(q('#fxm-card summary'));
    R.strip = { shown: ['apk', 'rangectl', 'rangecustom', 'rangemon', 'smp-pick'].filter(id => { const e = D.getElementById(id); return e && W.getComputedStyle(e).display !== 'none'; }), screen: D.body.getAttribute('data-screen') };
    const tp = D.getElementById('tpick'); tp.innerHTML = '<option>Partner A</option><option>Partner B</option>'; tp.style.display = '';
    const tbar = D.querySelector('.topbar'), tr = tp.getBoundingClientRect();
    R.strip.tpick = { left: Math.round(tr.left), right: Math.round(tr.right), cw, shown: vis(tp), barSW: tbar.scrollWidth, barCW: tbar.clientWidth };
    tp.style.display = 'none';

    if (!owner) {
      if (w !== 1000) R.screens = await screens();
      R.logout = vis(D.querySelector('a[href="/cdn-cgi/access/logout"]'));
      R.connect = vis(q('#cn-root form button[type=submit]'));
      R.puRoot = !!D.getElementById('pu-root');
      R.saveVisible = [...S().querySelectorAll('button')].filter(b => vis(b) && /Save/.test(b.textContent)).map(txt);
      return;
    }

    // hooks: each action of the old screen is still on it
    const has = s => !!q(s);
    R.hooks = {
      seatLine: txt(D.getElementById('seatbn')), addPartner: has('[data-pu-tadd]') && has('#pu-tid') && has('#pu-tname') && has('#pu-thost'),
      addUser: has('[data-pu-save]') && has('#pu-email') && has('#pu-role') && has('input[data-put]'), edit: has('[data-pu-edit]'), del: has('[data-pu-del]'),
      otp: S().querySelectorAll('[data-pu-acc]').length, sections: S().querySelectorAll('input[data-pt][data-ps]').length,
      connect: [...S().querySelectorAll('[data-cn-t] form')].map(x => x.getAttribute('action') + '|' + x.getAttribute('method') + '|' + (x.querySelector('input[name=tenant]') || {}).value),
      appTicks: S().querySelectorAll('.ac-app input[type=checkbox]').length, selectAll: has('button[onclick*="appPickAll"]'),
      saveNames: has('button[onclick="accNameSave()"]'), saveApps: has('button[onclick="appPickSave()"]'), accName: has('input[id^="accname-"]'),
      fxSave: has('button[onclick^="fxmSave"]'),
    };

    // a tapped switch / tick stays where it was when the screen is drawn again
    const mid = (e) => { W.scrollTo(0, e.getBoundingClientRect().top + W.scrollY - W.innerHeight * 0.55); };
    const stay = async (sel, ms = 1200) => {
      const e = q(sel); if (!e) return 'missing ' + sel;
      mid(e); await sleep(200);
      const y0 = e.getBoundingClientRect().top, sy0 = W.scrollY;
      e.click();
      await until(() => !e.isConnected, 40);
      await sleep(ms);
      const n = q(sel); if (!n) return 'gone ' + sel;
      return { dy: Math.round((n.getBoundingClientRect().top - y0) * 10) / 10, scrolled: sy0 > 0, rebuilt: !e.isConnected };
    };
    const sw = [...S().querySelectorAll('input[data-pt][data-ps]')].filter(x => !x.disabled), swPick = sw[Math.floor(sw.length / 2)];
    R.stay = {};
    if (swPick) R.stay.section = await stay('input[data-pt="' + swPick.dataset.pt + '"][data-ps="' + swPick.dataset.ps + '"]');
    const ticks = [...S().querySelectorAll('.ac-app input[onchange^="appPickToggle"]')], tk = ticks[Math.floor(ticks.length / 2)];
    if (tk) R.stay.app = await stay('input[onchange="' + tk.getAttribute('onchange') + '"]', 600);

    // the actions, each through the page's own handlers (the local server records what reaches it)
    W.confirm = () => true;
    type(q('#pu-tid'), 'partner-c'); type(q('#pu-tname'), 'Partner C'); type(q('#pu-thost'), 'c.example.test');
    await tap(q('[data-pu-tadd]'), 1200);
    await tap(q('[data-pu-edit="viewer@example.test"]'), 400);
    R.editForm = { email: q('#pu-email').value, role: q('#pu-role').value, ticked: [...S().querySelectorAll('input[data-put]')].filter(x => x.checked).map(x => x.dataset.put),
      open: q('details[data-ac-k=uform]').open, sum: txt(q('details[data-ac-k=uform] summary')) };
    await tap(q('[data-pu-save]'), 1200);
    await tap(q('[data-pu-del="staff@example.test"]'), 1200);
    await tap(q('[data-pu-acc="partner-b"]'), 1200);
    const nm = q('input[id^="accname-"]'); type(nm, 'Main Demo');
    await tap(q('button[onclick="accNameSave()"]'), 1200);
    await tap(q('button[onclick="appPickSave()"]'), 1200);
    if (!q('#fxm-in') && q('[data-fxm-ed]')) await tap(q('[data-fxm-ed]'));
    if (q('#fxm-in')) { q('#fxm-in').value = '86.40'; await tap(q('button[onclick^="fxmSave"]'), 1200); }

    if (w <= 480) {   // the account named above, drawn again: its name alone on line 1, its id chip after it
      ev("typeof hubNavPage==='function'?hubNavPage('settings'):show('settings')"); await sleep(800);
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
