#!/usr/bin/env python3
"""
Vastrylo static page builder.

Run from the repo root:
    python3 tools/build_pages.py

What it does (idempotent, safe to re-run):
  - Sets every canonical URL, og:url, JSON-LD url and sitemap entry to SITE_URL.
    Each page gets exactly ONE static canonical pointing to its own URL.
  - Creates the section pages: men, women, kids, size-guide, faq, cookies, terms.
  - Adds the Google consent snippet (non-personalised ads until the visitor accepts).
  - Adds the cookie banner script (accept / reject) to every page.
  - Writes robots.txt and sitemap.xml from the same page list.

Change SITE_URL below when the final domain is connected (e.g. https://www.vastrylo.in).
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

# ---- The one place to change the domain. Must be the URL that is LIVE. ----
SITE_URL = "https://vastrylo.netlify.app"
ADS_CLIENT = "ca-pub-6945033128663143"

PUBLIC_PAGES = [
    ("index.html", ""),
    ("men.html", "Men"),
    ("women.html", "Women"),
    ("kids.html", "Kids"),
    ("electronics.html", "Electronics"),
    ("toys.html", "Toys"),
    ("jackets-blazers.html", "Jackets & Blazers"),
    ("size-guide.html", ""),
    ("care-guide.html", ""),
    ("faq.html", ""),
    ("about.html", ""),
    ("contact.html", ""),
    ("shipping.html", ""),
    ("returns.html", ""),
    ("privacy.html", ""),
    ("terms.html", ""),
    ("cookies.html", ""),
]

# Consent snippet: ads stay non-personalised until the visitor accepts.
CONSENT_SNIPPET = (
    "<script>(function(){var c=null;try{c=localStorage.getItem('vastrylo_cookie_consent')}catch(e){}"
    "window.adsbygoogle=window.adsbygoogle||[];"
    "window.adsbygoogle.requestNonPersonalizedAds=(c==='accepted')?0:1;})();</script>"
)
ADS_TAG = (
    f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADS_CLIENT}" '
    'crossorigin="anonymous"></script>'
)

FONT_LINKS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com" />\n'
    '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />\n'
    '  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600'
    '&family=Figtree:wght@400;500;600;700&display=swap" rel="stylesheet" />'
)

BASE_CSS = """
    :root { --bg:#F7F4EC; --surface:#FFFDF8; --border:#E2DCCB; --text:#1B211E; --muted:#5E665F; --primary:#0F4D3A; --gold:#B08A2E; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:'Figtree', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:var(--bg); color:var(--text); font-size:16px; line-height:1.65; -webkit-font-smoothing:antialiased; }
    header { border-bottom:1px solid var(--border); background:rgba(247,244,236,0.95); }
    .bar { max-width:860px; margin:0 auto; padding:14px 16px; }
    .bar a.brand { display:flex; align-items:center; gap:12px; text-decoration:none; color:var(--primary); }
    .bar img { width:38px; height:38px; object-fit:contain; }
    .bar span { font-family:'Cormorant Garamond', Georgia, serif; font-size:1.5rem; font-weight:600; letter-spacing:0.06em; }
    main { max-width:860px; margin:0 auto; padding:56px 16px 64px; }
    h1 { font-family:'Cormorant Garamond', Georgia, serif; font-weight:500; font-size:clamp(2.2rem,5vw,3rem); line-height:1.08; color:var(--primary); margin-bottom:10px; }
    h1::after { content:""; display:block; width:56px; height:1px; background:var(--gold); margin-top:22px; }
    h2 { font-size:1.08rem; font-weight:600; margin:32px 0 8px; color:var(--text); }
    p { margin:10px 0; color:#3A423D; }
    ul, ol { margin:8px 0 8px 22px; color:#3A423D; }
    li { margin:6px 0; }
    .meta { color:var(--muted); font-size:0.92rem; }
    a { color:var(--primary); text-underline-offset:3px; }
    .todo { background:#F4EBD2; color:#6B5214; padding:0 4px; }
    .card { border-top:1px solid var(--border); margin-top:28px; padding-top:18px; }
    .lead { font-size:1.08rem; color:var(--text); }
    .actions { display:flex; flex-wrap:wrap; gap:12px; margin:22px 0 8px; }
    .btn { display:inline-flex; align-items:center; justify-content:center; height:46px; padding:0 22px; border:1px solid var(--primary); border-radius:2px; background:var(--primary); color:#FFFDF8; font:600 15px/1 'Figtree', sans-serif; text-decoration:none; transition:background-color .25s, color .25s, transform .2s cubic-bezier(.22,1,.36,1); }
    .btn:hover { background:#0A3628; transform:translateY(-1px); }
    .btn:active { transform:scale(.97); }
    .btn.ghost { background:transparent; color:var(--primary); }
    .btn.ghost:hover { background:var(--surface); }
    .btn:focus-visible, a:focus-visible { outline:2px solid var(--gold); outline-offset:3px; }
    .grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin:18px 0; }
    .tile { background:var(--surface); border:1px solid var(--border); padding:16px 16px 14px; }
    .tile strong { display:block; font-family:'Cormorant Garamond', Georgia, serif; font-size:1.25rem; font-weight:600; color:var(--primary); }
    .tile span { color:var(--muted); font-size:0.92rem; }
    table { width:100%; border-collapse:collapse; margin:14px 0 6px; background:var(--surface); font-size:0.95rem; }
    th, td { text-align:left; padding:10px 12px; border-bottom:1px solid var(--border); }
    th { color:var(--primary); font-weight:600; background:#F1EDE1; }
    details { border-bottom:1px solid var(--border); padding:14px 0; }
    summary { cursor:pointer; font-weight:600; color:var(--text); list-style:none; }
    summary::-webkit-details-marker { display:none; }
    summary::after { content:"+"; float:right; color:var(--gold); font-weight:600; }
    details[open] summary::after { content:"\\2212"; }
    details p { margin-top:8px; }
    footer { border-top:1px solid var(--border); background:var(--surface); color:var(--muted); font-size:0.92rem; }
    footer .wrap { max-width:860px; margin:0 auto; padding:24px 16px; display:flex; flex-wrap:wrap; gap:12px 18px; justify-content:space-between; }
    .footer-links { display:flex; flex-wrap:wrap; gap:8px 16px; }
    footer a { color:var(--muted); text-decoration:none; }
    footer a:hover { color:var(--primary); text-decoration:underline; }
    footer button.linklike { background:none; border:0; padding:0; font:inherit; color:var(--muted); cursor:pointer; }
    footer button.linklike:hover { color:var(--primary); text-decoration:underline; }
    @media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition-duration:.01ms !important; animation-duration:.01ms !important; } }
"""

FOOTER = """<footer><div class="wrap">
    <div>&copy; 2026 Vastrylo. All rights reserved.</div>
    <nav class="footer-links" aria-label="Footer">
      <a href="men.html">Men</a><a href="women.html">Women</a><a href="kids.html">Kids</a>
      <a href="electronics.html">Electronics</a><a href="toys.html">Toys</a><a href="jackets-blazers.html">Jackets &amp; Blazers</a>
      <a href="size-guide.html">Size Guide</a><a href="faq.html">FAQ</a>
      <a href="about.html">About Us</a><a href="contact.html">Contact Us</a>
      <a href="shipping.html">Shipping Policy</a><a href="returns.html">Return &amp; Refund Policy</a>
      <a href="privacy.html">Privacy Policy</a><a href="terms.html">Terms &amp; Conditions</a>
      <a href="cookies.html">Cookies Policy</a><button type="button" class="linklike" data-cookie-settings>Cookie settings</button>
    </nav>
  </div></footer>"""

INDEX_FOOTER = """<footer>
    <div class="container footer-wrap">
      <div>&copy; 2026 Vastrylo. All rights reserved.</div>
      <nav class="footer-links" aria-label="Footer">
        <a href="men.html">Men</a>
        <a href="women.html">Women</a>
        <a href="kids.html">Kids</a>
        <a href="electronics.html">Electronics</a>
        <a href="toys.html">Toys</a>
        <a href="jackets-blazers.html">Jackets &amp; Blazers</a>
        <a href="size-guide.html">Size Guide</a>
        <a href="faq.html">FAQ</a>
        <a href="about.html">About Us</a>
        <a href="contact.html">Contact Us</a>
        <a href="shipping.html">Shipping Policy</a>
        <a href="returns.html">Return &amp; Refund Policy</a>
        <a href="privacy.html">Privacy Policy</a>
        <a href="terms.html">Terms &amp; Conditions</a>
        <a href="cookies.html">Cookies Policy</a>
        <a href="#" data-cookie-settings>Cookie settings</a>
        <a onclick="openAdminModal()">Admin</a>
      </nav>
    </div>
  </footer>"""

COOKIE_JS = r"""/* Vastrylo cookie choice: accept / reject with motion. Self-contained, no libraries. */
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
"""


def write(path, text):
    (ROOT / path).write_text(text, encoding="utf-8")
    print("wrote", path)


def head(title, desc, path, extra_css=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{desc}" />
  <meta name="robots" content="index, follow" />
  <link rel="canonical" href="{SITE_URL}/{path}" />
  <link rel="icon" href="logo.png" type="image/png" />
  {CONSENT_SNIPPET}
  {ADS_TAG}
  <meta name="theme-color" content="#0f5a45" />
  {FONT_LINKS}
  <style>{BASE_CSS}{extra_css}</style>
</head>"""


def page(title, desc, path, h1, body, extra_css=""):
    return f"""{head(title, desc, path, extra_css)}
<body>
  <header><div class="bar"><a class="brand" href="index.html"><img src="logo.png" alt="Vastrylo logo" width="40" height="40" /><span>Vastrylo</span></a></div></header>
  <main>
    <h1>{h1}</h1>
{body}
  </main>
  {FOOTER}
  <script src="cookie-consent.js" defer></script>
</body>
</html>
"""


# ---------------------------------------------------------------- new pages
def category_page(cat, title, desc, h1, intro, items=None):
    url_cat = cat.replace("&", "%26").replace(" ", "%20")
    list_html = ""
    if items:
        lis = "".join(f"<li>{i}</li>" for i in items)
        list_html = f"    <h2>What you will find</h2>\n    <ul>{lis}</ul>\n"
    body = f"""    <p class="lead">{intro}</p>
{list_html}    <div class="actions">
      <a class="btn" href="index.html?cat={url_cat}#catalog">Browse {cat}</a>
      <a class="btn ghost" href="size-guide.html">Size guide</a>
    </div>
    <div class="card"><p>Delivery and returns: see our <a href="shipping.html">Shipping Policy</a> and <a href="returns.html">Return &amp; Refund Policy</a>.</p></div>"""
    slug = cat.lower().replace(" & ", "-").replace(" ", "-")
    return page(title, desc, slug + ".html", h1, body)


MEN = category_page(
    "Men",
    "Men's Clothing Online India | Shirts, Polos & Casual Wear | Vastrylo",
    "Shop men's shirts, polo t-shirts and everyday casual wear at Vastrylo. Honest prices, Cash on Delivery and UPI booking across India.",
    "Men's clothing",
    "Everyday comfort, clean fits and fabrics that feel good through the whole day. Our men's range covers "
    "casual shirts, polo t-shirts and checked styles for work, college and weekends.",
    [
        "Casual and single-pocket shirts for everyday wear",
        "Cotton polo t-shirts in regular and short-sleeve fits",
        "Slim-fit checked shirts for a sharper casual look",
    ],
)

WOMEN = category_page(
    "Women",
    "Women's Clothing Online India | Kurtas, Dresses & Shirt Dresses | Vastrylo",
    "Shop women's kurtas, rayon dresses and shirt dresses at Vastrylo. Honest prices, Cash on Delivery and UPI booking across India.",
    "Women's clothing",
    "From straight cotton kurtas for daily wear to rayon dresses and shirt dresses for outings, our women's "
    "range is built around soft fabrics, printed and embroidered details and comfortable fits.",
    [
        "Straight cotton kurtas with prints and embroidered yokes",
        "Rayon dresses in floral and monochrome prints",
        "Rayon shirt dresses for everyday and casual outings",
    ],
)

KIDS = category_page(
    "Kids",
    "Kids Clothing Online India | Cotton Sets & Everyday Wear | Vastrylo",
    "Shop cotton clothing sets and everyday wear for kids at Vastrylo. Soft fabrics, bright colours and Cash on Delivery across India.",
    "Kids' clothing",
    "Soft cotton that is easy to wear and easy to wash. Our kids' range includes matching top and pant sets "
    "and comfortable everyday pieces for play, school and family time.",
    [
        "Cotton top and pant sets in bright stripes and colours",
        "Girls' clothing sets in pure cotton",
        "Comfortable everyday wear with easy-fit cuts",
    ],
)

ELECTRONICS = category_page(
    "Electronics",
    "Electronics Accessories Online India | Vastrylo",
    "Browse electronic accessories at Vastrylo. Products are listed as they become available, with Cash on Delivery across India.",
    "Electronics",
    "Everyday electronic accessories for your phone and audio. Products are added here as they become available, "
    "each with its own photos, price and description.",
)

TOYS = category_page(
    "Toys",
    "Toys for Kids Online India | Vastrylo",
    "Browse toys for kids at Vastrylo. Products are listed as they become available, with Cash on Delivery across India.",
    "Toys",
    "Toys for play at home. Products are added here as they become available, each with its own photos, price "
    "and description.",
)

JACKETS_BLAZERS = category_page(
    "Jackets & Blazers",
    "Jackets & Blazers Online India | Men, Women & Kids | Vastrylo",
    "Browse jackets and blazers for men, women and kids at Vastrylo. Products are listed as they become available, with Cash on Delivery across India.",
    "Jackets & Blazers",
    "Jackets and blazers for cooler weather and occasions. Products are added here as they become available, "
    "each with its own photos, sizes and size chart.",
)

SIZE_GUIDE_BODY = """    <p class="lead">Use this guide to pick the right size before you order. Measure a piece of clothing you already wear that fits well, and compare it with the chart below.</p>
    <h2>How to measure</h2>
    <ul>
      <li><strong>Chest:</strong> measure around the fullest part of the chest, keeping the tape level under the arms.</li>
      <li><strong>Waist:</strong> measure around the natural waist, just above the belly button.</li>
      <li><strong>Kids:</strong> go by age and height. If your child is between two sizes, choose the bigger one.</li>
    </ul>
    <h2>Shirts (inches)</h2>
    <p>Chart for our men's casual shirts. Each product page shows its own chart, and that chart applies to the product.</p>
    <table>
      <tr><th>Size</th><th>Chest/Bust</th><th>Brand Size</th><th>Shoulder</th><th>Sleeve Length</th></tr>
      <tr><td>M</td><td>40</td><td>M</td><td>17.5</td><td>17.5</td></tr>
      <tr><td>L</td><td>42</td><td>L</td><td>18.5</td><td>18.5</td></tr>
      <tr><td>XL</td><td>44</td><td>XL</td><td>19</td><td>19</td></tr>
      <tr><td>XXL</td><td>46</td><td>XXL</td><td>19.5</td><td>19.5</td></tr>
    </table>
    <h2>Trousers (inches)</h2>
    <p>Chart for our trousers. Waist and inseam are the two measurements to check first.</p>
    <table>
      <tr><th>Size</th><th>To Fit Waist</th><th>Inseam Length</th><th>Outseam Length</th></tr>
      <tr><td>30</td><td>30.0</td><td>28.0</td><td>39.0</td></tr>
      <tr><td>32</td><td>32.0</td><td>27.5</td><td>39.0</td></tr>
      <tr><td>34</td><td>34.0</td><td>27.5</td><td>39.5</td></tr>
      <tr><td>36</td><td>36.0</td><td>27.0</td><td>39.5</td></tr>
    </table>
    <h2>Kids (by age)</h2>
    <table>
      <tr><th>Age</th><th>Approx. height (cm)</th></tr>
      <tr><td>2 to 3 years</td><td>92 to 98</td></tr>
      <tr><td>4 to 5 years</td><td>104 to 110</td></tr>
      <tr><td>6 to 7 years</td><td>116 to 122</td></tr>
      <tr><td>8 to 9 years</td><td>128 to 134</td></tr>
      <tr><td>10 to 11 years</td><td>140 to 146</td></tr>
    </table>
    <div class="card"><p></p>
    <p>Fabrics can stretch or shrink slightly, so a small difference is normal. For help choosing, write to <a href="contact.html">our support team</a>.</p></div>"""

CARE_BODY = """    <p class="lead">Simple steps to keep your clothes looking good for longer. Always follow the care label sewn inside the garment first; it overrides this general guide.</p>
    <h2>Before the first wash</h2>
    <ul>
      <li>Check the care label for the wash temperature and drying method.</li>
      <li>Wash new, brightly coloured pieces separately for the first time, because some dye can run.</li>
    </ul>
    <h2>Washing</h2>
    <ul>
      <li>Use cold or lukewarm water and a mild detergent.</li>
      <li>Wash printed and embroidered pieces inside out, on a gentle cycle, or by hand.</li>
      <li>Do not use bleach on coloured or printed clothes.</li>
    </ul>
    <h2>Drying</h2>
    <ul>
      <li>Dry in the shade, away from direct sunlight, so prints do not fade.</li>
      <li>Avoid high-heat tumble drying. Shape clothes while they are still damp.</li>
    </ul>
    <h2>Ironing and storage</h2>
    <ul>
      <li>Iron on a low heat setting. For embroidery and chikankari, iron on the reverse side.</li>
      <li>Store clothes dry and folded. Keep them away from direct sunlight and damp places.</li>
    </ul>
    <div class="card"><p>Questions about a product? See our <a href="size-guide.html">Size Guide</a> or <a href="contact.html">contact us</a>.</p></div>"""

CARE = page(
    "Clothing Care Guide: Washing, Drying & Ironing | Vastrylo",
    "How to wash, dry, iron and store your clothes so prints, embroidery and fabrics last longer.",
    "care-guide.html",
    "Clothing care guide",
    CARE_BODY,
)

SIZE_GUIDE = page(
    "Size Guide: Men, Women & Kids | Vastrylo",
    "Size guide for Vastrylo men's, women's and kids' clothing. Measure chest, bust and waist and pick the right size.",
    "size-guide.html",
    "Size guide",
    SIZE_GUIDE_BODY,
)

FAQ_ITEMS = [
    ("How do I place an order?",
     "Choose your size and quantity, add the item to your cart, and go to checkout. Enter your delivery details and "
     "confirm your order. Your cart total is calculated on our server, so the price you see is the price you pay."),
    ("What is UPI advance booking?",
     "Some products need a small advance payment by UPI to book the order. Pay that amount to the UPI ID shown at checkout, "
     "enter the 12-digit UPI reference number (UTR), and submit. The remaining balance is paid in cash on delivery."),
    ("Is Cash on Delivery available?",
     "Yes. Products without an advance booking are paid fully in cash on delivery. Products with a booking amount pay the "
     "balance in cash on delivery."),
    ("When will my order be shipped?",
     "Orders are processed and dispatched within 24 to 48 hours, excluding Sundays and public holidays. Delivery times "
     "are listed in our Shipping Policy."),
    ("How will I track my order?",
     "Once your order ships, you will receive a tracking link by SMS or WhatsApp and by email."),
    ("Can I return or exchange an item?",
     "Yes, you can request a return or exchange within 7 days of delivery, if the item meets the conditions in our "
     "Return &amp; Refund Policy."),
    ("How do I choose the right size?",
     "Use the <a href=\"size-guide.html\">size guide</a>. If you are between sizes, write to us and we will help you choose."),
    ("How do I contact you?",
     "Email <a href=\"mailto:nodebridgelabs@gmail.com\" aria-label='Email Vastrylo' title='Email Vastrylo'><svg viewBox='0 0 24 24' width='22' height='22' fill='none' stroke='currentColor' stroke-width='1.8' aria-hidden='true'><rect x='3' y='5' width='18' height='14' rx='2'/><path d='m3 7 9 6 9-6'/></svg></a> or visit our <a href=\"contact.html\">Contact page</a>."),
]
FAQ_BODY = "    <p class=\"lead\">Quick answers about ordering, payment, delivery and returns. Can't find what you need? "\
           "<a href=\"contact.html\">Contact us</a>.</p>\n" + "\n".join(
    f"    <details><summary>{q}</summary><p>{a}</p></details>" for q, a in FAQ_ITEMS)
FAQ = page(
    "FAQ: Orders, Payment, Delivery & Returns | Vastrylo",
    "Answers to common questions about ordering, UPI advance booking, Cash on Delivery, shipping and returns at Vastrylo.",
    "faq.html",
    "Frequently asked questions",
    FAQ_BODY,
)

COOKIES_BODY = """    <p class="lead">This page explains which cookies and similar technologies Vastrylo uses, why we use them, and how you can control them.</p>
    <h2>What are cookies?</h2>
    <p>Cookies and similar storage (such as local storage) are small pieces of data that a website saves on your device. They help a site remember things, such as your cart, and, with your permission, show ads that suit you.</p>
    <h2>Cookies and storage we use</h2>
    <table>
      <tr><th>Name</th><th>Purpose</th><th>Type</th><th>Lasts</th></tr>
      <tr><td>sv_cart</td><td>Keeps the items in your cart</td><td>Essential</td><td>Until you clear the cart or site data</td></tr>
      <tr><td>vastrylo_cookie_consent</td><td>Remembers your accept or reject choice</td><td>Essential</td><td>Until you clear site data</td></tr>
      <tr><td>Admin session</td><td>Keeps the store owner signed in. Only used by admins.</td><td>Essential</td><td>Until sign out</td></tr>
      <tr><td>Google advertising cookies (for example __gads and IDE)</td><td>Show and measure ads through Google AdSense. Personalised only if you accept.</td><td>Advertising</td><td>Set by Google, varies by cookie</td></tr>
    </table>
    <h2>Essential storage</h2>
    <p>Essential storage is needed for the site to work. The cart and the consent choice are stored in your browser. These do not track you across other websites, and the site works without advertising cookies.</p>
    <h2>Advertising cookies</h2>
    <p>This site shows ads through Google AdSense. If you <strong>accept</strong>, Google may use cookies to show ads based on your visits to this and other websites. If you <strong>reject</strong>, ads are still shown but are not personalised, and Google does not use these cookies to tailor ads to you.</p>
    <p>You can also manage ad personalisation in <a href="https://adssettings.google.com" rel="noopener">Google Ads Settings</a> and read how Google uses data at <a href="https://policies.google.com/technologies/ads" rel="noopener">Google's advertising policy page</a>.</p>
    <h2>Analytics</h2>
    <p>We do not currently use analytics cookies. If we add any, we will update this page and ask for your consent first.</p>
    <h2>How to change your choice</h2>
    <ul>
      <li>Click <strong>Cookie settings</strong> at the bottom of any page and choose again.</li>
      <li>Clear the site data in your browser settings. The banner will appear again on your next visit.</li>
      <li>Block cookies in your browser. Note that the cart may not work if you block essential storage.</li>
    </ul>
    <h2>Changes to this policy</h2>
    <p>We may update this policy when our services or the law change. The latest version is always on this page.</p>
    <div class="card"><p>Questions about cookies? Email <a href="mailto:nodebridgelabs@gmail.com">nodebridgelabs@gmail.com</a> or see our <a href="privacy.html">Privacy Policy</a>.</p>
    <p class="meta">Last updated: <span class="todo">20 December 2026</span></p></div>"""
COOKIES = page(
    "Cookies Policy | Vastrylo",
    "Which cookies Vastrylo uses, why we use them, and how to accept, reject or change your choice.",
    "cookies.html",
    "Cookies policy",
    COOKIES_BODY,
)

TERMS_SECTIONS = [
    ("1. Who we are and acceptance",
     "This website is operated by Vastrylo (\"we\", \"us\", \"our\"). By accessing, browsing or buying from this website, "
     "you agree to these Terms &amp; Conditions and to our <a href=\"privacy.html\">Privacy Policy</a>, "
     "<a href=\"cookies.html\">Cookies Policy</a>, <a href=\"shipping.html\">Shipping Policy</a> and "
     "<a href=\"returns.html\">Return &amp; Refund Policy</a>. If you do not agree, please do not use the website."),
    ("2. Eligibility and accounts",
     "You must be at least 18 years old to place an order, or use the website under the supervision of a parent or legal guardian. "
     "You agree to give accurate name, phone, address and PIN code details, and to keep your information up to date. "
     "You are responsible for all activity that happens through your orders."),
    ("3. Products, colours and sizes",
     "We show our clothing as accurately as we can. Colours may look slightly different on your screen because of lighting and "
     "display settings. Size charts are indicative, and a small difference (about 0.5 to 1 inch) can occur depending on fabric and style. "
     "See the <a href=\"size-guide.html\">size guide</a>. All products are subject to availability, and we may discontinue any item."),
    ("4. Prices and taxes",
     "All prices are in Indian Rupees (INR). Prices are shown as stated at checkout, and the order total is calculated on our server. "
     "We may change prices or offers at any time before you place an order. If a price is shown in error (for example, a clear "
     "typing mistake), we may cancel the affected order and tell you, and we will refund any amount already paid for it."),
    ("5. Payment",
     "Payment is made in one or two parts. Where a UPI advance booking applies, you pay that amount by UPI and enter the 12-digit "
     "UPI reference number (UTR). The balance is paid in cash on delivery. We may verify each UPI payment before accepting an order. "
     "A UTR can only be used for one order. We do not store your card or bank details."),
    ("6. Order acceptance and cancellation",
     "Placing an order is an offer to buy. We accept the order when we confirm it, which may be after we verify the UPI payment. "
     "We may decline or cancel an order for reasons such as stock problems, failed verification, incorrect details or suspected misuse. "
     "If you want to cancel, contact us as soon as possible. Orders that have already been dispatched may not be cancellable."),
    ("7. Shipping, returns and refunds",
     "Delivery times, charges and courier arrangements are in our <a href=\"shipping.html\">Shipping Policy</a>. "
     "Returns, exchanges and refunds are governed by our <a href=\"returns.html\">Return &amp; Refund Policy</a>."),
    ("8. Acceptable use",
     "You agree not to misuse the website. This includes trying to gain unauthorised access, placing fake or bulk orders, "
     "submitting false payment references, scraping content in a way that harms the site, or using it for unlawful purposes. "
     "We may block orders or accounts that break these rules."),
    ("9. Intellectual property",
     "The Vastrylo name, logo, product photos, text and design belong to Vastrylo or its licensors. You may view and "
     "buy from the website for personal use. You may not copy, reproduce or reuse our content without written permission."),
    ("10. Advertisements and third-party links",
     "This website may show advertisements, including ads served by Google AdSense. We do not control the content of "
     "advertisers or third-party websites we link to, and we are not responsible for them. Your choices about cookies and "
     "ad personalisation are explained in our <a href=\"cookies.html\">Cookies Policy</a>."),
    ("11. Disclaimers",
     "The website and its content are provided \"as is\". We do our best to keep the site accurate and available, but we do "
     "not promise that it will always be uninterrupted or error-free."),
    ("12. Limitation of liability",
     "To the extent allowed by law, Vastrylo is not liable for indirect or consequential losses arising from the use of the website "
     "or from the products we sell. Our total liability for any order is limited to the amount you paid for that order. "
     "Nothing in these terms limits any rights you have under Indian consumer law."),
    ("13. Changes to these terms",
     "We may update these terms from time to time. The updated version will be posted on this page with a new date. "
     "Continuing to use the website after a change means you accept the new terms."),
    ("14. Governing law and disputes",
     "These terms are governed by the laws of India. Courts at <span class=\"todo\">Delhi</span> "
     "will have jurisdiction, subject to any rights you have under consumer protection law."),
    ("15. Contact",
     "For questions about these terms, email <a href=\"mailto:nodebridgelabs@gmail.com\" aria-label='Email Vastrylo' title='Email Vastrylo'><svg viewBox='0 0 24 24' width='22' height='22' fill='none' stroke='currentColor' stroke-width='1.8' aria-hidden='true'><rect x='3' y='5' width='18' height='14' rx='2'/><path d='m3 7 9 6 9-6'/></svg></a> or visit our "
     "<a href=\"contact.html\">Contact page</a>."),
]
TERMS_BODY = """    <p class="meta">Last updated: <span class="todo">20 December 2026</span></p>
    <p class="lead">Please read these Terms &amp; Conditions before you use Vastrylo. They explain how the website works, how orders and payments are handled, and what you can expect from us.</p>
""" + "\n".join(
    f"    <h2>{t}</h2>\n    <p>{b}</p>" for t, b in TERMS_SECTIONS)
TERMS = page(
    "Terms & Conditions | Vastrylo",
    "Terms and conditions for using the Vastrylo website, placing orders, UPI advance booking, Cash on Delivery, returns and more.",
    "terms.html",
    "Terms &amp; Conditions",
    TERMS_BODY,
)

NEW_PAGES = {
    "men.html": MEN, "women.html": WOMEN, "kids.html": KIDS,
    "electronics.html": ELECTRONICS, "toys.html": TOYS, "jackets-blazers.html": JACKETS_BLAZERS,
    "size-guide.html": SIZE_GUIDE, "care-guide.html": CARE, "faq.html": FAQ,
    "cookies.html": COOKIES, "terms.html": TERMS,
}

# ---------------------------------------------------------------- patch existing
def patch_existing(name):
    p = ROOT / name
    s = p.read_text(encoding="utf-8")
    # 1. one canonical, pointing to this page's own URL
    s = re.sub(r'<link rel="canonical" href="[^"]*"\s*/?>',
               f'<link rel="canonical" href="{SITE_URL}/{name}" />', s)
    # 2. consent snippet before the ads loader (once)
    if "requestNonPersonalizedAds" not in s:
        s = _insert_consent(s)
    # 3. shared footer
    footer = INDEX_FOOTER if name == "index.html" else FOOTER
    s = re.sub(r"<footer>.*?</footer>", footer, s, count=1, flags=re.S)
    # 4. cookie banner script (once)
    if "cookie-consent.js" not in s:
        s = s.replace("</body>", '  <script src="cookie-consent.js" defer></script>\n</body>', 1)
    # 5. domain in og/JSON-LD/text
    s = s.replace("https://www.vastrylo.in", SITE_URL)
    p.write_text(s, encoding="utf-8")
    print("patched", name)


def _insert_consent(s):
    tag = re.search(r'<script async src="https://pagead2\.googlesyndication\.com[^>]*></script>', s)
    if not tag:
        return s.replace("</head>", "  " + CONSENT_SNIPPET + "\n</head>", 1)
    return s[:tag.start()] + CONSENT_SNIPPET + "\n  " + s[tag.start():]


def build_sitemap():
    urls = "\n".join(
        f"  <url><loc>{SITE_URL}/{'' if name == 'index.html' else name}</loc></url>"
        for name, _ in PUBLIC_PAGES)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "\n</urlset>\n")
    write("sitemap.xml", xml)


def build_robots():
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")


def main():
    write("cookie-consent.js", COOKIE_JS)
    for name, html_text in NEW_PAGES.items():
        write(name, html_text)
    for name in ["index.html", "about.html", "contact.html", "shipping.html", "returns.html", "privacy.html"]:
        patch_existing(name)
    build_sitemap()
    build_robots()


if __name__ == "__main__":
    main()
