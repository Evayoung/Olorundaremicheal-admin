"""Shared layout helpers for the Neo Admin UI."""

from __future__ import annotations

import time as _time

from fasthtml.common import A, Aside, Button, Div, Footer, Li, Main, Meta, Nav, P, Small, Span, Ul
from faststrap import BottomNav, BottomNavItem, Container, Drawer, Icon, Modal, PageHeader, SidebarNavbar, SidebarNavItem, Spinner
from faststrap.components.feedback.confirm import ConfirmDialog
from faststrap.components.feedback.modern_toast import ModernToastStack, ToastPlacement

from app.config import settings
from app.infrastructure.settings_repository import get_site_profile
from app.security import csrf_token_context


NAV_REGISTRY = (
    {"label": "Overview", "href": "/", "icon": "grid", "group": "", "bottom": True},
    {"label": "Projects", "href": "/projects", "icon": "kanban", "group": "Content", "bottom": True},
    {"label": "Blog", "href": "/blog", "icon": "journal-richtext", "group": "Content", "bottom": False},
    {"label": "CV", "href": "/cv", "icon": "file-earmark-person", "group": "Content", "bottom": False},
    {"label": "Home Page", "href": "/website-content", "icon": "window-stack", "group": "Content", "bottom": False},
    {"label": "Services", "href": "/services", "icon": "briefcase-fill", "group": "Content", "bottom": False},
    {"label": "Pricing", "href": "/pricing", "icon": "tags", "group": "Content", "bottom": False},
    {"label": "Testimonials", "href": "/testimonials", "icon": "chat-quote", "group": "Content", "bottom": False},
    {"label": "Lead Hunter", "href": "/leads", "icon": "bullseye", "group": "Business", "bottom": False},
    {"label": "Job Applications", "href": "/applications", "icon": "envelope-paper", "group": "Business", "bottom": False},
    {"label": "Submissions", "href": "/submissions", "icon": "inbox", "group": "Business", "bottom": True},
    {"label": "Deals", "href": "/deals", "icon": "briefcase", "group": "Business", "bottom": True},
    {"label": "Project Feedback", "href": "/feedback", "icon": "star-half", "group": "Business", "bottom": False},
    {"label": "Client Discovery", "href": "/discovery", "icon": "clipboard2-check", "group": "Business", "bottom": False},
    {"label": "AI Assistant", "href": "/ai-assistant", "icon": "robot", "group": "Tools", "bottom": False},
    {"label": "Media", "href": "/media", "icon": "images", "group": "Tools", "bottom": False},
    {"label": "Settings", "href": "/settings", "icon": "sliders", "group": "Tools", "bottom": False},
)

NAV_ITEMS = tuple((item["label"], item["href"], item["icon"]) for item in NAV_REGISTRY)
NAV_GROUPS = tuple(
    {
        "label": group,
        "items": tuple((item["label"], item["href"], item["icon"]) for item in NAV_REGISTRY if item["group"] == group),
    }
    for group in ("Content", "Business", "Tools")
)
BOTTOM_NAV_ITEMS = tuple(
    (item["label"], item["href"], item["icon"]) for item in NAV_REGISTRY if item["bottom"]
)


# TTL-based cache for profile (replaces stale lru_cache)
_profile_cache: tuple = (None, 0.0)  # (profile, timestamp)
_PROFILE_TTL = 300  # 5 minutes


def brand_profile():
    """Return the site profile, cached for 5 minutes to avoid stale data."""
    global _profile_cache
    profile, ts = _profile_cache
    if profile is None or _time.time() - ts > _PROFILE_TTL:
        profile = get_site_profile()
        _profile_cache = (profile, _time.time())
    return profile


def brand_name(profile) -> str:
    site_name = (getattr(profile, "site_name", "") or "").strip()
    if site_name.endswith(" Portfolio"):
        site_name = site_name[:-10].strip()
    return site_name or settings.owner_name


def profile_name(profile) -> str:
    full_name = (getattr(profile, "full_name", "") or "").strip()
    return full_name or settings.owner_name


def sidebar_brand_title(profile) -> str:
    full_name = profile_name(profile)
    parts = [part for part in full_name.split() if part]
    if len(parts) >= 2:
        return parts[1]
    return parts[0] if parts else brand_name(profile)


def public_site_url(profile) -> str:
    site_url = (getattr(profile, "site_url", "") or "").strip()
    return site_url or "https://olorundaremicheal.vercel.app"


