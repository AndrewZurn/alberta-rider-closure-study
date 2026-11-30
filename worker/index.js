const COOKIE_NAME = "site_auth";
const SESSION_TTL_SECONDS = 60 * 60 * 24 * 7; // 7 days
const LOGIN_PATH = "/__auth/login";
const LOGOUT_PATH = "/__auth/logout";

const encoder = new TextEncoder();

/**
 * Constant-time string comparison via SHA-256 + timingSafeEqual
 * so differing lengths do not leak timing information.
 */
async function timingSafeStringEqual(provided, expected) {
  const [providedHash, expectedHash] = await Promise.all([
    crypto.subtle.digest("SHA-256", encoder.encode(provided)),
    crypto.subtle.digest("SHA-256", encoder.encode(expected)),
  ]);
  return crypto.subtle.timingSafeEqual(providedHash, expectedHash);
}

/**
 * Derive an HMAC-SHA256 signing key from SESSION_SECRET if configured,
 * otherwise from SITE_PASSWORD so rotating the password invalidates active sessions.
 */
async function deriveSigningKey(env) {
  const hasSessionSecret =
    typeof env.SESSION_SECRET === "string" && env.SESSION_SECRET.trim().length > 0;
  const material = hasSessionSecret
    ? `alberta-rider-session-v1:${env.SESSION_SECRET}`
    : `alberta-rider-session-v1:${env.SITE_PASSWORD}`;
  const keyBytes = await crypto.subtle.digest("SHA-256", encoder.encode(material));
  return crypto.subtle.importKey(
    "raw",
    keyBytes,
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

function toHex(buffer) {
  return Array.from(new Uint8Array(buffer))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function hexToBytes(hex) {
  if (typeof hex !== "string" || !/^[0-9a-f]{64}$/i.test(hex)) {
    return null;
  }
  const bytes = new Uint8Array(32);
  for (let i = 0; i < 32; i++) {
    bytes[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

async function createSessionToken(env, ttlSeconds = SESSION_TTL_SECONDS) {
  const exp = Math.floor(Date.now() / 1000) + ttlSeconds;
  const payload = `${exp}.${crypto.randomUUID()}`;
  const key = await deriveSigningKey(env);
  const sig = await crypto.subtle.sign("HMAC", key, encoder.encode(payload));
  return `${payload}.${toHex(sig)}`;
}

async function verifySessionToken(token, env) {
  if (typeof token !== "string" || token.length === 0) {
    return false;
  }
  const parts = token.split(".");
  if (parts.length !== 3) {
    return false;
  }
  const [expStr, nonce, sigHex] = parts;
  if (!/^\d+$/.test(expStr) || !nonce) {
    return false;
  }
  const exp = Number(expStr);
  if (!Number.isSafeInteger(exp) || exp <= Math.floor(Date.now() / 1000)) {
    return false;
  }
  const providedSig = hexToBytes(sigHex);
  if (!providedSig) {
    return false;
  }
  const key = await deriveSigningKey(env);
  const expectedSig = await crypto.subtle.sign(
    "HMAC",
    key,
    encoder.encode(`${expStr}.${nonce}`),
  );
  return crypto.subtle.timingSafeEqual(expectedSig, providedSig);
}

function getCookie(request, name) {
  const header = request.headers.get("Cookie");
  if (!header) {
    return null;
  }
  for (const part of header.split(";")) {
    const idx = part.indexOf("=");
    if (idx === -1) {
      continue;
    }
    const key = part.slice(0, idx).trim();
    if (key !== name) {
      continue;
    }
    const rawVal = part.slice(idx + 1).trim();
    try {
      return decodeURIComponent(rawVal);
    } catch {
      return null;
    }
  }
  return null;
}

function buildCookie(name, value, { secure, maxAge }) {
  const parts = [
    `${name}=${encodeURIComponent(value)}`,
    "HttpOnly",
    "SameSite=Lax",
    "Path=/",
    `Max-Age=${maxAge}`,
  ];
  if (secure) {
    parts.push("Secure");
  }
  return parts.join("; ");
}

function sanitizeNext(raw) {
  if (typeof raw !== "string" || raw.length === 0) {
    return "/";
  }
  if (
    !raw.startsWith("/") ||
    raw.startsWith("//") ||
    raw.startsWith("/\\") ||
    raw.includes("\\") ||
    /[\r\n\0]/.test(raw) ||
    raw.startsWith("/__auth")
  ) {
    return "/";
  }
  return raw;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function securityHeaders(extra = {}) {
  return {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy":
      "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
    ...extra,
  };
}

function renderLoginHtml({ next, error }) {
  const safeNext = escapeHtml(next);
  const errorBlock = error
    ? `<p class="error" role="alert">${escapeHtml(error)}</p>`
    : "";

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex, nofollow" />
  <title>Sign In · TTSD K–5 Audit</title>
  <style>
    :root {
      --bg: #f8f9fa;
      --card: #ffffff;
      --ink: #202124;
      --muted: #5f6368;
      --border: #dadce0;
      --blue: #1a73e8;
      --blue-hover: #1557b0;
      --red: #c5221f;
      --red-tint: #fce8e6;
      --red-border: #f28b82;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #0f172a;
        --card: #131c31;
        --ink: #f1f5f9;
        --muted: #94a3b8;
        --border: #334155;
        --blue: #3b82f6;
        --blue-hover: #2563eb;
        --red: #fca5a5;
        --red-tint: #3b171b;
        --red-border: #7f1d1d;
      }
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      padding: 20px;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      line-height: 1.5;
    }
    .card {
      width: 100%;
      max-width: 400px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 28px;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 18px;
    }
    .mark {
      display: inline-grid;
      place-items: center;
      width: 34px;
      height: 34px;
      border-radius: 8px;
      background: var(--blue);
      color: #ffffff;
      font-weight: 800;
      font-size: 13px;
      letter-spacing: 0.04em;
    }
    .brand-title { font-weight: 700; font-size: 15px; }
    .brand-sub { display: block; font-size: 12px; color: var(--muted); font-weight: 400; }
    h1 { margin: 0 0 6px; font-size: 20px; }
    .desc { margin: 0 0 18px; font-size: 14px; color: var(--muted); }
    .error {
      margin: 0 0 14px;
      padding: 10px 12px;
      border-radius: 6px;
      background: var(--red-tint);
      border: 1px solid var(--red-border);
      color: var(--red);
      font-size: 13px;
      font-weight: 500;
    }
    label {
      display: block;
      margin-bottom: 6px;
      font-size: 13px;
      font-weight: 600;
    }
    input[type="password"] {
      width: 100%;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: transparent;
      color: var(--ink);
      font-size: 15px;
      margin-bottom: 14px;
    }
    input[type="password"]:focus {
      outline: 2px solid var(--blue);
      outline-offset: 1px;
      border-color: var(--blue);
    }
    button {
      width: 100%;
      padding: 10px 16px;
      border: 0;
      border-radius: 6px;
      background: var(--blue);
      color: #ffffff;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: var(--blue-hover); }
  </style>
</head>
<body>
  <main class="card">
    <div class="brand">
      <span class="mark">AR</span>
      <span class="brand-title">TTSD K–5 Audit<span class="brand-sub">Protected Preview</span></span>
    </div>
    <h1>Enter Site Password</h1>
    <p class="desc">This site is password-protected. Enter the shared password to continue.</p>
    ${errorBlock}
    <form method="post" action="${LOGIN_PATH}">
      <input type="hidden" name="next" value="${safeNext}" />
      <label for="password">Password</label>
      <input id="password" name="password" type="password" autocomplete="current-password" required autofocus />
      <button type="submit">Unlock Site</button>
    </form>
  </main>
</body>
</html>
`;
}

function isHtmlNavigation(request, pathname) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return false;
  }
  const accept = request.headers.get("Accept") || "";
  const lastSegment = pathname.split("/").pop() || "";
  return (
    accept.includes("text/html") ||
    pathname === "/" ||
    pathname.endsWith(".html") ||
    !lastSegment.includes(".")
  );
}

export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);
      const { pathname } = url;

      if (typeof env.SITE_PASSWORD !== "string" || env.SITE_PASSWORD.trim().length === 0) {
        console.error(
          JSON.stringify({
            event: "auth_misconfigured",
            reason: "SITE_PASSWORD is not set",
            path: pathname,
          }),
        );
        return new Response("Site password is not configured.", {
          status: 503,
          headers: {
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "no-store",
          },
        });
      }

      const secureCookie = url.protocol === "https:";
      const sessionCookie = getCookie(request, COOKIE_NAME);
      const isAuthenticated = await verifySessionToken(sessionCookie, env);

      if (pathname === LOGOUT_PATH && (request.method === "GET" || request.method === "POST")) {
        return new Response(null, {
          status: 303,
          headers: {
            Location: LOGIN_PATH,
            "Set-Cookie": buildCookie(COOKIE_NAME, "", { secure: secureCookie, maxAge: 0 }),
            "Cache-Control": "no-store",
          },
        });
      }

      if (pathname === LOGIN_PATH) {
        if (request.method === "GET" || request.method === "HEAD") {
          const nextPath = sanitizeNext(url.searchParams.get("next"));
          if (isAuthenticated) {
            return new Response(null, {
              status: 302,
              headers: {
                Location: nextPath,
                "Cache-Control": "no-store",
              },
            });
          }
          const html = renderLoginHtml({ next: nextPath, error: null });
          return new Response(request.method === "HEAD" ? null : html, {
            status: 200,
            headers: securityHeaders({ "Content-Type": "text/html; charset=utf-8" }),
          });
        }

        if (request.method === "POST") {
          let formData;
          try {
            formData = await request.formData();
          } catch {
            return new Response("Invalid form submission.", {
              status: 400,
              headers: securityHeaders({ "Content-Type": "text/plain; charset=utf-8" }),
            });
          }
          const provided = formData.get("password");
          const password = typeof provided === "string" ? provided : "";
          const nextPath = sanitizeNext(formData.get("next"));

          const valid = await timingSafeStringEqual(password, env.SITE_PASSWORD);
          if (!valid) {
            console.log(JSON.stringify({ event: "auth_failed", path: pathname }));
            const html = renderLoginHtml({
              next: nextPath,
              error: "Incorrect password. Please try again.",
            });
            return new Response(html, {
              status: 401,
              headers: securityHeaders({ "Content-Type": "text/html; charset=utf-8" }),
            });
          }

          const token = await createSessionToken(env);
          console.log(JSON.stringify({ event: "auth_success", redirect: nextPath }));
          return new Response(null, {
            status: 303,
            headers: {
              Location: nextPath,
              "Set-Cookie": buildCookie(COOKIE_NAME, token, {
                secure: secureCookie,
                maxAge: SESSION_TTL_SECONDS,
              }),
              "Cache-Control": "no-store",
            },
          });
        }

        return new Response("Method Not Allowed", {
          status: 405,
          headers: { Allow: "GET, HEAD, POST", "Cache-Control": "no-store" },
        });
      }

      if (!isAuthenticated) {
        if (isHtmlNavigation(request, pathname)) {
          const nextParam = encodeURIComponent(pathname + url.search);
          return new Response(null, {
            status: 302,
            headers: {
              Location: `${LOGIN_PATH}?next=${nextParam}`,
              "Cache-Control": "no-store",
            },
          });
        }
        return new Response("Unauthorized", {
          status: 401,
          headers: {
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex, nofollow",
          },
        });
      }

      const assetRes = await env.ASSETS.fetch(request);
      const headers = new Headers(assetRes.headers);
      headers.set("Cache-Control", "private, max-age=0, must-revalidate");
      return new Response(assetRes.body, {
        status: assetRes.status,
        statusText: assetRes.statusText,
        headers,
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      console.error(
        JSON.stringify({
          event: "unhandled_error",
          error: message,
          path: new URL(request.url).pathname,
        }),
      );
      return new Response("Internal Server Error", {
        status: 500,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "Cache-Control": "no-store",
        },
      });
    }
  },
};
