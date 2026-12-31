// LuxForge fork (LUXFORGE.md, L0010): the sign-in journey through a LOCAL Gateway, synthetic data only.
// Create an account, confirm the email, sign in (second step by emailed code), Securo opens with a
// Personal workspace, Sign-in and security opens Foundations Settings, sign out, reset the password,
// sign in again as the same Securo user. Reads emailed links from the local realm's email_outbox,
// so never point it at a deployed database.
//   REALM_DB_URL=postgresql://... SECURO_DB_URL=postgresql://... BASE_URL=http://127.0.0.1:5199 node luxforge/sign-in-browser-check.cjs
const { chromium } = require('playwright');
const { execSync } = require('child_process');
const BASE = process.env.BASE_URL || 'http://127.0.0.1:5199';
const REALM_DB = process.env.REALM_DB_URL; // the local Gateway's realm database, to read the emailed links
const SECURO_DB = process.env.SECURO_DB_URL; // the local Securo database
const SHOTS = process.env.SHOTS_DIR || '.';
if (!REALM_DB || !SECURO_DB) { console.error('Set REALM_DB_URL and SECURO_DB_URL (postgresql://...)'); process.exit(2); }
const EMAIL = process.env.E2E_EMAIL || `sam.${Date.now()}@example.com`;
const sql = (q) => execSync(`psql '${REALM_DB}' -Atc "${q}"`).toString().trim();
const lastLink = (kind) => { const body = sql(`select body from email_outbox where to_address='${EMAIL}' ${kind ? `and kind='${kind}'` : ''} order by created_at desc limit 1`); const m = body.match(/https?:\/\/\S+/); return { body, link: m && m[0] }; };
const step = async (p, name) => { await p.waitForTimeout(1500); await p.screenshot({ path: `${SHOTS}/${name}.png` }); console.log(`--- ${name}: ${p.url()}\n${(await p.locator('body').innerText()).slice(0, 400)}`); };
(async () => {
  const stage = process.argv[2] || 'register';
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1280, height: 860 } }); const p = await ctx.newPage();
  const errs = []; p.on('console', m => { if (m.type() === 'error') errs.push(m.text()) });
  await p.goto(BASE + '/'); await p.waitForTimeout(2000);
  await p.getByRole('button', { name: 'Create an account' }).click();
  await p.waitForTimeout(800);
  const inputs = p.locator('input');
  await inputs.nth(0).fill('Sam Example');
  await inputs.nth(1).fill(EMAIL);
  await inputs.nth(2).fill('first-password-123');
  await inputs.nth(3).fill('first-password-123');
  await p.getByRole('button', { name: 'Create account' }).click();
  await step(p, '03-after-register');
  const verify = lastLink();
  console.log('mail kind/link:', sql(`select kind from email_outbox where to_address='${EMAIL}' order by created_at desc limit 1`), verify.link);
  await p.goto(verify.link);
  await step(p, '04-verify-landing');
  for (const name of ['Confirm my email address']) {
    const btn = p.getByRole('button', { name });
    if (await btn.count()) { await btn.first().click(); break; }
  }
  await p.waitForTimeout(3000);
  await step(p, '05-after-confirm');
  if (await p.getByLabel(/username or email/i).count()) {
    await p.getByLabel(/username or email/i).fill(EMAIL);
    await p.getByLabel(/^password$/i).fill('first-password-123');
    await p.getByRole('button', { name: 'Sign in', exact: true }).click();
  }
  await p.waitForTimeout(2500);
  if (await p.getByRole('button', { name: 'Email me a code' }).count()) {
    await step(p, '06a-second-step');
    await p.getByRole('button', { name: 'Email me a code' }).click();
    await p.waitForTimeout(2000);
    const code = (lastLink().body.match(/\b(\d{6})\b/) || [])[1];
    console.log('code found:', !!code);
    await p.locator('input').first().fill(code);
    const go = p.getByRole('button', { name: /verify|continue|sign in/i });
    try { await go.first().click({ timeout: 2000 }); } catch {}
  }
  await p.waitForTimeout(6000);
  await step(p, '06-securo-signed-in');
  console.log('securo users:', execSync(`psql '${SECURO_DB}' -Atc "select u.email, w.name from users u join workspace_members m on m.user_id=u.id join workspaces w on w.id=m.workspace_id"`).toString());
  // Securo's own pages are replaced
  await p.goto(BASE + '/login'); await p.waitForTimeout(2000); console.log('/login ->', p.url());
  await p.goto(BASE + '/register'); await p.waitForTimeout(2000); console.log('/register ->', p.url());
  // Sign-in and security in the account menu
  await p.goto(BASE + '/'); await p.waitForTimeout(4000);
  const menu = p.getByRole('button', { name: /user menu|account|workspace/i });
  console.log('menu buttons:', await menu.count());
  await p.goto(BASE + '/account/settings'); await p.waitForTimeout(3000);
  { const sk = p.getByRole('button', { name: 'Skip tour' }); if (await sk.count()) { await sk.click(); await p.waitForTimeout(500); } }
  await step(p, '07-account-settings');
  // Sign out
  await p.goto(BASE + '/'); await p.waitForTimeout(3000);
  const skip = p.getByRole('button', { name: 'Skip tour' }); if (await skip.count()) await skip.click();
  await p.locator('button:has-text("Personal")').last().click(); await p.waitForTimeout(800);
  await step(p, '07b-account-menu');
  await p.getByRole('menuitem', { name: /sign out|log ?out/i }).click();
  await p.waitForTimeout(3000); await step(p, '08-signed-out');
  // Forgotten password
  await p.getByRole('button', { name: 'Log in' }).click(); await p.waitForTimeout(800);
  await p.getByRole('button', { name: /forgotten your password/i }).click(); await p.waitForTimeout(800);
  await step(p, '09-forgot');
  await p.locator('input[type=email], input').first().fill(EMAIL);
  await p.getByRole('button', { name: /send|email|reset/i }).first().click();
  await step(p, '10-forgot-sent');
  const reset = lastLink();
  console.log('reset kind:', sql(`select kind from email_outbox where to_address='${EMAIL}' order by created_at desc limit 1`));
  await p.goto(reset.link); await step(p, '11-reset-form');
  const pw = p.locator('input[type=password]');
  for (let i = 0; i < await pw.count(); i++) await pw.nth(i).fill('second-password-456');
  await p.getByRole('button', { name: /set|save|change|reset/i }).first().click();
  await step(p, '12-after-reset');
  // Sign in again with the new password: the same Securo user opens
  await p.goto(BASE + '/'); await p.waitForTimeout(1500);
  await p.getByRole('button', { name: 'Log in' }).click(); await p.waitForTimeout(800);
  await p.getByLabel(/username or email/i).fill(EMAIL);
  await p.getByLabel(/^password$/i).fill('second-password-456');
  await p.getByRole('button', { name: 'Sign in', exact: true }).click(); await p.waitForTimeout(2500);
  if (await p.getByRole('button', { name: 'Email me a code' }).count()) {
    await p.getByRole('button', { name: 'Email me a code' }).click(); await p.waitForTimeout(2000);
    await p.locator('input').first().fill((lastLink().body.match(/\b(\d{6})\b/) || [])[1]);
  }
  await p.waitForTimeout(6000);
  await step(p, '13-signed-in-again');
  console.log('users with this email:', execSync(`psql '${SECURO_DB}' -Atc "select count(*) from users where email='${EMAIL}'"`).toString().trim(),
    'links:', execSync(`psql '${SECURO_DB}' -Atc "select count(*) from lf_account_links l join users u on u.id=l.user_id where u.email='${EMAIL}'"`).toString().trim());
  await b.close(); console.log('errors', errs);
})();
