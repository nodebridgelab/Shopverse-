const crypto = require('crypto');
const { Client } = require('pg');

// NEON_DATABASE_URL: the pooled Postgres connection string, set ONLY in Netlify env vars.
const databaseUrl = process.env.NEON_DATABASE_URL;
const turnstileSecret = process.env.TURNSTILE_SECRET_KEY || '';

const sanitize = (str) => String(str || '').replace(/[<>]/g, '').trim();

const hasMaliciousPattern = (str) => {
  const s = String(str || '');
  const patterns = [
    /(\b(SELECT|UNION|INSERT|UPDATE|DELETE|DROP|ALTER)\b.*\b(FROM|INTO|TABLE|WHERE)\b)/i,
    /(--|;\s*DROP|\/\*|\*\/)/i,
    /(ignore previous instructions|system prompt|act as admin)/i
  ];
  return patterns.some((rx) => rx.test(s));
};

exports.handler = async (event) => {
  const headers = {
    'Content-Type': 'application/json',
    'X-Content-Type-Options': 'nosniff',
    'Cache-Control': 'no-store'
  };

  if (event.httpMethod !== 'POST') {
    return { statusCode: 405, headers, body: JSON.stringify({ error: 'Method Not Allowed' }) };
  }

  if (!databaseUrl) {
    return {
      statusCode: 500,
      headers,
      body: JSON.stringify({ error: 'Server environment variables not configured in Netlify.' })
    };
  }

  const db = new Client({ connectionString: databaseUrl, ssl: { rejectUnauthorized: true } });

  try {
    const body = JSON.parse(event.body || '{}');
    const { items, customer, upiUtr, honeypot, turnstileToken } = body;

    // 1. Honeypot Bot Trap (real users never fill this hidden field)
    if (honeypot && String(honeypot).trim().length > 0) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Request rejected.' }) };
    }

    // 2. Optional Cloudflare Turnstile Verification
    // Trust only Netlify's connection-IP header. Do not trust user-controlled X-Forwarded-For.
    const rawClientIp = String(event.headers['x-nf-client-connection-ip'] || '').trim();
    const clientIp = rawClientIp && rawClientIp.length <= 64 ? rawClientIp : null;
    if (turnstileSecret) {
      if (!turnstileToken) {
        return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please complete the security verification check.' }) };
      }
      const verifyRes = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ secret: turnstileSecret, response: turnstileToken, remoteip: clientIp })
      });
      const verifyData = await verifyRes.json();
      if (!verifyData.success) {
        return { statusCode: 403, headers, body: JSON.stringify({ error: 'Bot verification failed. Please refresh and try again.' }) };
      }
    }

    const name = sanitize(customer?.name);
    const phone = sanitize(customer?.phone);
    const address = sanitize(customer?.address);
    const pincode = sanitize(customer?.pincode);
    const utr = sanitize(upiUtr).toUpperCase();

    if (hasMaliciousPattern(name) || hasMaliciousPattern(address) || hasMaliciousPattern(utr)) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Suspicious input blocked by security filter.' }) };
    }

    if (!name || name.length < 2 || name.length > 80) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please enter a valid full name.' }) };
    }
    if (!/^[6-9]\d{9}$/.test(phone)) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please enter a valid 10-digit Indian mobile number.' }) };
    }
    if (!address || address.length < 8 || address.length > 300) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please enter a complete delivery address.' }) };
    }
    if (!/^\d{6}$/.test(pincode)) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please enter a valid 6-digit PIN code.' }) };
    }
    if (!Array.isArray(items) || items.length === 0 || items.length > 15) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Invalid shopping cart.' }) };
    }

    await db.connect();

    // 3. Server-Side Rate Limiting (Max 3 orders per IP or Phone within 15 minutes)
    const { rows: rateRows } = await db.query(
      `SELECT
         COUNT(*) FILTER (WHERE phone = $1) AS phone_count,
         COUNT(*) FILTER (WHERE $2::text IS NOT NULL AND client_ip = $2) AS ip_count
       FROM public.vastrylo_orders
       WHERE created_at >= now() - interval '15 minutes'
         AND (phone = $1 OR ($2::text IS NOT NULL AND client_ip = $2))`,
      [phone, clientIp]
    );
    const phoneCount = Number(rateRows[0]?.phone_count || 0);
    const ipCount = Number(rateRows[0]?.ip_count || 0);

    if (phoneCount >= 3 || ipCount >= 3) {
      return {
        statusCode: 429,
        headers,
        body: JSON.stringify({ error: 'Too many orders placed recently. Please wait 15 minutes before ordering again.' })
      };
    }

    // 4. Fetch real prices & split from the database (NEVER trust browser prices)
    const productIds = [...new Set(items.map((i) => String(i.product_id)))];
    const { rows: dbProducts } = await db.query(
      `SELECT id, name, price, cod_amount, advance_upi, stock, sizes, colors
         FROM public.vastrylo_products
        WHERE id = ANY($1::uuid[]) AND is_active = true`,
      [productIds]
    );

    if (!dbProducts || dbProducts.length === 0) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'One or more products are no longer available.' }) };
    }

    let serverTotal = 0;
    let serverAdvanceUpi = 0;
    let serverCodRemaining = 0;
    const verifiedItems = [];

    for (const item of items) {
      const qty = parseInt(item.quantity, 10);
      const dbProd = dbProducts.find((p) => p.id === item.product_id);
      const sizeList = Array.isArray(dbProd?.sizes) ? dbProd.sizes : [];
      const size = sizeList.length ? String(item.size || '').toUpperCase() : '';
      if (sizeList.length && !sizeList.some((x) => x.size === size)) {
        return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please choose a valid size.' }) };
      }
      const colorList = Array.isArray(dbProd?.colors) ? dbProd.colors : [];
      const color = colorList.length ? String(item.color || '').trim() : '';
      if (colorList.length && !colorList.some((c) => c.name === color)) {
        return { statusCode: 400, headers, body: JSON.stringify({ error: 'Please choose a valid colour.' }) };
      }
      const available = sizeList.length
        ? Number((sizeList.find((x) => x.size === size) || {}).stock || 0)
        : Number(dbProd?.stock || 0);
      if (!dbProd || isNaN(qty) || qty < 1 || qty > 10 || qty > available) {
        return { statusCode: 400, headers, body: JSON.stringify({ error: 'Invalid quantity or item out of stock.' }) };
      }
      const adv = Number(dbProd.advance_upi || 0);
      const cod = Number(dbProd.cod_amount || dbProd.price);
      const unitTotal = adv + cod;

      serverTotal += unitTotal * qty;
      serverAdvanceUpi += adv * qty;
      serverCodRemaining += cod * qty;

      verifiedItems.push({
        product_id: dbProd.id,
        product_name: dbProd.name,
        size,
        color,
        quantity: qty,
        unit_price: unitTotal,
        unit_advance_upi: adv,
        unit_cod_amount: cod
      });
    }

    // 5. Require UTR if Advance UPI booking fee is required
    if (serverAdvanceUpi > 0 && !/^[A-Z0-9]{10,22}$/.test(utr)) {
      return {
        statusCode: 400,
        headers,
        body: JSON.stringify({ error: 'Please enter a valid 12-digit UPI UTR / Transaction Reference Number.' })
      };
    }

    // 6. Cryptographically random collision-resistant Order ID
    const orderId = 'SV-' + crypto.randomBytes(4).toString('hex').toUpperCase();
    const method = serverAdvanceUpi > 0 ? 'PARTIAL_COD' : 'COD';
    const initialStatus = serverAdvanceUpi > 0 ? 'PENDING_VERIFICATION' : 'ACCEPTED';

    // Persist order, items and stock changes in one PostgreSQL function call.
    // The function runs in a single transaction and rolls back if any product is short.
    const pOrder = {
      id: orderId,
      customer_name: name,
      phone,
      address,
      pincode,
      client_ip: clientIp,
      payment_method: method,
      payment_status: 'PENDING',
      total_amount: serverTotal,
      advance_upi_amount: serverAdvanceUpi,
      cod_remaining_amount: serverCodRemaining,
      upi_utr: serverAdvanceUpi > 0 ? utr : null,
      order_status: initialStatus
    };
    const pItems = verifiedItems.map((i) => ({ ...i, order_id: orderId }));

    try {
      const { rows } = await db.query(
        'SELECT public.vastrylo_create_order_atomic($1::jsonb, $2::jsonb) AS ok',
        [JSON.stringify(pOrder), JSON.stringify(pItems)]
      );
      if (rows[0]?.ok !== true) throw new Error('Atomic order transaction did not confirm success.');
    } catch (atomicError) {
      if (atomicError.code === '23505') {
        return { statusCode: 409, headers, body: JSON.stringify({ error: 'This UPI UTR number has already been used for another order.' }) };
      }
      if (String(atomicError.message || '').includes('INSUFFICIENT_STOCK')) {
        return { statusCode: 409, headers, body: JSON.stringify({ error: 'One or more products just went out of stock. Refresh your cart and try again.' }) };
      }
      throw atomicError;
    }

    return {
      statusCode: 200,
      headers,
      body: JSON.stringify({
        success: true,
        orderId,
        totalAmount: serverTotal,
        advanceUpiAmount: serverAdvanceUpi,
        codRemainingAmount: serverCodRemaining,
        orderStatus: initialStatus,
        message: serverAdvanceUpi > 0
          ? 'Order submitted! We are verifying your UPI booking payment.'
          : 'Your order is accepted!'
      })
    };
  } catch (err) {
    console.error('Order Processing Error:', err);
    return { statusCode: 500, headers, body: JSON.stringify({ error: 'Unable to process order right now. Please try again.' }) };
  } finally {
    try { await db.end(); } catch (e) { /* connection may not have opened */ }
  }
};
