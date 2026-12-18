"""Shared presentation helpers for Neo Admin pages."""

from __future__ import annotations

import secrets

from fasthtml.common import A, Div, H2, H3, Input, P, Span, Textarea
from faststrap import Alert, Button, Card, Col, FilterBar, FloatingLabel, FormGroup, Fx, MetricCard, ToggleGroup

from faststrap.components.feedback.modern_toast import ModernToast, ToastPlacement
from faststrap.presets import LoadingButton


_TONE_TO_VARIANT = {
    "success": "success",
    "warning": "warning",
    "danger": "danger",
    "info": "info",
}

_TONE_TO_TREND = {
    "success": "up",
    "danger": "down",
    "warning": "neutral",
    "info": "neutral",
}


def status_alert(title: str, message: str, tone: str = "info") -> Div:
    """Render a shared Faststrap alert for save/update responses."""

    return Alert(
        P(message, cls="mb-0"),
        heading=H3(title, cls="h6 mb-2"),
        variant=_TONE_TO_VARIANT.get(tone, "info"),
        cls="admin-save-alert",
    )


def action_group(*actions) -> Div:
    """Render a compact row of post-save or record actions."""

    return Div(*actions, cls="d-flex flex-wrap gap-2 mt-3")


def action_link(label: str, href: str, *, variant: str = "primary", target: str = "") -> A:
    """Shared Bootstrap/Faststrap-friendly action link."""

    external_kwargs = {"target": target, "rel": "noreferrer"} if target else {}
    return A(
        label,
        href=href,
        cls=f"btn {'admin-module-btn' if variant == 'primary' else 'admin-install-btn'}",
        **external_kwargs,
    )

def icon_action_button(label: str, *, icon: str = "", variant: str = "primary", cls: str = "", **kwargs) -> Button:
    """Render a compact icon + label button using .admin-icon-btn.

    Args:
        label: Visible text (or aria-label when icon-only).
        icon: Bootstrap Icon class string, e.g. "bi bi-plus-circle".
        variant: "primary" | "secondary" | "success" | "warning" | "danger".
        cls: Extra CSS classes to append.
        **kwargs: Forwarded to Button() (type, hx_*, etc.).
    """
    variant_cls = {
        "primary": "admin-module-btn",
        "secondary": "admin-install-btn",
        "danger": "admin-danger-btn",
        "success": "btn-outline-success",
        "warning": "btn-outline-warning",
    }.get(variant, "admin-module-btn")

    icon_html = f'<i class="{icon}"></i> ' if icon else ""
    return Button(
        f"{icon_html}{label}",
        cls=f"btn admin-icon-btn {variant_cls} {cls}".strip(),
        **kwargs,
    )


def summary_card(
    label: str,
    value: str,
    note: str,
    *,
    span: int = 12,
    md: int | None = 4,
    lg: int | None = None,
    xl: int | None = None,
) -> Col:
    """Render the shared summary card used across workspace pages."""

    col_kwargs: dict[str, int] = {"span": span}
    if md is not None:
        col_kwargs["md"] = md
    if lg is not None:
        col_kwargs["lg"] = lg
    if xl is not None:
        col_kwargs["xl"] = xl

    return Col(
        Card(
            Div(
                Span(label, cls="admin-metric-label"),
                H3(value, cls="admin-metric-value"),
                P(note, cls="admin-module-copy mb-0"),
                cls="admin-metric-card-body",
            ),
            cls=[Fx.base, Fx.slide_up, "admin-surface-card h-100"],
        ),
        **col_kwargs,
    )


def overview_metric_card(item) -> Col:
    """Render the overview dashboard metric with Faststrap MetricCard."""

    return Col(
        MetricCard(
            item.label,
            item.value,
            delta=item.delta,
            delta_type=_TONE_TO_TREND.get(item.tone, "neutral"),
            cls=[Fx.base, Fx.slide_up, "admin-surface-card h-100 admin-overview-metric"],
        ),
        span=12,
        md=6,
        xl=3,
    )


def search_filter_bar(
    *,
    endpoint: str,
    placeholder: str,
    search_value: str,
    hidden_fields: dict[str, str],
    submit_label: str = "Find",
    form_cls: str = "",
    hx_target: str | None = None,
    hx_swap: str | None = None,
    push_url: bool = False,
    mode: str = "apply",
) -> Div:
    """Compose a Faststrap FilterBar for the shared workspace search pattern.

    Use mode="auto" for live search (triggers on keyup with debounce).
    Use mode="apply" (default) for submit-button search.
    """

    hidden_inputs = [
        Input(type="hidden", name=name, value=value)
        for name, value in hidden_fields.items()
    ]
    search_input = Input(
        type="search",
        name="search",
        value=search_value,
        placeholder=placeholder,
        cls="form-control admin-form-control admin-search-input",
    )
    return FilterBar(
        *hidden_inputs,
        Div(search_input, cls="admin-search-field"),
        endpoint=endpoint,
        method="get",
        mode=mode,
        apply_label=submit_label,
        form_cls=form_cls,
        filters_cls="admin-filter-fields",
        actions_cls="admin-filter-actions",
        hx_target=hx_target,
        hx_swap=hx_swap or "innerHTML",
        push_url=push_url,
    )