def _brand_initials(profile) -> tuple[str, str]:
    words = [part for part in brand_name(profile).replace("-", " ").split() if part]
    if not words:
        return ("N", "A")
    if len(words) == 1:
        token = words[0][:2].upper()
        return (token[:1], token[1:2] or token[:1])
    return (words[0][:1].upper(), words[1][:1].upper())


def admin_logo(profile=None) -> Span:
    profile = profile or brand_profile()
    first_letter, second_letter = _brand_initials(profile)
    return Span(
        Span(first_letter, cls="admin-logo-letter"),
        Span(second_letter, cls="admin-logo-letter admin-logo-letter-alt"),
        cls="admin-logo",
    )


def _nav_link(label: str, href: str, icon: str, current: str, *, compact: bool = False) -> A:
    base_cls = "admin-nav-link"
    if compact:
        base_cls = "admin-bottom-link"
    if href == current:
        base_cls += " active"
    return A(
        Icon(icon, cls="admin-nav-icon"),
        Span(label, cls="admin-nav-label"),
        href=href,
        cls=base_cls,
        aria_label=label,
    )


def _nav_item_label(label: str) -> Span:
    """Wrap nav label with a Faststrap Spinner for live HTMX loading states."""
    return Span(
        Span(label),
        Spinner(size="sm", cls="admin-nav-spinner ms-auto"),
        cls="d-flex align-items-center justify-content-between w-100 me-1",
    )


def _sidebar_nav_item(label: str, href: str, icon: str, current: str, *, prefix: str = "desk") -> SidebarNavItem:
    """Render a Faststrap SidebarNavItem with HTMX navigation and live loading spinner indicator."""
    nav_id = f"nav-link-{prefix}-{label.lower().replace(' ', '-').replace('/', '-')}"
    extra_kwargs = {}
    if prefix == "mob":
        extra_kwargs["data_bs_dismiss"] = "offcanvas"
    return SidebarNavItem(
        _nav_item_label(label),
        href=href,
        icon=icon,
        active=href == current,
        theme="dark",
        cls="admin-nav-link",
        id=nav_id,
        hx_get=href,
        hx_target="body",
        hx_swap="innerHTML",
        hx_push_url="true",
        hx_indicator=f"#{nav_id}",
        **extra_kwargs,
    )



def _sidebar_group_nav(current: str, group: dict) -> Div:
    """Render a single navigation group with a kicker label and nav items."""
    items = group["items"]
    nav = SidebarNavbar(
        *[_sidebar_nav_item(label, href, icon, current, prefix="desk") for label, href, icon in items],
        theme="dark",
        sticky=False,
        collapsible=False,
        width="100%",
        cls="admin-sidebar-nav",
    )
    return Div(
        Span(group["label"], cls="admin-sidebar-kicker"),
        nav,
        cls="admin-sidebar-group",
    )


def admin_sidebar(current: str = "/", profile=None) -> Aside:
    profile = profile or brand_profile()

    # Overview link (standalone, outside groups)
    overview_item = NAV_ITEMS[0]
    overview_nav = SidebarNavbar(
        _sidebar_nav_item(overview_item[0], overview_item[1], overview_item[2], current, prefix="desk"),
        theme="dark",
        sticky=False,
        collapsible=False,
        width="100%",
        cls="admin-sidebar-nav",
    )
    overview_group = Div(
        overview_nav,
        cls="admin-sidebar-group",
    )

    # Content / Business / Tools groups
    grouped_navs = [_sidebar_group_nav(current, group) for group in NAV_GROUPS]

    return Aside(
        Div(
            A(
                admin_logo(profile),
                Div(
                    Span(sidebar_brand_title(profile), cls="admin-brand-title"),
                    Span("Portfolio Admin", cls="admin-brand-subtitle"),
                    cls="admin-brand-text",
                ),
                href="/",
                cls="admin-brand",
            ),
            overview_group,
            *grouped_navs,
            Div(
                Div(
                    A(
                        Icon("box-arrow-up-right", cls="me-2"),
                        "Public Site",
                        href=public_site_url(profile),
                        target="_blank",
                        rel="noreferrer",
                        cls="btn admin-nav-btn w-100",
                    ),
                    A(Icon("phone", cls="me-2"), "Install App", href="#", data_install_trigger="sidebar", cls="btn admin-install-btn w-100"),
                    A(
                        Icon("box-arrow-right", cls="me-2"),
                        "Sign Out",
                        href="#",
                        data_bs_toggle="modal",
                        data_bs_target="#sign-out-confirm-modal",
                        cls="btn admin-muted-btn w-100",
                    ),
                    cls="admin-sidebar-actions",
                ),
                cls="admin-sidebar-panel",
            ),
            cls="admin-sidebar-inner",
        ),
        cls="admin-sidebar d-none d-lg-flex",
    )


