VASTRYLO (Vastrylo v2.1.1 base) — NETLIFY + SUPABASE POSTGRESQL LAUNCH
======================================================

This package includes the Vastrylo static storefront, a Netlify serverless order
endpoint, and a Supabase PostgreSQL schema. Supabase is already the intended
PostgreSQL provider; the schema is the database setup script.

SECURITY CHANGES IN THIS REVISION
- Order header, order lines and stock decrement now run in one PostgreSQL transaction.
- Stock RPC rejects zero/negative quantities and is executable only by service_role.
- Admin role helper has a fixed search_path and restricted execution.
- Rate limiting no longer interpolates untrusted IP text into a PostgREST .or() filter.
- The function trusts only Netlify's connection IP header, not user-controlled X-Forwarded-For.
- Added basic phone, PIN-code and price-composition database constraints.
- Tightened CSP image sources and added object-src/base-uri/form-action restrictions.

IMPORTANT LIMITATIONS
- This is a source-level hardening pass, not a live penetration test.
- The storefront still needs a real Supabase project, UPI ID, and admin account.
- Turnstile is optional but recommended; configure both its public site key in config.js
  and its secret key in Netlify environment variables.
- Never put the Supabase service_role key in config.js or any browser file.
- Existing database installations should take a backup before applying schema changes.
  If the schema has already been run, the new constraints may fail if old rows violate them.

DEPLOYMENT
1. Create a Supabase project (PostgreSQL).
2. In Supabase SQL Editor, run supabase_schema.sql. For an existing database, back it up
   first and review any constraint errors before retrying.
3. Create the admin user in Supabase Authentication.
4. Insert the matching profile row:
   INSERT INTO public.profiles (id, email, role)
   VALUES ('AUTH_USER_UUID', 'YOUR_ADMIN_EMAIL', 'admin');
5. Edit config.js with the Supabase Project URL, anon public key and your actual UPI ID.
   The anon key is public by design; service_role is not.
6. Push this folder to a Git repository and import it into Netlify.
7. Set Netlify environment variables:
   SUPABASE_URL
   SUPABASE_SERVICE_ROLE_KEY
   TURNSTILE_SECRET_KEY (optional)
8. Deploy and test checkout, admin login, order updates and stock handling.

CUSTOM DOMAIN
A domain such as vastrylo.in must be registered by you (or you must
already own it). Add it in Netlify -> Domain management and follow the DNS records
Netlify provides. Do not change nameservers or DNS records until you know where your
domain's email is hosted.


VASTRYLO LAUNCH CHECKLIST (must be done before going live)
- config.js: paste the Supabase URL and anon key, and replace UPI_ID "yourname@upi" with the real UPI ID.
- Search all files for "todo" highlights and fill or remove them:
  contact.html (phone, business address), privacy.html and terms.html (dates, jurisdiction city),
  shipping.html (shipping charges / COD fee), terms.html (payment wording).
- Confirm policy wording matches checkout: the current checkout offers UPI booking + COD only (no cards or net banking) and adds no shipping or COD handling fee.
- Legal pages are templates: have them reviewed for your business structure before launch.
- Google AdSense: send the ads.txt line; it must be served at /ads.txt from the domain root.
- Domain: set SITE_URL at the top of tools/build_pages.py to the LIVE domain, then run `python3 tools/build_pages.py`.
  It updates every canonical URL, the sitemap and robots.txt. Canonical URLs must match a live page.
- The catalog starts empty. Add products (Men / Women / Kids) in the Admin Panel.
