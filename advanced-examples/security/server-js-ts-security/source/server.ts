import * as child_process from "node:child_process";
import https from "node:https";
import express from "express";
import cors from "cors";
import jwt from "jsonwebtoken";

const app = express();

// Vulnerable: wildcard CORS origin
app.use(cors({ origin: "*" }));

// Vulnerable: TLS certificate verification disabled
const insecureAgent = new https.Agent({ rejectUnauthorized: false });

// Safe: TLS verification enabled (nonmatching)
const safeAgent = new https.Agent({ rejectUnauthorized: true });

app.post("/login", (req, res) => {
  // Vulnerable: unverified JWT decode
  const claims = jwt.decode(req.body.token);

  // Safe: verified JWT (nonmatching)
  const verified = jwt.verify(req.body.refreshToken, process.env.JWT_SECRET ?? "");

  // Vulnerable: insecure cookie flags
  res.cookie("sid", String(claims), { httpOnly: false, secure: false });

  // Safe: hardened cookie flags (nonmatching)
  res.cookie("prefs", String(verified), { httpOnly: true, secure: true });
  res.json({ ok: true });
});

app.get("/users", async (req, res) => {
  const db = req.app.locals.db;
  const email = String(req.query.email ?? "");

  // Vulnerable: template-literal SQL injection
  const rows = await db.query(`SELECT id FROM users WHERE email = '${email}'`);

  // Safe: parameterized query and static template literal (nonmatching)
  const safeRows = await db.query("SELECT id FROM users WHERE email = $1", [email]);
  const health = await db.query(`SELECT 1`);

  res.json({ rows, safeRows, health });
});

app.post("/calc", (req, res) => {
  // Vulnerable: dynamic code execution
  const a = eval(req.body.expr);
  const fn = new Function("x", `return ${req.body.body}`);
  res.json({ a, b: fn(1) });
});

app.post("/ping", (req, res) => {
  // Vulnerable: shell command execution
  child_process.exec(`ping -c 1 ${req.body.host}`, (_err, stdout) => {
    res.send(stdout);
  });
});

export { app, insecureAgent, safeAgent };
