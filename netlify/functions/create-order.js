const crypto = require('crypto');
const { createClient } = require('@supabase/supabase-js');

const supabaseUrl = process.env.SUPABASE_URL;
const supabaseServiceKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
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

  if (!supabaseUrl || !supabaseServiceKey) {
    return {
      statusCode: 500,
      headers,
      body: JSON.stringify({ error: 'Server environment variables not configured in Netlify.' })
    };
  }

  const supabase = createClient(supabaseUrl, supabaseServiceKey);

  try {
    const body = JSON.parse(event.body || '{}');
    const { items, customer, upiUtr, honeypot, turnstileToken } = body;

    // 1. Honeypot Bot Trap (real users never fill this hidden field)
    if (honeypot && String(honeypot).trim().length > 0) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'Request rejected.' }) };
    }

    // 2. Optional Cloudflare Turnstile Verification (active if TURNSTILE_SECRET_KEY is set in Netlify)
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

    // 3. Server-Side Rate Limiting (Max 3 orders per IP or Phone within 15 minutes)
    const fifteenMinsAgo = new Date(Date.now() - 15 * 60 * 1000).toISOString();
    const { count: phoneCount, error: phoneRateError } = await supabase
      .from('orders')
      .select('id', { count: 'exact', head: true })
      .gte('created_at', fifteenMinsAgo)
      .eq('phone', phone);
    if (phoneRateError) throw phoneRateError;

    let ipCount = 0;
    if (clientIp) {
      const { count, error: ipRateError } = await supabase
        .from('orders')
        .select('id', { count: 'exact', head: true })
        .gte('created_at', fifteenMinsAgo)
        .eq('client_ip', clientIp);
      if (ipRateError) throw ipRateError;
      ipCount = count || 0;
    }

    if ((phoneCount || 0) >= 3 || ipCount >= 3) {
      return {
        statusCode: 429,
        headers,
        body: JSON.stringify({ error: 'Too many orders placed recently. Please wait 15 minutes before ordering again.' })
      };
    }

    // 4. Fetch real prices & split from Supabase (NEVER trust browser prices)
    const productIds = items.map((i) => i.product_id);
    const { data: dbProducts, error: prodError } = await supabase
      .from('products')
      .select('id, name, price, cod_amount, advance_upi, stock')
      .in('id', productIds)
      .eq('is_active', true);

    if (prodError || !dbProducts || dbProducts.length === 0) {
      return { statusCode: 400, headers, body: JSON.stringify({ error: 'One or more products are no longer available.' }) };
    }

    let serverTotal = 0;
    let serverAdvanceUpi = 0;
    let serverCodRemaining = 0;
    const verifiedItems = [];

    for (const item of items) {
      const qty = parseInt(item.quantity, 10);
      const dbProd = dbProducts.find((p) => p.id === item.product_id);
      if (!dbProd || isNaN(qty) || qty < 1 || qty > 10 || qty > dbProd.stock) {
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
        quantity: qty,
        unit_price: unitTotal,
        unit_advance_upi: adv,
        unit_cod_amount: cod
      });
    }

    // 5. Require 12-digit UTR if Advance UPI booking fee is required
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

    // Persist order, items and stock changes in one PostgreSQL transaction.
    // The database RPC rolls back every change if any product is unavailable.
    const { data: atomicResult, error: atomicError } = await supabase.rpc('create_order_atomic', {
      p_order: {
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
      },
      p_items: verifiedItems.map((i) => ({ ...i, order_id: orderId }))
    });

    if (atomicError) {
      if (atomicError.code === '23505') {
        return { statusCode: 409, headers, body: JSON.stringify({ error: 'This UPI UTR number has already been used for another order.' }) };
      }
      if (String(atomicError.message || '').includes('INSUFFICIENT_STOCK')) {
        return { statusCode: 409, headers, body: JSON.stringify({ error: 'One or more products just went out of stock. Refresh your cart and try again.' }) };
      }
      throw atomicError;
    }
    if (atomicResult !== true) throw new Error('Atomic order transaction did not confirm success.');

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
  }
};