def live_search_bar(
    *,
    endpoint: str,
    target: str,
    placeholder: str,
    search_value: str,
    hidden_fields: dict[str, str] | None = None,
    debounce: int = 300,
    form_cls: str = "",
) -> Div:
    """Live-updating search bar using HTMX ActiveSearch pattern.

    Sends debounced GET requests as the user types and swaps results
    into the target container — no page reload or submit button needed.
    """
    hidden_inputs = [
        Input(type="hidden", name=name, value=value)
        for name, value in (hidden_fields or {}).items()
    ]
    search_input = Input(
        type="search",
        name="search",
        value=search_value,
        placeholder=placeholder,
        cls="form-control admin-form-control admin-search-input",
    )
    return FilterBar(
        *hidden_inputs,
        Div(search_input, cls="admin-search-field"),
        endpoint=endpoint,
        method="get",
        mode="auto",
        debounce=debounce,
        hx_target=target,
        hx_swap="innerHTML",
        form_cls=form_cls,
        filters_cls="admin-filter-fields",
        actions_cls="d-none",  # Hide actions since auto-submit doesn't need buttons
    )


def floating_field(
    label: str,
    name: str,
    value: str = "",
    *,
    input_type: str = "text",
    placeholder: str = "",
    required: bool = False,
    **kwargs,
) -> Div:
    """Shared floating input field for admin forms."""

    return FloatingLabel(
        name,
        label=label,
        input_type=input_type,
        value=value,
        placeholder=placeholder or label,
        required=required,
        input_cls="admin-form-control",
        label_cls="admin-floating-label",
        cls="admin-form-group admin-floating-field",
        **kwargs,
    )


def textarea_field(
    label: str,
    name: str,
    value: str = "",
    *,
    rows: int = 5,
    placeholder: str = "",
    help_text: str = "",
    required: bool = False,
    maxlength: int | str | None = None,
) -> Div:
    """Shared textarea field wrapped with Faststrap FormGroup."""

    textarea = Textarea(
        value,
        id=name,
        name=name,
        rows=rows,
        placeholder=placeholder,
        required=required,
        maxlength=maxlength,
        cls="form-control admin-form-control admin-form-textarea",
    )
    return FormGroup(
        textarea,
        label=label,
        help_text=help_text,
        required=required,
        cls="admin-form-group",
    )


def toggle_pill_group(
    name: str,
    options: list[tuple[str, str]],
    *,
    selected_value: str,
) -> Div:
    """Shared pill-style single-select group built on Faststrap ToggleGroup."""

    if not options:
        return Div(Input(type="hidden", name=name, value=selected_value), cls="d-none")

    active_index = next(
        (index for index, (value, _label) in enumerate(options) if value == selected_value),
        0,
    )
    return ToggleGroup(
        *[
            Button(
                label,
                type="button",
                variant="link",
                cls="admin-radio-pill",
            )
            for value, label in options
        ],
        name=name,
        values=[value for value, _label in options],
        active_index=active_index,
        cls="admin-radio-grid",
    )


def loading_action_button(
    label: str,
    *,
    endpoint: str,
    target: str,
    form_selector: str = "closest form",
    variant: str = "primary",
    button_cls: str = "btn admin-module-btn",
    method: str = "post",
    **kwargs,
):
    """Shared Faststrap loading button for HTMX-backed form actions."""

    return LoadingButton(
        label,
        endpoint=endpoint,
        target=target,
        method=method,
        variant=variant,
        hx_include=form_selector,
        cls=button_cls,
        **kwargs,
    )


def section_wrap(title: str, content) -> Div:
    """Shared section wrapper — adds a Space Grotesk H2 title above the content block."""

    return Div(
        H2(title, cls="admin-section-title"),
        content,
        cls="admin-section-block",
    )


SectionWrap = section_wrap


def toast_fragment(title: str, message: str, variant: str = "success") -> ModernToast:
    """Return a ModernToast with OOB swap for the toast container.

    Use alongside HTMX responses to show a toast notification:
        return (panel_content, toast_fragment("Saved!", "Your changes were saved."))
    """
    return ModernToast(
        title,
        message=message,
        intent=variant,
        visual_style="glass",
        placement=ToastPlacement(position="top-right"),
        duration=5000,
        show_progress=True,
        hx_swap_oob="afterbegin:#toast-container",
    )


def get_or_create_csrf_token(session) -> str:
    """Return the CSRF token for the current session, creating one if needed."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


def csrf_hidden_field(session) -> Input:
    """Return a hidden input containing the CSRF token for forms."""
    return Input(type="hidden", name="_csrf", value=get_or_create_csrf_token(session))


def whatsapp_share_url(text: str, phone: str = "") -> str:
    """Build a WhatsApp share/send URL (direct to phone if provided, or contact picker)."""
    from urllib.parse import quote

    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    encoded = quote((text or "").strip())
    if digits:
        return f"https://wa.me/{digits}?text={encoded}"
    return f"https://api.whatsapp.com/send?text={encoded}"
