// company_scope_check.js — the C-U2 / C-U3 checker (D20b). tests/test_company_scope.py serves it with the engine's mock build and
// made-up /api/* answers (3 companies, *.example.test); headless Chrome loads it in an outer page, each case opens the dashboard
// in a same-origin iframe (as the owner at /, /t/<id>/, /t/all/ or as a partner at /), drives the screen the way a tap does and
// writes the report to <pre id="cu2">. The run's own clock is virtual: the lock page's 1-minute re-check really fires. Example data only.
(async () => {
  const OUT = { cases: {}, errors: [] }, B = 'partner-b';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, n = 150, ms = 100) => { for (let i = 0; i < n; i++) { try { const v = f(); if (v) return v; } catch (e) {} await sleep(ms); } return null; };
  const CASES = [['owner_root', '/', 1300], ['owner_partner_b', '/t/partner-b/', 1300], ['owner_all', '/t/all/', 1300], ['owner_nodata', '/t/nodata/', 1300],
    ['owner_nodata_375', '/t/nodata/', 375], ['partner_admin_locked', '/', 1300], ['partner_admin_locked_375', '/', 375], ['partner_viewer_locked', '/', 1300], ['partner_admin_data', '/', 1300],
    ['owner_connect_return', '/?cn_err=gmail', 1300], ['owner_unreadable', '/t/partner-b/', 1300], ['owner_nodata_fail', '/t/nodata/', 1300]];
  const ctl = async (c, stage) => { await fetch('/__ctl?case=' + c + '&stage=' + stage); };
  for (const [name, path, w] of CASES) {
    const R = OUT.cases[name] = { errors: [] };
    document.cookie = 'cu2=' + name + '; path=/';
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}
    await ctl(name, 1);
    if (name === 'owner_connect_return') sessionStorage.setItem('cn_t', B);   // Connect was clicked in partner-b's block; Google comes back to /
    const f = document.createElement('iframe');
    f.style.cssText = 'width:' + w + 'px;height:900px;border:0;display:block';
    const loaded = new Promise(r => f.addEventListener('load', r, { once: true }));
    f.src = path;
    document.body.appendChild(f);
    await Promise.race([loaded, sleep(30000)]);
    try { await run(f, name, w, R); } catch (e) { R.errors.push(String((e && e.stack) || e)); }
    f.remove();
    await sleep(300);
  }
  const pre = document.createElement('pre');
  pre.id = 'cu2';
  pre.textContent = JSON.stringify(OUT);
  document.body.appendChild(pre);

  async function run(f, name, w, R) {
    const W = f.contentWindow, ev = s => (W.__iqEval || W.eval)(s);   // D22: the page's own names live inside one function
    R.pageErrors = []; W.addEventListener('error', e => R.pageErrors.push(String(e.message)));
    if (name === 'owner_connect_return') {   // Google returns to "/": the clicked company's page, with its flash
      const at = () => f.contentWindow;
      await until(() => at().location.pathname === '/t/partner-b/' && at().document.querySelector('.screen.on[data-screen=settings] #pu-root [data-cn-t] form'), 300);
      await sleep(600);
      R.path = at().location.pathname; R.search = at().location.search;
      const e = at().document.querySelector('.screen.on[data-screen=settings] #pu-root [data-cn-t]');   // (D26b: not the owner card's)
      R.flash = e ? e.innerText.replace(/\s+/g, ' ') : '';
      R.rows = [...at().document.querySelectorAll('#pu-root details.ac-row[data-ac-k^="t:"]')].map(d => d.innerText.replace(/\s+/g, ' '));
      return;
    }
    if (name === 'owner_unreadable') {   // the file is there but unreadable: the old load-error note, no lock card, no reload loop
      const D0 = () => f.contentWindow.document;
      await until(() => /Data load nahi ho paya/.test((D0().getElementById('content') || {}).innerText || ''), 200);
      await sleep(250000);   // four virtual minutes
      R.note = /Data load nahi ho paya/.test(D0().getElementById('content').innerText);
      R.lockCard = !!D0().getElementById('lock-run'); R.lockmode = D0().documentElement.classList.contains('lockmode');
      R.loads = (await (await fetch('/__count?case=' + name)).json()).loads;
      return;
    }
    if (name === 'owner_nodata_fail') {   // the first lists fail: the card is there at once, the lines come with the next minute
      const D0 = () => f.contentWindow.document;
      await until(() => D0().getElementById('lock-run'), 200);
      R.first = D0().getElementById('lock-run').innerHTML; R.loading = /Loading/.test(D0().getElementById('content').innerText);
      R.heading = (D0().querySelector('#content .ac-hd h3') || {}).innerText;
      R.later = !!await until(() => D0().getElementById('lock-run') && D0().getElementById('lock-run').innerHTML.includes('Abhi tak koi run nahi chala.'), 400, 500);
      return;
    }
    const lock = /locked|nodata/.test(name);
    const owner = name.startsWith('owner');
    if (lock) {
      if (!await until(() => W.document.getElementById('lock-run') || W.document.getElementById('pu-root'), 200)) throw new Error('no lock card');
    } else if (!await until(() => ev("typeof DATA!=='undefined'&&!!DATA&&!!document.querySelector('.screen')"))) throw new Error('no dashboard');
    const D = W.document;
    const vis = e => !!e && e.checkVisibility({ visibilityProperty: true });
    const txt = e => (e ? (e.innerText || e.textContent) : '').replace(/\s+/g, ' ').trim();
    const tap = async (e, ms = 400) => { e.click(); await sleep(ms); };

    if (lock) {   // ---- C-U3: the lock card
      await until(() => D.getElementById('lock-run') && (owner ? D.querySelector('#pu-root [data-cn-t] form') : (/admin/.test(name) ? D.querySelector('#cn-root form') : true)), 100);
      await sleep(400);
      const S = D.getElementById('content'), body = D.body.innerText;
      R.heading = txt(S.querySelector('.ac-hd h3'));
      R.lines = D.getElementById('lock-run').innerHTML.split('<br>');
      R.title = txt(D.getElementById('tb-title'));
      R.sub = txt(D.getElementById('tb-sub'));   // the card's own "Data not ready" pill says it: no subtitle
      R.logout = vis(S.querySelector('a[href="/cdn-cgi/access/logout"]'));
      R.note = txt(D.getElementById('lock-note'));
      R.bodyText = body.replace(/\s+/g, ' ');
      R.oldNav = [...D.querySelectorAll('#nav button,.hub-nav button,.botbar button,.nav-lbl,.side-foot,.hamb')].filter(vis).map(txt);
      R.oldNote = /Data load nahi ho paya|dashboard\.json/.test(S.innerText);
      R.html = S.innerHTML;
      R.connectForms = [...S.querySelectorAll('form[action="/api/connect/start"]')].map(x => (x.querySelector('input[name=tenant]') || {}).value || '(own)');
      R.picker = vis(D.getElementById('tpick'));
      R.width = { sw: D.documentElement.scrollWidth, cw: D.documentElement.clientWidth };
      R.sticksOut = [...S.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > R.width.cw + 1 || r.left < -1); }).slice(0, 5).map(e => e.tagName);
      R.controls = [...S.querySelectorAll('input:not([type=hidden]),select,button')].filter(vis).map(e => { const cs = W.getComputedStyle(e);
        return e.type === 'checkbox' ? cs.appearance : (/outset|inset/.test(cs.borderTopStyle) ? 'default border' : cs.backgroundColor); });
      if (/viewer/.test(name) || name.endsWith('_375')) return;
      // the page asks again every minute (a virtual minute): the run's lines are drawn again ...
      await ctl(name, 2);
      R.moved = !!await until(() => D.getElementById('lock-run') && D.getElementById('lock-run').innerHTML.split('<br>').join('|') !== R.lines.join('|'), 400, 500);
      R.lines2 = D.getElementById('lock-run') ? D.getElementById('lock-run').innerHTML.split('<br>') : [];
      // ... and the dashboard opens by itself once the data is in
      await ctl(name, 3);
      R.opened = !!await until(() => { try { const x = f.contentWindow; return x.document.querySelector('.screen') && !x.document.getElementById('lock-run') && (x.__iqEval || x.eval)("typeof DATA!=='undefined'&&!!DATA"); } catch (e) { return false; } }, 400, 500);
      return;
    }

    if (name === 'partner_admin_data') { R.ready = true; R.lockCard = !!D.getElementById('lock-run'); R.lockmode = D.documentElement.classList.contains('lockmode'); return; }
    // ---- C-U2: Accounts & Apps of one company
    ev("typeof hubNavPage==='function'?hubNavPage('settings'):show('settings')");
    const S = () => D.querySelector('.screen.on[data-screen=settings]'), q = s => S() && S().querySelector(s);
    R.ready = !!await until(() => q('#pu-root') && q('#pu-root [data-pu-edit],#pu-root .ac-urow') && q('#pu-root details[data-ac-k^="t:"]') && q('[data-cn-t] form') && q('details[data-ac-k^="acc:"]'), 200);
    if (!R.ready) throw new Error('the screen never filled');
    await sleep(800);
    R.html = S().innerHTML;
    R.text = S().innerText.replace(/\s+/g, ' ');
    R.partners = [...S().querySelectorAll('#pu-root details.ac-row[data-ac-k^="t:"]')].map(d => ({ text: txt(d.querySelector('summary')), open: d.open, grid: vis(d.querySelector('.ac-grid')) }));
    // (D27) the users inside their partner's row (one row each per company it has): read from the rows drawn here
    R.users = [...S().querySelectorAll('#pu-root details[data-ac-k^="t:"] .ac-urow')].filter(r => r.querySelector('[data-pu-edit]'))
      .map(r => txt(r.querySelector('.ac-nm')) + ' ' + txt(r.querySelector('.ac-sub')) + ' @' + r.querySelector('[data-pu-edit]').getAttribute('data-t'));   // (a closed row's text has no spaces between its parts)
    R.addPartner = !!q('[data-pu-tadd]') && !!q('#pu-tid');
    R.connectTenants = [...S().querySelectorAll('[data-cn-t]:not([data-cn-o]) form')].map(x => (x.querySelector('input[name=tenant]') || {}).value);
    // (D26b, C-U12) the owner's own Google Ads card: the same in every company view, above the tab bar, in no company's row; its
    // Connect Google Ads only, on the root company
    const oc = q('#cn-own'), bar = q('.aa-tabs');
    R.ownCard = oc && { forms: [...oc.querySelectorAll('[data-cn-t] form')].map(x => [...x.querySelectorAll('input')].map(i => i.type + ':' + i.name + '=' + i.value)),
      title: txt(oc.querySelector('summary h3')), above: !!bar && !!(oc.compareDocumentPosition(bar) & 4) && oc.getBoundingClientRect().bottom <= bar.getBoundingClientRect().top + 1,
      inRow: !!oc.closest('#pu-root,details[data-ac-k^="t:"]'), wraps: S().querySelectorAll('#cn-own [data-cn-t]').length };
    // each company's own Connect ticks (the root company's: no Google Ads — the card's)
    R.ticks = Object.fromEntries([...S().querySelectorAll('[data-cn-t]:not([data-cn-o]) form')].map(x => [(x.querySelector('input[name=tenant]') || {}).value,
      [...x.querySelectorAll('input[name=p][type=checkbox]')].map(i => i.value)]));
    // "＋ Add user" sits inside each company's row drawn here: only the open company's on its page
    R.addUser = [...S().querySelectorAll('#pu-root details[data-ac-k^="uf:"]')].map(d => d.getAttribute('data-ac-k').slice(3));
    R.cards = [...S().querySelectorAll('.ac-hd h3')].map(txt);
    if (name === 'owner_root') {   // editing a user of two companies keeps the one the page does not draw
      W.confirm = () => true;
      await tap(q('[data-pu-edit="both@example.test"][data-t="partner-a"]'), 400);
      R.editForm = txt(q('details[data-ac-k="uf:partner-a"] summary'));
      await tap(q('[data-pu-save="partner-a"]'), 1200);
      // "＋ Add user" with an email that exists keeps its other company; Delete removes it from the open company only
      const em = q('[data-pu-uf="email"][data-t="partner-a"]'), rl = q('[data-pu-uf="role"][data-t="partner-a"]');
      em.value = 'both@example.test'; rl.value = 'staff'; em.dispatchEvent(new W.Event('input', { bubbles: true }));
      await tap(q('[data-pu-save="partner-a"]'), 1200);
      await tap(q('[data-pu-del="both@example.test"][data-t="partner-a"]'), 400);
      // (D28) the page's own "Pakka?" box (it replaced the browser's confirm): what it asks, then "Haan"
      const pk = await until(() => D.querySelector('#pk-layer [data-pk="1"]'), 30);
      R.delBox = pk ? [txt(D.querySelector('#pk-h')), txt(D.querySelector('#pk-layer .pk-who'))] : null;
      if (pk) { pk.click(); await sleep(1200); }
    }
  }
})().catch(e => { const pre = document.createElement('pre'); pre.id = 'cu2'; pre.textContent = JSON.stringify({ errors: [String(e)] }); document.body.appendChild(pre); });