def admin_mobile_header(current: str = "/", title: str = "Overview", profile=None) -> Div:
    profile = profile or brand_profile()
    active_item = next((label for label, href, _ in NAV_ITEMS if href == current), title)
    return Div(
        Container(
            Div(
                A(admin_logo(profile), href="/", cls="admin-mobile-brand"),
                Div(
                    Span(active_item, cls="admin-mobile-title"),
                    cls="admin-mobile-text",
                ),
                A(
                    Icon("download"),
                    href="#",
                    data_install_trigger="mobile",
                    cls="admin-mobile-action",
                    aria_label="Install app",
                ),
                cls="admin-mobile-header-row",
            ),
        ),
        cls="admin-mobile-header d-lg-none",
    )


def admin_bottom_nav(current: str = "/") -> Div:
    main_items = BOTTOM_NAV_ITEMS[:4]
    return BottomNav(
        *[
            BottomNavItem(
                label,
                href=href,
                icon=icon,
                active=href == current,
                cls="admin-bottom-link",
            )
            for label, href, icon in main_items
        ],
        A(
            Icon("list", size="1.25em", cls="mb-1"),
            Small("Menu", cls="d-block admin-bottom-small"),
            href="#",
            data_bs_toggle="offcanvas",
            data_bs_target="#adminMobileDrawer",
            aria_label="Open menu",
            cls="nav-link d-flex flex-column align-items-center justify-content-center w-100 flex-grow-1 py-2 admin-bottom-link",
        ),
        variant="dark",
        cls="admin-bottom-nav d-lg-none",
        id="admin-bottom-nav",
    )


def admin_mobile_drawer(current: str = "/") -> Div:
    profile = brand_profile()

    # Overview (standalone)
    overview_nav = SidebarNavbar(
        _sidebar_nav_item("Overview", "/", "grid", current, prefix="mob"),
        theme="dark",
        collapsible=False,
        cls="admin-sidebar-nav",
    )
    overview_section = Div(
        overview_nav,
        cls="mt-0",
    )

    # Grouped sections
    group_sections = []
    for group in NAV_GROUPS:
        nav = SidebarNavbar(
            *[_sidebar_nav_item(label, href, icon, current, prefix="mob") for label, href, icon in group["items"]],
            theme="dark",
            collapsible=False,
            cls="admin-sidebar-nav",
        )
        group_div = Div(
            P(group["label"], cls="admin-sidebar-kicker mb-1 mt-3"),
            nav,
        )
        group_sections.append(group_div)


    actions = Div(
        A(
            Icon("box-arrow-up-right", cls="me-2"),
            "Public Site",
            href=public_site_url(profile),
            target="_blank",
            rel="noreferrer",
            cls="btn admin-nav-btn w-100",
        ),
        A(
            Icon("phone", cls="me-2"),
            "Install App",
            href="#",
            data_install_trigger="drawer",
            cls="btn admin-install-btn w-100",
        ),
        A(
            Icon("box-arrow-right", cls="me-2"),
            "Sign Out",
            href="#",
            data_bs_toggle="modal",
            data_bs_target="#sign-out-confirm-modal",
            cls="btn admin-muted-btn w-100",
        ),
        cls="admin-sidebar-actions mt-4",
    )
    return Drawer(
        Div(
            P("Workspace", cls="admin-sidebar-kicker mb-2"),
            overview_section,
            *group_sections,
            actions,
            cls="admin-mobile-drawer-stack",
        ),
        drawer_id="adminMobileDrawer",
        title="Menu",
        placement="start",
        cls="admin-mobile-drawer d-lg-none",
        body_cls="admin-mobile-drawer-body",
        dark=True,
    )


def admin_install_drawer(profile=None) -> Div:
    profile = profile or brand_profile()
    return Drawer(
        Div(
            P("On iPhone or iPad, open the browser share menu and choose Add to Home Screen.", cls="admin-module-copy"),
            P("On Android, use the browser menu and choose Install App or Add to Home Screen if the native prompt does not appear automatically.", cls="admin-module-copy mb-0"),
            cls="admin-mobile-drawer-stack",
        ),
        drawer_id="adminInstallDrawer",
        title=f"Install {brand_name(profile)} Admin",
        placement="bottom",
        cls="admin-install-drawer",
        body_cls="admin-mobile-drawer-body",
        dark=True,
    )


