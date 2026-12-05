// carpik.eu vormilt: käivitab GitHubis töövoo email-daily sisendiga demo=<aadress>.
// Töövoog saadab ühe korra tasuta demokirja (5 autot) ja jätab meelde, et sellele aadressile on juba saadetud.
// Vajab Verceli keskkonnamuutujat GH_DISPATCH_TOKEN (GitHubi token, õigus: Actions read/write repos CarPik).
const REPO = 'jlaumets-bot/CarPik';
const WORKFLOW = 'email.yml';

module.exports = async (req, res) => {
  if (req.method !== 'POST') return res.status(405).json({ ok: false });
  let body = req.body;
  if (typeof body === 'string') { try { body = JSON.parse(body); } catch { body = {}; } }
  const email = String((body && body.email) || '').trim();
  if (body && body.botcheck) return res.status(200).json({ ok: true });
  if (email.length > 200 || !/^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/.test(email)) {
    return res.status(400).json({ ok: false, error: 'email' });
  }
  const token = process.env.GH_DISPATCH_TOKEN;
  if (!token) return res.status(503).json({ ok: false, error: 'not configured' });
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'carpik-demo',
    },
    body: JSON.stringify({ ref: 'main', inputs: { demo: email } }),
  });
  if (!r.ok) {
    let msg = '';
    try { msg = String((await r.json()).message || '').slice(0, 120); } catch {}
    console.error('GitHub dispatch failed', r.status, msg);
    return res.status(502).json({ ok: false, github: r.status, message: msg });
  }
  return res.status(200).json({ ok: true });
};
