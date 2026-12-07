// Touch scrub (SCRUB, 8 Dec 2026) — runs inside the dashboard (the engine's mock build, 390 x 844, Chrome's touch events on),
// drives made-up touches on its real charts and writes what happened into <pre id="ts">. Read by tests/test_touch_scrub.py.
(async () => {
  const rep = { errors: [], pageErrors: [], c: {} }, W = window, D = document, sleep = ms => new Promise(r => setTimeout(r, ms));
  W.addEventListener('error', e => rep.pageErrors.push(String(e.message)));
  const ev = x => W.__iqEval(x);
  // one touch event at (x, y) on el (a gesture keeps its first target, as a browser does) → was it cancelled (page held still)?
  const T = (el, type, x, y) => { const t = new Touch({ identifier: 1, target: el, clientX: x, clientY: y, pageX: x, pageY: y + W.scrollY, screenX: x, screenY: y });
    const L = type === 'touchend' || type === 'touchcancel' ? [] : [t];
    const e = new TouchEvent(type, { touches: L, targetTouches: L, changedTouches: [t], bubbles: true, cancelable: true, composed: true });
    el.dispatchEvent(e); return e.defaultPrevented; };
  const frame = () => new Promise(r => requestAnimationFrame(() => r()));
  const tipOf = s => { const g = s.querySelector('.bct'); return g && g.style.visibility === 'visible' ? (g.querySelector('.bctd') || {}).textContent || '?' : ''; };
  try {
    for (let i = 0; i < 600 && !(W.__iqEval && ev('typeof DATA!=="undefined"&&!!DATA&&!!DATA.placements')); i++) await sleep(50);
    ev("hubGo('', 'overview')"); await sleep(1500);
    let n = 0; D.addEventListener('iqscrub', () => { n++; });
    const s = [...D.querySelectorAll('svg[data-pts]')].find(x => { const r = x.getBoundingClientRect(); return r.width >= 100 && r.height >= 50; });
    if (!s) throw new Error('no trend chart on the Overview');
    s.scrollIntoView({ block: 'center' }); await sleep(100);
    const ov = s.querySelector('rect[onmousemove]'), r = ov.getBoundingClientRect(), y = r.top + r.height / 2, x0 = r.left + r.width * 0.2;
    const at = f => r.left + r.width * f;
    // A. a sideways swipe: under 8 px nothing yet; past it the page is held and the day under the finger shows, then follows it
    const A = { w: Math.round(r.width), vw: W.innerWidth };
    A.start = T(ov, 'touchstart', x0, y); A.slop = T(ov, 'touchmove', x0 + 4, y + 1); A.slopTip = tipOf(s);
    A.go = T(ov, 'touchmove', x0 + 14, y + 2); await frame(); await sleep(20); A.d1 = tipOf(s); A.n1 = n;
    A.mid = T(ov, 'touchmove', at(0.5), y + 3); await frame(); await sleep(20); A.d2 = tipOf(s);
    A.far = T(ov, 'touchmove', at(0.85), y - 2); A.end = T(ov, 'touchend', at(0.85), y - 2); A.d3 = tipOf(s);   // (the last point lands on the lift, no frame)
    const hv = ev('SCRUB._.hov()'); A.hov = hv && hv.getAttribute ? hv.getAttribute('onmousemove') : null; A.state = ev('SCRUB._.state()');
    // B. the day stays after the lift until a touch starts outside the chart
    A.stays = tipOf(s); T(D.body, 'touchstart', 5, 5); A.elsewhere = tipOf(s); T(D.body, 'touchend', 5, 5); A.hovAfter = ev('SCRUB._.hov()');
    A.ta = getComputedStyle(s).touchAction; rep.c.side = A;   // up / down only on the chart: a sideways swipe never starts the page's scroll (iPhone)
    // C. up / down first: the page's own scroll — never held, nothing shown, even when it turns sideways later
    const C = {}; C.start = T(ov, 'touchstart', at(0.5), y); C.down = T(ov, 'touchmove', at(0.5) + 2, y + 14); C.turn = T(ov, 'touchmove', at(0.5) + 40, y + 20);
    C.tip = tipOf(s); C.end = T(ov, 'touchend', at(0.5) + 40, y + 20); C.n = n - A.n1; rep.c.vert = C;
    // D. a hold (250 ms, no move) shows the day at once; then up / down moves are held too (the page stays)
    const H = {}; H.start = T(ov, 'touchstart', at(0.3), y); H.early = tipOf(s); await sleep(120); H.t120 = tipOf(s); await sleep(200); H.t320 = tipOf(s);
    H.down = T(ov, 'touchmove', at(0.3) + 1, y + 40); H.end = T(ov, 'touchend', at(0.3) + 1, y + 40); H.after = tipOf(s);
    T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); rep.c.hold = H;
    // E. a lift before the hold: a tap — no scrub (the browser's own tap shows the day, as before)
    const E = { n0: n }; E.start = T(ov, 'touchstart', at(0.6), y); await sleep(100); E.end = T(ov, 'touchend', at(0.6), y); await sleep(300); E.tip = tipOf(s); E.n = n - E.n0; rep.c.tap = E;
    // F. an icon (an svg under 100 x 50 px) is never a chart
    const box = s.parentElement, ic = D.createElementNS('http://www.w3.org/2000/svg', 'svg');
    ic.setAttribute('width', '40'); ic.setAttribute('height', '30'); ic.style.display = 'block'; box.appendChild(ic); await sleep(0);
    const q = ic.getBoundingClientRect(); const F = { n0: n };
    F.start = T(ic, 'touchstart', q.left + 5, q.top + 10); F.move = T(ic, 'touchmove', q.left + 30, q.top + 11); T(ic, 'touchend', q.left + 30, q.top + 11);
    await sleep(300); F.n = n - F.n0; rep.c.icon = F; ic.remove();
    const bt = D.createElement('button'), bs = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); bs.setAttribute('width', '120'); bs.setAttribute('height', '60');
    bt.appendChild(bs); box.appendChild(bt); await sleep(0); F.btnTa = getComputedStyle(bs).touchAction; bt.remove();   // an svg in a button: left as it was
    // G. a chart in a box that scrolls sideways: a sideways swipe scrolls the box (not held, no scrub); a hold still scrubs
    const sb = D.createElement('div'); sb.style.cssText = 'overflow-x:auto;width:300px'; const cl = s.cloneNode(true); cl.removeAttribute('id'); cl.style.width = '700px';
    cl.style.touchAction = '';   // (as a chart drawn inside the box: the copy would carry the first chart's own pan-y)
    sb.appendChild(cl); box.appendChild(sb); await sleep(0); sb.scrollLeft = 0; const ta = getComputedStyle(cl).touchAction;   // (before any touch)
    const cov = cl.querySelector('rect[onmousemove]'), g = cov.getBoundingClientRect(), gy = g.top + g.height / 2; const G = { n0: n, ta };
    G.start = T(cov, 'touchstart', g.left + 20, gy); G.side = T(cov, 'touchmove', g.left + 40, gy + 1); G.more = T(cov, 'touchmove', g.left + 90, gy + 2); T(cov, 'touchend', g.left + 90, gy + 2);
    G.swipeN = n - G.n0; G.h0 = T(cov, 'touchstart', g.left + 60, gy); await sleep(320); G.holdTip = tipOf(cl); G.holdMove = T(cov, 'touchmove', g.left + 120, gy + 3); T(cov, 'touchend', g.left + 120, gy + 3);
    G.n = n - G.n0; cl.style.touchAction = 'pan-y'; T(cov, 'touchstart', g.left + 30, gy); T(cov, 'touchend', g.left + 30, gy);
    G.heal = getComputedStyle(cl).touchAction; rep.c.box = G;   // pan-y from before its box could slide: the first touch takes it off T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); sb.remove();
    // I. bars with gaps (each bar carries its own data-*): next to the last bar of this scrub it keeps the finger's events (no
    //    blink); far from it (an empty part of the chart) nothing; a new scrub never starts on an older scrub's bar
    // J. a chart whose own drawing answers (an unmarked band) never hands the finger to a marker in another row of that column
    const mk = (w, h, inner) => { const g = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); g.setAttribute('viewBox', `0 0 ${w} ${h}`);
      g.style.cssText = `display:block;width:${w}px;height:${h}px`; g.innerHTML = inner; box.appendChild(g); return g; };
    const scrub = async (g, y, xs, prop) => { const q = g.getBoundingClientRect(), out = []; let last = 'none';
      const f = e => { last = e.target.getAttribute(prop); }; g.addEventListener('mousemove', f);
      T(g, 'touchstart', q.left + xs[0] - 10, q.top + y);
      for (const fx of xs) { T(g, 'touchmove', q.left + fx, q.top + y); await frame(); await sleep(20); out.push(last); }
      T(g, 'touchend', q.left + xs[xs.length - 1], q.top + y); g.removeEventListener('mousemove', f); return out; };
    const gsv = mk(400, 100, [0, 1, 2].map(k => `<rect data-k="${k}" x="${k * 120}" y="0" width="60" height="100" fill="#888"/>`).join(''));
    await sleep(0); gsv.scrollIntoView({ block: 'center' }); await sleep(50);
    const I = { seq: await scrub(gsv, 50, [34, 90, 150, 210, 270, 390], 'data-k') };
    I.next = await scrub(gsv, 50, [310, 315], 'data-k');   // right next to the bar the last scrub ended on
    T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); gsv.remove(); rep.c.gap = I;
    s.scrollIntoView({ block: 'center' }); await sleep(50);
    const lr = s.getBoundingClientRect(), ov2 = ov.getBoundingClientRect(), ly = (ov2.bottom + lr.bottom) / 2, K = { gap: Math.round(lr.bottom - ov2.bottom) };
    T(s, 'touchstart', lr.left + lr.width * 0.4, ly); T(s, 'touchmove', lr.left + lr.width * 0.4 + 14, ly); await frame(); await sleep(20); K.tip = tipOf(s);
    T(s, 'touchend', lr.left + lr.width * 0.4 + 14, ly); T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); rep.c.label = K;
    const jsv = mk(300, 120, '<rect class="band" x="0" y="0" width="300" height="60" fill="#444"/><circle data-k="m" cx="150" cy="100" r="8" fill="#f80"/>');
    await sleep(0); jsv.scrollIntoView({ block: 'center' }); await sleep(50);
    const J = { band: await scrub(jsv, 30, [100, 150, 200], 'class'), row: await scrub(jsv, 100, [150, 200], 'data-k') };
    T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); jsv.remove(); rep.c.rows = J;
    // H. a tooltip a tap pinned (the eCPM chart) lets go when a scrub starts: it follows the finger
    ev("hubGo('', 'ecpm')"); await sleep(1500);
    const es = D.querySelector('#ec-chw svg'); const P = { has: !!es };
    if (es) { es.scrollIntoView({ block: 'center' }); await sleep(100); const e = es.getBoundingClientRect(), ey = e.top + e.height / 2;
      ev(`ecTip(${Math.round(e.left + e.width * 0.3)}, true)`); P.pin0 = ev('EC.pin');
      const pt = D.querySelector('#ec-chw .ec-tip.on'), pr = pt && pt.getBoundingClientRect(), under = pr && D.elementFromPoint(pr.left + pr.width / 2, pr.top + pr.height / 2);
      P.pinShown = !!pt && /Bahar tap karo/.test(pt.textContent); P.through = !!under && !!under.closest('#ec-chw') && !under.closest('.ec-tip');
      T(es, 'touchstart', e.left + e.width * 0.3, ey); T(es, 'touchmove', e.left + e.width * 0.3 + 14, ey); await frame(); await sleep(20);
      P.pin1 = ev('EC.pin'); const tp = D.querySelector('#ec-chw .ec-tip'); P.tip1 = tp && tp.classList.contains('on') ? tp.textContent.replace(/\s+/g, ' ').trim().slice(0, 60) : '';
      T(es, 'touchmove', e.left + e.width * 0.8, ey); T(es, 'touchend', e.left + e.width * 0.8, ey);
      P.tip2 = tp && tp.classList.contains('on') ? tp.textContent.replace(/\s+/g, ' ').trim().slice(0, 60) : '';
      T(D.body, 'touchstart', 5, 5); T(D.body, 'touchend', 5, 5); ev(`ecTip(${Math.round(e.left + e.width * 0.5)}, true)`); P.pin2 = ev('EC.pin');
      const o2 = D.createElementNS('http://www.w3.org/2000/svg', 'svg'); o2.setAttribute('viewBox', '0 0 300 80'); o2.style.cssText = 'display:block;width:300px;height:80px';
      o2.innerHTML = '<rect data-k="1" x="0" y="0" width="300" height="80" fill="#888"/>'; es.closest('#ec-chw').parentElement.appendChild(o2); await sleep(0);
      const q2 = o2.getBoundingClientRect(); T(o2, 'touchstart', q2.left + 40, q2.top + 40); T(o2, 'touchmove', q2.left + 60, q2.top + 40); await frame(); await sleep(20);
      T(o2, 'touchend', q2.left + 60, q2.top + 40); P.otherPin = ev('EC.pin'); P.otherTip = !!D.querySelector('#ec-chw .ec-tip.on'); o2.remove(); }
    rep.c.pin = P;
  } catch (e) { rep.errors.push(String((e && e.stack) || e)); }
  const p = D.createElement('pre'); p.id = 'ts'; p.textContent = JSON.stringify(rep); D.body.appendChild(p);
  try { await fetch('/__done'); } catch (e) {}   // lets the page's load end: Chrome dumps it with the report in
})();