def admin_shortcuts_modal() -> Div:
    """Keyboard shortcuts help modal — triggered by pressing '?'."""
    shortcuts = [
        ("?", "Show keyboard shortcuts"),
        ("g + d", "Go to Deals"),
        ("g + s", "Go to Submissions"),
        ("g + p", "Go to Projects"),
        ("g + b", "Go to Blog"),
        ("g + m", "Go to Media"),
    ]
    rows = Div(
        *[
            Div(
                Span(keys, cls="badge bg-secondary me-2 admin-shortcut-badge"),
                Span(desc),
                cls="d-flex align-items-center gap-2 py-1",
            )
            for keys, desc in shortcuts
        ],
        cls="mt-3",
    )
    return Modal(
        rows,
        modal_id="admin-shortcuts-modal",
        title="Keyboard Shortcuts",
        size="md",
        centered=True,
        footer=Button("Close", type="button", cls="btn admin-module-btn", data_bs_dismiss="modal"),
    )


def _build_breadcrumbs(current: str, title: str, profile=None) -> Nav:
    """Build a breadcrumb navigation from the current path."""
    nav_lookup = {href: label for label, href, _ in NAV_ITEMS}
    parts = [p for p in current.split("/") if p]

    items = [Li(A("Home", href="/", cls="admin-breadcrumb-item"), cls="breadcrumb-item")]

    if not parts:
        items.append(Li(Span(title, cls="admin-breadcrumb-current"), cls="breadcrumb-item active", aria_current="page"))
    else:
        # Walk the path and build crumbs
        for i, part in enumerate(parts):
            path = "/" + "/".join(parts[: i + 1])
            label = nav_lookup.get(path, part.replace("-", " ").title())
            if i == len(parts) - 1:
                # Last segment = current page (not a link)
                items.append(Li(Span(label, cls="admin-breadcrumb-current"), cls="breadcrumb-item active", aria_current="page"))
            else:
                items.append(Li(A(label, href=path, cls="admin-breadcrumb-item"), cls="breadcrumb-item"))

    return Nav(
        Ul(*items, cls="breadcrumb admin-breadcrumb"),
        aria_label="Breadcrumb",
    )


def _sign_out_confirm_dialog() -> Div:
    """Branded sign-out confirmation modal — replaces native confirm()."""
    return ConfirmDialog(
        "You will be signed out of the admin dashboard. Any unsaved changes will be lost.",
        confirm_text="Sign Out",
        cancel_text="Stay Signed In",
        title="Sign Out",
        variant="danger",
        dialog_id="sign-out-confirm-modal",
        hx_confirm_method="post",
        hx_confirm_url="/logout",
    )


def page_frame(*children, current: str = "/", title: str = "Overview", show_breadcrumbs: bool = True):
    profile = brand_profile()
    # Session expiry meta tag for client-side warning
    session_expires = int(_time.time()) + (8 * 3600)  # 8-hour rolling window
    breadcrumbs = _build_breadcrumbs(current, title, profile) if show_breadcrumbs else ""
    return (
        A("Skip to content", href="#main-content", cls="admin-skip-link"),
        Meta(name="csrf-token", content=csrf_token_context.get()),
        Meta(name="session-expires-at", content=str(session_expires)),
        admin_mobile_header(current, title, profile),
        Div(
            admin_sidebar(current, profile),
            Main(
                Div(
                    Container(
                        breadcrumbs,
                        PageHeader(title, cls="admin-page-header"),
                        *children,
                        cls="admin-shell",
                    ),
                    Footer(
                        Container(
                            Div(
                                Span(f"© 2026 {profile_name(profile)}", cls="admin-footer-link"),
                                Span("·", cls="admin-footer-sep"),
                                A("Public Site", href=public_site_url(profile), target="_blank", rel="noreferrer", cls="admin-footer-link"),
                                Span("·", cls="admin-footer-sep"),
                                A("Sign Out", href="#", cls="admin-footer-link", data_bs_toggle="modal", data_bs_target="#sign-out-confirm-modal"),
                                cls="admin-footer-inner",
                            ),
                        ),
                        cls="admin-footer",
                    ),
                    cls="admin-content-wrap",
                ),
                cls="admin-app",
                id="main-content",
                tabindex="-1",
            ),
            cls="admin-layout",
        ),
        admin_bottom_nav(current),
        admin_mobile_drawer(current),
        admin_install_drawer(profile),
        admin_shortcuts_modal(),
        _sign_out_confirm_dialog(),
        ModernToastStack(placement=ToastPlacement(position="top-right"), gap=2, id="toast-container"),
        # Global HTMX loading bar — shows at the top during any request
        Div(cls="admin-loading-bar", id="admin-loading-bar"),
    )
