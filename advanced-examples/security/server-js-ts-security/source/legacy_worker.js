const child_process = require("node:child_process");
const https = require("node:https");
const cors = require("cors");
const jwt = require("jsonwebtoken");

// Vulnerable: wildcard CORS and disabled TLS verification in legacy worker
const legacyCors = cors({ origin: '*' });
const legacyTlsAgent = new https.Agent({ rejectUnauthorized: false });

function runLegacyJob(req, res) {
  // Vulnerable: dynamic code evaluation (eval + new Function) and command execution
  const result = eval(req.body.formula);
  const mapper = new Function("row", "return " + req.body.transform);
  child_process.exec("ls -la " + req.body.dir, (_err, stdout) => {
    res.send({ result, mapped: mapper(stdout) });
  });
}

async function purgeLegacyAuditLogs(db, req, res) {
  // Vulnerable: template-literal SQL injection in JS
  await db.query(`DELETE FROM audit_logs WHERE actor = '${req.body.actor}'`);
  // Vulnerable: insecure cookie flags in JS
  res.cookie("legacy_sid", req.body.token, { httpOnly: false, secure: false });
  res.json({ purged: true });
}

function readLegacyToken(token, secret) {
  // Vulnerable: unverified JWT decode in JS
  const unsafeClaims = jwt.decode(token);
  // Safe: verified JWT (nonmatching)
  const verifiedClaims = jwt.verify(token, secret);
  return { unsafeClaims, verifiedClaims };
}

module.exports = { legacyCors, legacyTlsAgent, runLegacyJob, purgeLegacyAuditLogs, readLegacyToken };
