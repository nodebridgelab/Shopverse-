const crypto = require('crypto');
const { Client } = require('pg');
const { S3Client, PutObjectCommand } = require('@aws-sdk/client-s3');
const { createRemoteJWKSet, jwtVerify } = require('jose');

// Only signed-in admins may upload. The token comes from Neon Auth and is verified against its JWKS.
const JWKS = createRemoteJWKSet(new URL(
  process.env.NEON_AUTH_JWKS_URL ||
  'https://ep-rough-fog-biempv4m.neonauth.c-5.ap-southeast-1.aws.neon.tech/neondb/auth/.well-known/jwks.json'
));
const ALLOWED = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp' };
const MAX_BYTES = 4 * 1024 * 1024;
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const reply = (statusCode, body) => ({
  statusCode,
  headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
  body: JSON.stringify(body)
});

exports.handler = async (event) => {
  if (event.httpMethod !== 'POST') return reply(405, { error: 'Method Not Allowed' });

  const authHeader = event.headers.authorization || event.headers.Authorization || '';
  const token = authHeader.startsWith('Bearer ') ? authHeader.slice(7) : '';
  if (!token) return reply(401, { error: 'Please sign in as admin.' });

  const contentType = String(event.headers['content-type'] || '').split(';')[0].trim().toLowerCase();
  const ext = ALLOWED[contentType];
  if (!ext) return reply(400, { error: 'Only JPG, PNG or WEBP photos are allowed.' });

  const buf = Buffer.from(event.body || '', event.isBase64Encoded ? 'base64' : 'utf8');
  if (!buf.length || buf.length > MAX_BYTES) return reply(400, { error: 'Each photo must be under 4 MB.' });

  let userId;
  try {
    const { payload } = await jwtVerify(token, JWKS);
    userId = payload.sub;
  } catch (e) {
    return reply(401, { error: 'Session expired. Please sign in again.' });
  }
  if (!UUID_RE.test(String(userId || ''))) return reply(403, { error: 'Admin access required.' });

  const db = new Client({ connectionString: process.env.NEON_DATABASE_URL, ssl: { rejectUnauthorized: true } });
  try {
    await db.connect();
    const { rows } = await db.query('SELECT role FROM public.vastrylo_profiles WHERE id = $1::uuid', [userId]);
    if (!rows[0] || rows[0].role !== 'admin') return reply(403, { error: 'Admin access required.' });
  } catch (e) {
    console.error('Admin check failed:', e);
    return reply(500, { error: 'Could not verify admin access.' });
  } finally {
    try { await db.end(); } catch (e) { /* ignore */ }
  }

  try {
    const s3 = new S3Client({
      region: process.env.NEON_S3_REGION || 'ap-southeast-1',
      endpoint: process.env.NEON_S3_ENDPOINT,
      forcePathStyle: true,
      credentials: {
        accessKeyId: process.env.NEON_S3_ACCESS_KEY,
        secretAccessKey: process.env.NEON_S3_SECRET_KEY
      }
    });
    const bucket = process.env.NEON_S3_BUCKET || 'vastrylo-products';
    const key = `products/${Date.now()}-${crypto.randomBytes(6).toString('hex')}.${ext}`;
    await s3.send(new PutObjectCommand({
      Bucket: bucket,
      Key: key,
      Body: buf,
      ContentType: contentType,
      CacheControl: 'public, max-age=31536000, immutable'
    }));
    const base = String(process.env.NEON_S3_ENDPOINT || '').replace(/\/$/, '');
    return reply(200, { url: `${base}/${bucket}/${key}` });
  } catch (e) {
    console.error('Upload failed:', e);
    return reply(500, { error: 'Upload failed. Please try again.' });
  }
};
