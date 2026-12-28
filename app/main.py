"""FastHTML app shell for Neo Admin."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fasthtml.common import Beforeware, FastHTML, Link, Redirect, Script, serve
from starlette.responses import FileResponse, Response
from faststrap import add_bootstrap, add_pwa, mount_assets

try:
    from .config import settings
    from .routes import setup_routes
    from .theme import NEO_ADMIN_THEME, setup_theme_defaults
except ImportError:
    from config import settings
    from routes import setup_routes
    from theme import NEO_ADMIN_THEME, setup_theme_defaults

BASE_DIR = Path(__file__).resolve().parent.parent


import time as _session_time
import secrets as _secrets
from app.security import csrf_token_context


def _require_admin_login(req, session):
    # Expire stale sessions automatically (8-hour rolling TTL)
    expires_at = session.get("expires_at", 0)
    if expires_at and _session_time.time() > expires_at:
        session.clear()
    if session.get("admin_authenticated"):
        return None
    next_path = req.url.path
    if req.url.query:
        next_path = f"{next_path}?{req.url.query}"
    return Redirect(f"/login?next_path={quote(next_path, safe='/?=&')}")


JS_VERSION = "20261212a"

_ADMIN_SERVICE_WORKER = f'''const CACHE_NAME = "neo-admin-static-v8";
const OFFLINE_URL = "/offline";
const STATIC_URLS = [
  "/assets/css/custom.css",
  "/assets/js/modules/utilities.js?v={JS_VERSION}",
  "/assets/js/modules/line_items.js?v={JS_VERSION}",
  "/assets/js/modules/ai_draft.js?v={JS_VERSION}",
  "/assets/js/modules/cv_editor.js?v={JS_VERSION}",
  "/assets/js/modules/deal_sections.js?v={JS_VERSION}",
  "/assets/js/modules/toasts.js?v={JS_VERSION}",
  "/assets/js/admin.js?v={JS_VERSION}",
  "/assets/logo-mo.svg",
  "/assets/icon-192.png",
  "/assets/icon-512.png",
  "/assets/og-share-card.png",
  OFFLINE_URL,
];

self.addEventListener("install", event => {{
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(STATIC_URLS)));
  self.skipWaiting();
}});

self.addEventListener("activate", event => {{
  event.waitUntil(caches.keys().then(names => Promise.all(
    names.filter(name => name.startsWith("neo-admin-static-") && name !== CACHE_NAME)
      .map(name => caches.delete(name))
  )).then(() => self.clients.claim()));
}});

self.addEventListener("fetch", event => {{
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  const url = new URL(request.url);
  if (url.pathname.startsWith("/assets/")) {{
    event.respondWith(caches.open(CACHE_NAME).then(async cache => {{
      const cached = await cache.match(request);
      const update = fetch(request).then(response => {{
        if (response.ok) cache.put(request, response.clone());
        return response;
      }}).catch(() => null);
      if (cached) {{ update.catch(() => null); return cached; }}
      return (await update) || new Response("Offline", {{ status: 503 }});
    }}));
    return;
  }}
  if (request.mode === "navigate") {{
    event.respondWith(fetch(request).catch(async () =>
      (await caches.match(OFFLINE_URL)) || new Response("Offline", {{ status: 503 }})
    ));
  }}
}});
'''

_ADMIN_SW_REGISTRATION = Script('''
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js", { scope: "/" }));
}
''')

app = FastHTML(secret_key=settings.secret_key, session_cookie=settings.session_cookie)
app.before.append(
    Beforeware(
        _require_admin_login,
        skip=[
            r"/login",
            r"/logout",
            r"/assets/.*",
            r"/favicon.ico",
            r"/manifest\.json",
            r"/sw\.js",
            r"/offline",
            r"/documents/.*",
            r"/project-feedback/.*",
            r"/discovery/(?!admin(?:/|$)).*",
            r"/resource/.*",
        ],
    )
)


async def _guard_admin_mutation_origin(req, session):
    """Set a session-bound CSRF token and reject cross-origin admin writes."""
    csrf_token = session.get("_csrf_token")
    if not csrf_token:
        csrf_token = _secrets.token_urlsafe(32)
        session["_csrf_token"] = csrf_token
    csrf_token_context.set(csrf_token)
    is_admin_write = req.method in {"POST", "PUT", "PATCH", "DELETE"} and session.get("admin_authenticated")
    if not is_admin_write:
        return None
    discovery_admin_path = req.url.path == "/discovery/admin" or req.url.path.startswith("/discovery/admin/")
    if req.url.path in {"/login"} or req.url.path.startswith(("/documents/", "/project-feedback/")) or (
        req.url.path.startswith("/discovery/") and not discovery_admin_path
    ):
        return None
    provided = req.headers.get("x-csrf-token", "")
    if not provided:
        try:
            form = await req.form()
            provided = str(form.get("_csrf", ""))
        except Exception:
            provided = ""
    if not provided or not secrets_compare(provided, csrf_token):
        from starlette.responses import PlainTextResponse
        return PlainTextResponse("Invalid or missing CSRF token.", status_code=403)
    origin = req.headers.get("origin")
    referer = req.headers.get("referer")
    source = origin or referer
    if source:
        from urllib.parse import urlsplit
        parsed = urlsplit(source)
        if parsed.netloc.lower() != req.headers.get("host", "").lower():
            from starlette.responses import PlainTextResponse
            return PlainTextResponse("Cross-origin admin request rejected.", status_code=403)
    elif req.headers.get("sec-fetch-site", "").lower() == "cross-site":
        from starlette.responses import PlainTextResponse
        return PlainTextResponse("Cross-origin admin request rejected.", status_code=403)
    return None


def secrets_compare(left: str, right: str) -> bool:
    import hmac
    return hmac.compare_digest(left, right)


app.before.append(Beforeware(_guard_admin_mutation_origin, skip=[r"/login", r"/documents/.*", r"/project-feedback/.*"]))

@app.get("/favicon.ico")
def admin_favicon():
    return FileResponse(BASE_DIR / "assets" / "favicon.ico", media_type="image/x-icon")


@app.get("/sw.js")
def admin_service_worker():
    return Response(_ADMIN_SERVICE_WORKER, media_type="application/javascript", headers={"Cache-Control": "no-cache"})

add_bootstrap(app, theme=NEO_ADMIN_THEME, mode="dark", use_cdn=settings.use_cdn)
add_pwa(
    app,
    name="Neo Admin",
    short_name="NeoAdmin",
    description="Installable publishing dashboard for portfolio content, inbox management, and settings control.",
    theme_color="#091321",
    background_color="#091321",
    icon_path="/assets/icon-512.png",
    service_worker=False,
    cache_name="neo-admin-shell",
    cache_version="v5",
    pre_cache_urls=[
        "/assets/css/custom.css",
        f"/assets/js/modules/utilities.js?v={JS_VERSION}",
        f"/assets/js/modules/line_items.js?v={JS_VERSION}",
        f"/assets/js/modules/ai_draft.js?v={JS_VERSION}",
        f"/assets/js/modules/cv_editor.js?v={JS_VERSION}",
        f"/assets/js/modules/deal_sections.js?v={JS_VERSION}",
        f"/assets/js/modules/toasts.js?v={JS_VERSION}",
        f"/assets/js/admin.js?v={JS_VERSION}",
        "/assets/logo-mo.svg",
        "/assets/icon-192.png",
        "/assets/icon-512.png",
        "/assets/og-share-card.png",
    ],
)
app.hdrs = list(app.hdrs) + [_ADMIN_SW_REGISTRATION]
setup_theme_defaults()

if not settings.use_cdn:
    mount_assets(app, str(BASE_DIR / "assets"), url_path="/assets")

app.hdrs = app.hdrs + [
    Link(rel="icon", type="image/svg+xml", href="/assets/logo-mo.svg"),
    Link(rel="icon", type="image/x-icon", href="/assets/favicon.ico"),
    Link(rel="apple-touch-icon", href="/assets/icon-192.png"),
    Link(rel="preconnect", href="https://fonts.googleapis.com"),
    Link(rel="preconnect", href="https://fonts.gstatic.com", crossorigin="anonymous"),
    Link(
        rel="stylesheet",
        href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@300;400;500;600&display=swap",
    ),
    Link(rel="stylesheet", href="/assets/css/custom.css?v=20261212a"),
    # JS modules — loaded in dependency order before the orchestrator
    Script(src=f"/assets/js/modules/utilities.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/modules/line_items.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/modules/ai_draft.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/modules/cv_editor.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/modules/deal_sections.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/modules/toasts.js?v={JS_VERSION}", defer=True),
    Script(src=f"/assets/js/admin.js?v={JS_VERSION}", defer=True),
]

setup_routes(app)

# ── Schema-driven CRUD routes (Blog, Submissions, Bookings) ──────────────
from app.routes.resource import register_resource_routes
register_resource_routes(app)

if __name__ == "__main__":
    serve(port=settings.port)
