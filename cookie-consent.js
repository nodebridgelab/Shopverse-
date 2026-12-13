/* Vastrylo cookie choice: accept / reject with motion. Self-contained, no libraries. */
(function () {
  var KEY = 'vastrylo_cookie_consent';

  function read() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function write(v) { try { localStorage.setItem(KEY, v); } catch (e) { /* storage blocked: banner returns next visit */ } }

  var css = [
    '.cb{position:fixed;left:12px;right:12px;bottom:12px;z-index:1000;max-width:620px;margin:0 auto;',
    'background:#FFFDF8;color:#1B211E;border:1px solid #E2DCCB;padding:18px 18px 14px;',
    'font:15px/1.5 Figtree,system-ui,sans-serif;transform:translateY(130%);opacity:0;',
    'transition:transform .6s cubic-bezier(.34,1.3,.64,1),opacity .35s ease}',
    '.cb.show{transform:none;opacity:1}',
    '.cb.leave{transform:translateY(130%);opacity:0;transition:transform .4s cubic-bezier(.4,0,1,1),opacity .3s ease}',
    '.cb p{margin:0;color:#3A423D}',
    '.cb a{color:#0F4D3A}',
    '.cb-row{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}',
    '.cb-btn{flex:1 1 150px;height:46px;padding:0 16px;font:600 15px/1 Figtree,system-ui,sans-serif;border-radius:2px;cursor:pointer;',
    'border:1px solid #0F4D3A;transition:background-color .3s ease,color .3s ease,transform .2s cubic-bezier(.22,1,.36,1)}',
    '.cb-btn:hover{transform:translateY(-1px)}',
    '.cb-btn:active{transform:scale(.97)}',
    '.cb-btn:focus-visible{outline:2px solid #B08A2E;outline-offset:3px}',
    '.cb-accept{background:#0F4D3A;color:#FFFDF8}',
    '.cb-accept:hover{background:#0A3628}',
    '.cb-reject{background:transparent;color:#0F4D3A}',
    '.cb-reject:hover{background:#F1EDE1}',
    '.cb-btn.done{background:#B08A2E;border-color:#B08A2E;color:#FFFDF8}',
    '.cb-note{min-height:20px;margin-top:10px;font-size:13px;color:#5E665F}',
    '.cb-pill{position:fixed;left:12px;bottom:12px;z-index:999;height:38px;padding:0 14px;border:1px solid #0F4D3A;',
    'background:#FFFDF8;color:#0F4D3A;font:600 13px/1 Figtree,system-ui,sans-serif;border-radius:2px;cursor:pointer;',
    'opacity:0;transform:translateY(8px);pointer-events:none;transition:opacity .3s ease,transform .3s ease}',
    '.cb-pill.show{opacity:1;transform:none;pointer-events:auto}',
    '.cb-pill:focus-visible{outline:2px solid #B08A2E;outline-offset:3px}',
    '@media (prefers-reduced-motion: reduce){.cb,.cb-pill,.cb-btn{transition-duration:.01ms !important}}'
  ].join('');

  function injectStyle() {
    var s = document.createElement('style');
    s.textContent = css;
    document.head.appendChild(s);
  }

  var pill = null;
  var banner = null;

  function ensurePill() {
    if (pill) return pill;
    pill = document.createElement('button');
    pill.type = 'button';
    pill.className = 'cb-pill';
    pill.textContent = 'Cookie settings';
    pill.addEventListener('click', open);
    document.body.appendChild(pill);
    return pill;
  }

  function choose(value, btn) {
    write(value);
    btn.classList.add('done');
    btn.textContent = 'Saved ✓';
    banner.querySelectorAll('.cb-btn').forEach(function (b) { b.disabled = true; });
    banner.querySelector('.cb-note').textContent = 'Saved. Ads follow this choice from your next page visit.';
    setTimeout(function () {
      banner.classList.add('leave');
      setTimeout(function () {
        if (banner && banner.parentNode) banner.parentNode.removeChild(banner);
        banner = null;
        ensurePill().classList.add('show');
      }, 420);
    }, 900);
  }

  function open(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (banner) return;
    if (pill) pill.classList.remove('show');
    banner = document.createElement('div');
    banner.className = 'cb';
    banner.setAttribute('role', 'dialog');
    banner.setAttribute('aria-label', 'Cookie choice');
    banner.innerHTML =
      '<p>We use cookies to keep your cart working. With your permission, we also use advertising cookies ' +
      'so the ads you see are more relevant. Choose below. You can change this any time from Cookie settings.</p>' +
      '<div class="cb-row">' +
      '<button type="button" class="cb-btn cb-reject" data-choice="rejected">Reject non-essential</button>' +
      '<button type="button" class="cb-btn cb-accept" data-choice="accepted">Accept all</button>' +
      '</div>' +
      '<p class="cb-note" aria-live="polite"><a href="cookies.html">Read our Cookies Policy</a></p>';
    document.body.appendChild(banner);
    banner.querySelectorAll('.cb-btn').forEach(function (btn) {
      btn.addEventListener('click', function () { choose(btn.getAttribute('data-choice'), btn); });
    });
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { if (banner) banner.classList.add('show'); });
    });
    var first = banner.querySelector('.cb-accept');
    if (first) first.focus({ preventScroll: true });
  }

  function init() {
    injectStyle();
    document.querySelectorAll('[data-cookie-settings]').forEach(function (el) {
      el.addEventListener('click', open);
    });
    if (read() === null) open();
    else ensurePill();
  }

  window.vastryloCookies = { open: open, current: read };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
