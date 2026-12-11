/* Archen widgets – front end */
(function ($) {
  'use strict';
  var once = function (el, key) { if (el['aw_' + key]) return false; el['aw_' + key] = 1; return true; };
  var waLink = function (msg) { return 'https://wa.me/' + ((window.awFront && awFront.wa) || '') + '?text=' + encodeURIComponent(msg); };

  /* ---------- crossfade image swap ---------- */
  function swap(stage, src, alt) {
    if (!src || stage._awWant === src) return;
    stage._awWant = src;
    var cur = stage.querySelector('img:last-child');
    if (cur && cur.getAttribute('src') === src && !cur.classList.contains('out')) return;
    var n = new Image(); n.alt = alt || ''; n.className = 'out'; n.src = src;
    if (cur && cur.getAttribute('style')) n.setAttribute('style', cur.getAttribute('style'));
    n.onload = function () {
      if (stage._awWant !== src) return; // a newer choice won the race
      stage.appendChild(n);
      requestAnimationFrame(function () { requestAnimationFrame(function () {
        n.classList.remove('out');
        stage.querySelectorAll('img').forEach(function (o) { if (o !== n) { o.classList.add('out'); setTimeout(function () { o.remove(); }, 700); } });
      }); });
    };
  }
  function flash(el) { if (!el) return; el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }

  /* ---------- header ---------- */
  function initHeader(root) {
    root.querySelectorAll('.aw-header').forEach(function (h) {
      if (!once(h, 'hdr')) return;
      var top = h.querySelector('header.top'), dr = h.querySelector('.drawer'), bg = h.querySelector('.burger');
      var st = h.querySelector('.aw-search-t'), pop = h.querySelector('.search-pop');
      addEventListener('scroll', function () { top && top.classList.toggle('sc', scrollY > 10); }, { passive: true });
      bg && bg.addEventListener('click', function () { dr.classList.add('open'); bg.setAttribute('aria-expanded', 'true'); });
      dr && dr.addEventListener('click', function (e) { if (e.target === dr || e.target.closest('a')) { dr.classList.remove('open'); bg.setAttribute('aria-expanded', 'false'); } });
      st && st.addEventListener('click', function () { var o = pop.hidden; pop.hidden = !o; st.setAttribute('aria-expanded', o ? 'true' : 'false'); if (o) pop.querySelector('input').focus(); });
    });
  }

  /* ---------- hero parallax ---------- */
  function initHero(root) {
    root.querySelectorAll('.aw-parallax').forEach(function (el) {
      if (!once(el, 'plx')) return;
      addEventListener('scroll', function () { if (scrollY < 900) el.style.translate = '0 ' + (scrollY * 0.06) + 'px'; }, { passive: true });
    });
  }

  /* ---------- configurator ---------- */
  function initCfg(root) {
    root.querySelectorAll('.aw-cfg[data-cfg]').forEach(function (box) {
      if (!once(box, 'cfg')) return;
      var d; try { d = JSON.parse(box.getAttribute('data-cfg')); } catch (e) { return; }
      if (!d.models || !d.models.length) return;
      var st = { m: 0, c: null, l: null, f: null, t: 0 };
      var $ = function (s) { return box.querySelector(s); };
      var stage = $('.stage'), nop = $('.nophoto'), chip = $('.fabchip');
      function uniq(arr) { return arr.filter(function (v, i) { return v && arr.indexOf(v) === i; }); }
      function term(tax, slug) { return d.terms[tax + ':' + slug] || { n: slug, bg: '#e5ebf0' }; }
      function draw(changed) {
        var M = d.models[st.m];
        var cols = uniq(M.vars.map(function (v) { return v.c; }));
        if (cols.indexOf(st.c) < 0) st.c = cols[0];
        var legs = uniq(M.vars.filter(function (v) { return v.c === st.c; }).map(function (v) { return v.l; }));
        if (legs.length && legs.indexOf(st.l) < 0) st.l = legs[0];
        var seg = $('[data-k="m"]');
        seg.innerHTML = d.models.map(function (m, i) { return '<button type="button" aria-pressed="' + (i === st.m) + '">' + m.n + '</button>'; }).join('');
        [].forEach.call(seg.children, function (b, i) { b.onclick = function () { st.m = i; draw('m'); }; });
        var fabs = uniq(cols.map(function (c) { return term(d.ct, c).f || '—'; }));
        if (st.c && fabs.indexOf(term(d.ct, st.c).f || '—') > -1) st.f = term(d.ct, st.c).f || '—';
        if (fabs.indexOf(st.f) < 0) st.f = fabs[0];
        var allc = cols; cols = cols.filter(function (c) { return (term(d.ct, c).f || '—') === st.f; });
        if (cols.indexOf(st.c) < 0) st.c = cols[0];
        var cs = $('[data-k="c"]');
        var fb = box.querySelector('.aw-fabs'); if (!fb) { fb = document.createElement('div'); fb.className = 'aw-fabs'; cs.parentNode.insertBefore(fb, cs); }
        fb.hidden = fabs.length < 2;
        fb.innerHTML = fabs.map(function (f) { return '<button type="button" aria-pressed="' + (f === st.f) + '">' + f + '</button>'; }).join('');
        [].forEach.call(fb.children, function (b, i) { b.onclick = function () { st.f = fabs[i]; st.c = allc.filter(function (c) { return (term(d.ct, c).f || '—') === fabs[i]; })[0]; draw('c'); }; });
        cs.innerHTML = cols.map(function (c) { var t = term(d.ct, c); return '<button type="button" aria-pressed="' + (c === st.c) + '" title="' + t.n + '" aria-label="' + t.n + '" style="background:' + t.bg + '"></button>'; }).join('');
        [].forEach.call(cs.children, function (b, i) { b.onclick = function () { st.c = cols[i]; draw('c'); }; });
        var ls = $('[data-k="l"]');
        ls.parentNode.hidden = !legs.length;
        ls.innerHTML = legs.map(function (l) { var t = term(d.lt, l); return '<button type="button" aria-pressed="' + (l === st.l) + '" title="' + t.n + '" aria-label="' + t.n + '" style="background:' + t.bg + '"></button>'; }).join('');
        [].forEach.call(ls.children, function (b, i) { b.onclick = function () { st.l = legs[i]; draw('l'); }; });
        var C = term(d.ct, st.c), L = st.l ? term(d.lt, st.l) : null;
        $('[data-n="c"]').textContent = '· ' + C.n; $('[data-n="l"]').textContent = L ? '· ' + L.n : '';
        var v = M.vars.filter(function (x) { return x.c === st.c && (!st.l || x.l === st.l); })[0];
        var img = v && v.img;
        if (changed) swap(stage, img || M.base, M.n);
        nop.hidden = !!img; nop.textContent = img ? '' : d.nophoto;
        if (!img && M.rc && !M.rc.off && window.archenRecolor) { var rc = M.rc, wk = (rc.wood || rc.woodPoly || rc.woodMask) && L ? (L.h || '') : '', tk = ++st.t; window.archenRecolor(rc, M.base, C.h || '', wk, function (u) { if (tk !== st.t) return; var ims = stage.querySelectorAll('img'); var im = ims[ims.length - 1]; if (im) im.src = u; nop.hidden = true; }); }
        chip.querySelector('i').style.background = C.bg;
        chip.querySelector('span').textContent = C.n + (L ? ' · ' + L.n : '');
        if (changed === 'c' || changed === 'l') flash(chip);
        $('.summary').innerHTML = 'مدل <b>' + M.n + '</b> · پارچه <b>' + C.n + '</b>' + (L ? ' · پایه <b>' + L.n + '</b>' : '');
        var q = [];
        if (v) Object.keys(v.a).forEach(function (k) { if (v.a[k]) q.push('attribute_' + k + '=' + encodeURIComponent(v.a[k])); });
        $('.aw-cfg-order').href = M.url + (M.url.indexOf('?') < 0 ? '?' : '&') + q.join('&');
        $('.aw-cfg-wa').href = waLink('سلام، این ترکیب رو برای مبل می‌خواستم:\nمدل: ' + M.n + '\nپارچه: ' + C.n + (L ? '\nپایه: ' + L.n : '') + '\nلطفاً قیمت و زمان تحویل رو بفرمایید.');
      }
      draw();
    });
  }

  /* ---------- dealer form ---------- */
  function initDealer(root) {
    root.querySelectorAll('form.aw-df').forEach(function (f) {
      if (!once(f, 'df')) return;
      f.addEventListener('submit', function (e) {
        e.preventDefault();
        var out = f.querySelector('.sent'), btn = f.querySelector('button');
        var fd = new FormData(f); fd.append('action', 'aw_dealer'); fd.append('nonce', awFront.nonce); fd.append('to', f.getAttribute('data-to') || ''); fd.append('to_nonce', f.getAttribute('data-to-nonce') || '');
        btn.disabled = true; out.classList.remove('err'); out.textContent = '…';
        fetch(awFront.ajax, { method: 'POST', body: fd, credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (r) {
          if (r && r.success) { out.textContent = '✓ ' + f.getAttribute('data-ok'); f.reset(); }
          else { out.classList.add('err'); out.textContent = (r && r.data && r.data.msg) || 'ارسال نشد. لطفاً دوباره تلاش کنید.'; }
        }).catch(function () { out.classList.add('err'); out.textContent = 'ارسال نشد. اتصال اینترنت را بررسی کنید.'; })
          .finally(function () { btn.disabled = false; });
      });
    });
  }

  /* ---------- single product: gallery, WA, sticky bar ---------- */
  function selectedText($form) {
    var parts = [];
    $form.find('.variations select').each(function () {
      var o = this.options[this.selectedIndex]; if (this.value && o) parts.push(o.text);
    });
    return parts;
  }
  function initProduct(root) {
    var gal = root.querySelector('.aw-gal');
    var $form = $('form.variations_form').first();
    if (gal && once(gal, 'gal')) {
      var views = []; try { views = JSON.parse(gal.getAttribute('data-views')); } catch (e) {}
      var stage = gal.querySelector('.stage'), thumbs = gal.querySelector('.thumbs'), nop = gal.querySelector('.nophoto'), chip = gal.querySelector('.fabchip');
      var base = gal.getAttribute('data-base'), baseId = +gal.getAttribute('data-base-id'), cur = base, view = 0;
      function setView(img, v) { img.style.setProperty('--z', v.z); img.style.setProperty('--ox', v.x); img.style.setProperty('--oy', v.y); }
      function drawThumbs() {
        thumbs.innerHTML = views.map(function (v, i) {
          var tx = v.z > 1 ? Math.min(98, Math.max(2, (parseFloat(v.x) - 16.7) / 0.666)) + '%' : '50%';
          return '<button type="button" aria-pressed="' + (i === view) + '" aria-label="' + v.n + '"><img src="' + (v.src || cur) + '" alt="" style="--z:' + (v.z > 1 ? v.z * 0.75 : 1) + ';--ox:' + tx + ';--oy:' + v.y + '"><small>' + v.n + '</small></button>';
        }).join('');
        [].forEach.call(thumbs.children, function (b, i) { b.onclick = function () { view = i; if (views[i].src || (i === 0 && views.some(function (x) { return x.src; }))) { swap(stage, views[i].src || cur); $(gal).trigger('aw:view', [i]); } stage.querySelectorAll('img').forEach(function (im) { setView(im, views[i]); }); drawThumbs(); }; });
      }
      stage.querySelectorAll('img').forEach(function (im) { setView(im, views[0] || { z: 1, x: '50%', y: '50%' }); });
      drawThumbs();
      $form.on('found_variation', function (e, v) {
        var own = v.image_id && +v.image_id !== baseId;
        cur = own ? (v.image.full_src || v.image.src) : base;
        if (!views[view] || !views[view].src) swap(stage, cur); drawThumbs();
        nop.hidden = !!own || !!gal.getAttribute('data-recolor'); nop.textContent = own ? '' : gal.getAttribute('data-nophoto');
        var names = selectedText($form);
        chip.hidden = !names.length; chip.querySelector('span').textContent = names.join(' · ');
        var sw = $form.find('.archen-sw__b[aria-checked="true"]').filter(function () { return this.style.backgroundImage || this.style.background; }).first();
        chip.querySelector('i').style.background = sw.length ? (sw[0].style.backgroundImage ? sw[0].style.backgroundImage + ' center/cover' : sw[0].style.background) : 'var(--em)';
        flash(chip);
      });
      $form.on('reset_data', function () { cur = base; swap(stage, base); drawThumbs(); nop.hidden = true; chip.hidden = true; });
    }
    // WhatsApp with current selection
    root.querySelectorAll('.aw-pwa').forEach(function (a) {
      if (!once(a, 'pwa')) return;
      a.addEventListener('click', function () {
        var names = selectedText($form), q = parseInt($('form.cart input.qty').val(), 10) || 1;
        a.href = waLink(a.getAttribute('data-msg') + '\n' + a.getAttribute('data-name') + (names.length ? '\n' + names.join('\n') : '') + '\nتعداد: ' + q);
      });
    });
    // sticky bar
    root.querySelectorAll('.aw-mbar').forEach(function (bar) {
      if (!once(bar, 'mbar')) return;
      var target = document.querySelector('form.cart');
      bar.querySelector('button').addEventListener('click', function () {
        var b = document.querySelector('.single_add_to_cart_button');
        if (b && !b.classList.contains('disabled')) b.click();
        else if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
      function upd() { var r = target ? target.getBoundingClientRect() : null; var on = r && r.bottom < 0; bar.classList.toggle('on', !!on); document.body.classList.toggle('mbar-on', !!on); }
      addEventListener('scroll', upd, { passive: true }); upd();
      $form.on('found_variation', function (e, v) { if (v.price_html) bar.querySelector('.aw-mprice').innerHTML = v.price_html; bar.querySelector('.aw-msel').textContent = '· ' + selectedText($form).join(' · '); });
    });
  }

  function initAll(root) { root = root || document; initHeader(root); initHero(root); initCfg(root); initDealer(root); initProduct(root); }
  $(function () { initAll(document); });
  $(window).on('elementor/frontend/init', function () {
    if (!window.elementorFrontend || !elementorFrontend.hooks) return;
    elementorFrontend.hooks.addAction('frontend/element_ready/global', function ($el) { initAll($el[0]); });
  });
})(jQuery);
