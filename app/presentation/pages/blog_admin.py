"""Blog workspace for Neo Admin — clean split grid list & dedicated editor page."""

from __future__ import annotations

from urllib.parse import urlencode

from fasthtml.common import A, Div, Fieldset, Form, H2, H3, H4, Iframe, Img, Input, Label, NotStr, Option, P, Select, Span, Strong
from faststrap import Badge, Button, Card, Col, EmptyState, Fx, Icon, Modal, Progress, Row, SEO, Spinner, StatusBadge

from app.config import settings
from app.infrastructure.blog_repository import (
    get_blog_post,
    get_blog_workspace_summary,
    list_blog_categories,
    list_blog_posts,
    sanitize_blog_html,
)
from app.infrastructure.supabase_client import service_role_is_configured
from app.presentation.page_helpers import SectionWrap, action_group, action_link, floating_field, loading_action_button, search_filter_bar, status_alert, summary_card, textarea_field
from app.presentation.media_picker import media_picker_field
from app.presentation.shell import brand_profile, page_frame, public_site_url


def blog_save_status_fragment(title: str, message: str, tone: str = "info", slug: str = "", published: bool = False) -> Div:
    return Div(
        status_alert(title, message, tone),
        action_group(
            action_link("Open Saved Post", f"/blog/edit?slug={slug}", variant="secondary"),
            A("View Public Article", href=f"{public_site_url(brand_profile()).rstrip('/')}/blog/{slug}", target="_blank", rel="noreferrer", cls="btn admin-muted-btn") if published else "",
            action_link("Create Another", "/blog/edit?new=1", variant="secondary"),
            action_link("Open Media Library", "/media?kind=image", variant="secondary"),
        )
        if slug and tone == "success"
        else "",
    )


def _filter_toggle_buttons(category: str, search: str) -> Div:
    """Render category filter links as branded Faststrap button toggle group."""
    categories = list_blog_categories()
    category_buttons = [
        A(
            label,
            href=f"/blog?category={item_slug}&search={search}",
            aria_label=f"Category filter: {label}",
            cls=f"btn admin-toggle-btn{' active' if item_slug == category else ''}",
        )
        for item_slug, label in categories
    ]
    return Div(
        Div(*category_buttons, cls="admin-filter-toggle-group flex-wrap"),
        cls="d-flex flex-wrap align-items-center mb-3",
    )


def _quick_preview_modal(post) -> Modal:
    """Root-level Quick Preview modal for a blog post — xl scrollable, branded surface."""
    modal_id = f"preview-modal-{post.slug}"
    read_pct = min(int(post.read_minutes) * 10, 100)
    return Modal(
        Div(
            Div(
                Img(
                    src=post.image or "/assets/images/hero-bg.jpg",
                    alt=post.title,
                    cls="admin-hero-preview-img rounded-top",
                    width=1200,
                    height=630,
                    loading="lazy",
                ),
                cls="position-relative mb-4",
            ),
            Div(
                Div(
                    Badge(post.category.replace("-", " ").title(), cls="text-bg-secondary me-2 fs-6"),
                    Badge("Published", cls="text-bg-success fs-6") if post.published != "Draft" else Badge("Draft", cls="text-bg-secondary fs-6"),
                    Badge(f"{post.read_minutes} min read", cls="text-bg-info ms-2 fs-6"),
                    cls="d-flex flex-wrap gap-1 mb-3",
                ),
                H2(post.title, cls="admin-section-title mb-2 fs-3"),
                P(post.summary, cls="admin-module-copy mb-4 fs-6"),
                Div(
                    Div(Span("Estimated Read Time", cls="admin-field-label fw-bold"), Strong(f"{post.read_minutes} min"), cls="d-flex justify-content-between mb-1"),
                    Progress(value=read_pct, variant="info", height="8px"),
                    cls="admin-detail-block p-3 mb-4",
                ),
                Div(
                    Span("Tags", cls="admin-field-label mb-2 d-block fw-bold"),
                    Div(*[Badge(t, variant="secondary", cls="me-1 fs-6 p-2") for t in post.tags], cls="d-flex flex-wrap gap-1 mb-4"),
                ),
                Div(
                    Span("Content Excerpt", cls="admin-field-label mb-2 d-block fw-bold"),
                    P(
                        post.content_html.replace("<p>", "").replace("</p>", " ").replace("<br>", " ")[:400] + "...",
                        cls="admin-module-copy text-muted fst-italic mb-0",
                    ),
                    cls="admin-detail-block p-3 mb-3",
                ),
            ),
            Div(
                A(
                    Icon("pencil", cls="me-1"),
                    "Edit Full Article →",
                    href=f"/blog/edit?slug={post.slug}",
                    cls="btn admin-module-btn",
                ),
                Button("Close Preview", type="button", cls="btn admin-muted-btn", data_bs_dismiss="modal"),
                cls="d-flex justify-content-between align-items-center mt-4 pt-3 border-top border-secondary border-opacity-10",
            ),
        ),
        modal_id=modal_id,
        title=f"Article Preview: {post.title}",
        size="xl",
        scrollable=True,
        centered=True,
    )


def _post_card(post, *, category: str = "all", search: str = "") -> Card:
    href = f"/blog/edit?slug={post.slug}"
    preview_modal_id = f"preview-modal-{post.slug}"
    card_id = f"blog-card-{post.slug}"

    card_body = Div(
        Div(
            Div(
                Span(post.category.replace("-", " ").title(), cls="admin-project-category"),
                cls="d-flex align-items-center gap-2 flex-wrap",
            ),
            Badge("Published", cls="text-bg-success admin-project-flag") if post.published != "Draft" else Badge("Draft", cls="text-bg-secondary admin-project-flag"),
            cls="d-flex justify-content-between align-items-start gap-2",
        ),
        H3(
            post.title,
            Span(cls="admin-card-loading-spinner"),
            cls="admin-project-title d-flex justify-content-between align-items-center",
        ),
        P(post.summary, cls="admin-project-copy"),
        Div(*[Badge(item, variant="secondary", cls="me-1") for item in post.tags], cls="admin-tech-row"),
        Div(
            Span(post.slug, cls="admin-project-meta"),
            Span(f"{post.read_minutes} min read", cls="admin-project-meta"),
            cls="d-flex justify-content-between flex-wrap gap-2 mt-3",
        ),
        cls="admin-project-card-body",
    )

    return Card(
        A(
            card_body,
            href=href,
            hx_get=href,
            hx_target="body",
            hx_swap="innerHTML",
            hx_push_url="true",
            hx_indicator=f"#{card_id}",
            cls="admin-project-card-link",
        ),
        Div(
            Button(
                Icon("eye", cls="me-1"),
                "Quick Preview",
                type="button",
                cls="btn admin-muted-btn btn-sm",
                data_bs_toggle="modal",
                data_bs_target=f"#{preview_modal_id}",
            ),
            A(
                Icon("pencil", cls="me-1"),
                "Edit",
                href=href,
                hx_get=href,
                hx_target="body",
                hx_swap="innerHTML",
                hx_push_url="true",
                hx_indicator=f"#{card_id}",
                cls="btn admin-icon-btn admin-module-btn btn-sm",
            ),
            cls="d-flex justify-content-between align-items-center pt-3 mt-3 border-top border-secondary border-opacity-10",
        ),
        id=card_id,
        cls=[Fx.base, Fx.fade_in, Fx.hover_lift, "admin-surface-card admin-project-card h-100"],
    )


def _blog_category_create_modal() -> Modal:
    """Faststrap modal for creating a new blog category inline — mirrors Projects pattern."""
    return Modal(
        Form(
            floating_field("Category Name", "new_category_name", "", placeholder="e.g. Case Study"),
            Div(
                Button("Create Category", type="submit", cls="btn admin-module-btn"),
                Button("Cancel", type="button", cls="btn admin-muted-btn", data_bs_dismiss="modal"),
                cls="d-flex gap-2 justify-content-end mt-3",
            ),
            hx_post="/blog/category/create",
            hx_target="#blog-category-select",
            hx_swap="outerHTML",
            cls="admin-settings-form",
            **{"hx-on::after-request": "if(event.detail.successful){let m=document.getElementById('blog-category-create-modal');let btn=m.querySelector('[data-bs-dismiss=modal]');if(btn)btn.click();}"},
        ),
        modal_id="blog-category-create-modal",
        title="New Blog Category",
        size="sm",
        centered=True,
    )


def _editor_form(selected, *, category: str = "all", search: str = "") -> Form:
    writable = service_role_is_configured()
    category_options = list(list_blog_categories()[1:]) or [
        ("engineering", "Engineering"),
        ("case-study", "Case Study"),
        ("ai-systems", "AI Systems"),
    ]
    selected_category = selected.category if selected else (category_options[0][0] if category_options else "")
    body_html = sanitize_blog_html(selected.content_html if selected else "<p>Start writing your article here.</p>")
    return Form(
        Fieldset(
        Input(type="hidden", name="original_slug", value=selected.slug if selected else ""),
        Input(type="hidden", name="current_category", value=category),
        Input(type="hidden", name="current_search", value=search),
        Row(
            Col(floating_field("Title", "title", selected.title if selected else "", placeholder="Article title", required=True), span=12, md=8),
            Col(floating_field("Slug", "slug", selected.slug if selected else "", placeholder="article-slug", required=True), span=12, md=4, cls="mt-3 mt-md-0"),
            cls="g-3",
        ),
        Div(
            Label("Category", cls="admin-form-label"),
            Select(
                Option("Choose category", value=""),
                *[
                    Option(label, value=value, selected=(value == selected_category))
                    for value, label in category_options
                ],
                name="category",
                cls="form-select admin-form-control",
                id="blog-category-select",
            ),
            Div(
                Button("+ New Category", type="button", cls="btn admin-muted-btn btn-sm",
                       data_bs_toggle="modal", data_bs_target="#blog-category-create-modal"),
                cls="mt-2",
            ),
            cls="admin-form-group mt-3",
        ),
        media_picker_field("Article hero image", "image_url", selected.image if selected else ""),
        Row(
            Col(floating_field("Read Minutes", "read_minutes", str(selected.read_minutes) if selected else "5", input_type="number", placeholder="5"), span=12, md=4),
            Col(floating_field("Tags", "tags", ", ".join(selected.tags) if selected else "", placeholder="FastAPI, Python, AI"), span=12, md=8, cls="mt-3 mt-md-0"),
            cls="g-3",
        ),
        Div(
            Div(
                A("Open Media Library", href="/media?kind=image", cls="btn admin-install-btn"),
                A("Upload Hero Image", href="/media?kind=image", cls="btn admin-install-btn"),
                cls="d-flex flex-wrap gap-2",
            ),
            P("Use Media to upload or copy a reusable public URL, then place it in Hero Image URL.", cls="admin-module-copy mt-2 mb-0"),
            cls="admin-detail-block mt-3",
        ),
        textarea_field("Summary", "summary", selected.summary if selected else "", rows=3, required=True, placeholder="Short excerpt for listings and previews"),
        Div(
            Label("Article Body", cls="admin-form-label"),
            P("Write and format the article here. Use the toolbar for headings, emphasis, lists, and links; scripts and unsafe formatting are removed when saved.", cls="admin-module-copy small mb-2"),
            Div(
                Button("B", type="button", cls="btn admin-muted-btn btn-sm", aria_label="Bold", data_blog_format="bold", disabled=not writable),
                Button("Italic", type="button", cls="btn admin-muted-btn btn-sm", data_blog_format="italic", disabled=not writable),
                Button("Heading", type="button", cls="btn admin-muted-btn btn-sm", data_blog_format="formatBlock", data_blog_format_value="h2", disabled=not writable),
                Button("Bullets", type="button", cls="btn admin-muted-btn btn-sm", data_blog_format="insertUnorderedList", disabled=not writable),
                Button("Numbered", type="button", cls="btn admin-muted-btn btn-sm", data_blog_format="insertOrderedList", disabled=not writable),
                Button("Link", type="button", cls="btn admin-muted-btn btn-sm", data_blog_format="createLink", disabled=not writable),
                cls="d-flex flex-wrap gap-2 mb-2",
                role="toolbar",
                aria_label="Article formatting",
            ),
            Div(
                NotStr(body_html),
                id="blog-content-editor",
                contenteditable="true" if writable else "false",
                role="textbox",
                aria_label="Article body",
                aria_multiline="true",
                aria_readonly=str(not writable).lower(),
                cls="form-control admin-blog-content-editor",
                style="min-height:18rem;overflow:auto;",
                data_blog_content_editor="true",
            ),
            Input(type="hidden", name="content_html", value=body_html, id="blog-content-html"),
            cls="admin-form-group mt-3",
        ),
        Div(
            Label(
                Input(type="checkbox", name="published", checked=(selected.published != "Draft" if selected else True), cls="form-check-input admin-check-input"),
                Span("Published and visible publicly", cls="admin-check-label"),
                cls="admin-check-row",
            ),
            cls="admin-check-grid mt-3",
        ),
        disabled=not writable,
        cls="admin-blog-editor-fields border-0 p-0 m-0",
        ),
        Div(
            Button(
                Icon("eye", cls="me-1"), "Preview Draft", type="button", cls="btn admin-muted-btn",
                data_bs_toggle="modal", data_bs_target="#blog-draft-preview-modal", data_blog_preview_trigger="true",
            ),
            loading_action_button("Save Post", endpoint="/blog/save", target="#blog-save-result", disabled=not writable),
            Span("Live sync enabled" if writable else "Preview only · Add the service-role key to enable saving", cls="admin-save-note"),
            cls="admin-form-actions mt-4",
        ),
        Div(id="blog-save-result", cls="mt-3"),
        action="/blog/save",
        method="post",
        hx_post="/blog/save",
        hx_target="#blog-save-result",
        hx_swap="innerHTML",
        cls="admin-blog-form",
        data_blog_editor_form="true",
        **{"data-write-enabled": str(writable).lower()},
    )


def _blog_draft_preview_modal() -> Modal:
    return Modal(
        Iframe(
            "",
            id="blog-draft-preview-frame",
            title="Draft article preview",
            sandbox="",
            cls="w-100 border-0 rounded-3 bg-white",
            style="min-height:65vh;",
        ),
        modal_id="blog-draft-preview-modal",
        title="Draft Preview",
        size="xl",
        scrollable=True,
        centered=True,
    )


def blog_workspace_page(*, category: str = "all", search: str = "", slug: str = "") -> tuple:
    posts, source, source_error = list_blog_posts(category=category, search=search, include_source=True)
    summary = get_blog_workspace_summary()
    selected = next((item for item in posts if item.slug == slug), None)
    if selected is None and posts:
        selected = posts[0]
    selected_slug = selected.slug if selected else ""

    def blog_href(*, next_category=category, next_search=search, next_slug=selected_slug):
        return "/blog?" + urlencode({
            "category": next_category,
            "search": next_search,
            "slug": next_slug,
        })

    category_filter = Div(
        *[
            A(
                label,
                href=blog_href(next_category=value),
                hx_get=blog_href(next_category=value),
                hx_target="body",
                hx_swap="innerHTML",
                hx_push_url="true",
                cls=f"btn admin-toggle-btn{' active' if value == category else ''}",
            )
            for value, label in list_blog_categories()
        ],
        cls="admin-filter-toggle-group flex-wrap mb-3",
    )
    search_form = search_filter_bar(
        endpoint="/blog",
        placeholder="Search title, slug, summary, or tags",
        search_value=search,
        hidden_fields={"category": category, "slug": selected_slug},
        form_cls="admin-search-form admin-filter-bar mb-3",
        hx_target="body",
        hx_swap="innerHTML",
        push_url=True,
    )

    post_rows = []
    for post in posts:
        row_href = blog_href(next_slug=post.slug)
        post_rows.append(
            A(
                Div(
                    Div(
                        H3(post.title, cls="admin-workspace-item-title"),
                        P(post.category.replace("-", " ").title(), cls="admin-workspace-item-client mb-0"),
                        cls="min-w-0",
                    ),
                    Badge("Published" if post.published != "Draft" else "Draft", cls=f"admin-workspace-status {'admin-workspace-status-success' if post.published != 'Draft' else 'admin-workspace-status-secondary'}"),
                    cls="d-flex justify-content-between align-items-start gap-2",
                ),
                Div(
                    Span(f"{post.read_minutes} min read", cls="admin-workspace-item-stage"),
                    Span(f"{len(post.tags)} tags", cls="admin-workspace-item-date"),
                    cls="d-flex justify-content-between align-items-center gap-2 mt-2",
                ),
                href=row_href,
                hx_get=row_href,
                hx_target="body",
                hx_swap="innerHTML",
                hx_push_url="true",
                aria_current="true" if selected_slug == post.slug else None,
                cls=f"admin-workspace-item{' is-selected' if selected_slug == post.slug else ''}",
            )
        )

    list_panel = Div(
        Div(
            Div(
                H2("Articles", cls="admin-subsection-title mb-0"),
                Span(f"{len(posts)} shown · {source.replace('_', ' ')}", cls="admin-workspace-item-count"),
                cls="d-flex justify-content-between align-items-center gap-2 mb-2",
            ),
            status_alert("Local portfolio seed data", "These articles are local examples; saving is disabled until Supabase write access is configured.", "warning") if source == "local" else "",
            status_alert("Supabase article data unavailable", source_error or "Article records could not be loaded.", "warning" if source == "supabase_unavailable" else "danger") if source in {"supabase_unavailable", "supabase_error"} else "",
            Div(*post_rows, cls="admin-workspace-list") if post_rows else EmptyState(
                icon="journal-richtext",
                title="No articles match this view",
                description="Adjust the category or search, or write a new article.",
                action=A("Write Article", href="/blog/edit?new=1", cls="btn admin-module-btn mt-3"),
                cls="py-4",
            ),
            cls="admin-panel-stack",
        ),
        cls="admin-surface-card admin-workspace-list-panel h-100",
    )

    if selected:
        article_editor = Div(
            Div(
                Div(
                    Span("EDITORIAL CONTENT", cls="admin-kicker"),
                    H2(selected.title, cls="admin-section-title mb-1"),
                    P(selected.summary, cls="admin-module-copy mb-0"),
                ),
                Div(
                    Button("Preview", type="button", cls="btn admin-muted-btn btn-sm", data_bs_toggle="modal", data_bs_target=f"#preview-modal-{selected.slug}"),
                    A("Open focused editor", href=f"/blog/edit?slug={selected.slug}", cls="btn admin-module-btn btn-sm"),
                    cls="d-flex flex-wrap gap-2 mt-3",
                ),
                cls="admin-workspace-detail-head",
            ),
            Div(
                H3("Edit article", cls="admin-subsection-title"),
                _editor_form(selected, category=category, search=search),
                _blog_category_create_modal(),
                cls="admin-panel-stack",
            ),
            cls="admin-surface-card admin-workspace-detail h-100",
        )
        selected_preview = _quick_preview_modal(selected)
    else:
        article_editor = Div(
            EmptyState(
                icon="journal-richtext",
                title="Select an article to edit",
                description="Choose an article from the list, or start a new draft.",
                action=A("Write Article", href="/blog/edit?new=1", cls="btn admin-module-btn mt-3"),
                cls="py-5",
            ),
            cls="admin-surface-card admin-workspace-detail h-100",
        )
        selected_preview = ""

    workspace = Row(
        Col(list_panel, span=12, lg=4),
        Col(article_editor, span=12, lg=8),
        cls="g-4 align-items-start",
    )
    return (
        *SEO(robots="noindex, nofollow",
            title=f"{settings.app_name} | Blog",
            description="Blog workspace for managing editorial content and publishing state.",
            url=f"{settings.base_url}/blog",
        ),
        *page_frame(
            Div(
                Div(
                    Div(
                        H2("Editorial workspace", cls="admin-section-title mb-1"),
                        P(f"{summary.total} articles · {summary.published} published · {summary.categories} categories · Source: {source.replace('_', ' ')}", cls="admin-module-copy mb-0"),
                    ),
                    A(Icon("plus-lg", cls="me-1"), "Write Article", href="/blog/edit?new=1", cls="btn admin-module-btn"),
                    cls="d-flex flex-column flex-md-row justify-content-between align-items-start align-items-md-center gap-3 mb-3",
                ),
                category_filter,
                search_form,
                workspace,
                selected_preview,
            ),
            current="/blog",
            title="Blog",
        ),
    )


def blog_edit_page(*, slug: str = "", category: str = "all", search: str = "", new: str = "") -> tuple:
    creating_new = new == "1"
    selected = None if creating_new else get_blog_post(slug)
    page_heading = "Create New Article" if creating_new else f"Edit Article: {selected.title if selected else 'Not Found'}"

    # HTMX-wired back link with Faststrap Spinner loading indicator
    back_link = A(
        Icon("arrow-left", cls="me-2"),
        "Back to Blog Workspace",
        Spinner(size="sm", cls="admin-back-spinner ms-2"),
        href="/blog",
        hx_get="/blog",
        hx_target="body",
        hx_swap="innerHTML",
        hx_push_url="true",
        hx_indicator="#blog-back-link",
        id="blog-back-link",
        cls="admin-back-link mb-3",
    )

    if not creating_new and not selected:
        editor_card = Card(
            EmptyState(
                icon="journal-richtext",
                title="Post not found",
                description=f"No article matches slug '{slug}'.",
                action=A("Back to Blog", href="/blog", cls="btn admin-module-btn mt-3"),
                cls="py-5",
            ),
            cls="admin-surface-card h-100",
        )
        return (
            *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | Article Not Found", url=f"{settings.base_url}/blog/edit"),
            *page_frame(back_link, editor_card, current="/blog", title="Article Not Found"),
        )

    # Article Snapshot Hero Card (Left Column)
    if selected:
        read_pct = min(int(selected.read_minutes) * 10, 100)
        snapshot_card = Card(
            Div(
                Div(
                    Img(
                        src=selected.image or "/assets/images/hero-bg.jpg",
                        alt=selected.title,
                        cls="admin-hero-preview-img rounded-top",
                        width=1200,
                        height=630,
                        loading="lazy",
                    ),
                    cls="position-relative mb-3",
                ),
                Div(
                    Div(
                        Badge(selected.category.replace("-", " ").title(), cls="text-bg-secondary me-2"),
                        Badge("Published", cls="text-bg-success") if selected.published != "Draft" else Badge("Draft", cls="text-bg-secondary"),
                        cls="d-flex flex-wrap gap-1 mb-2",
                    ),
                    H3(selected.title, cls="admin-section-title mb-2"),
                    P(selected.summary, cls="admin-module-copy mb-4"),
                    # Read-time progress gauge
                    Div(
                        H3("Read-Time Signal", cls="admin-subsection-title mb-3"),
                        Div(
                            Div(Span("Estimated Read", cls="admin-field-label"), Strong(f"{selected.read_minutes} min"), cls="d-flex justify-content-between mb-1"),
                            Progress(value=read_pct, variant="info", height="8px"),
                            cls="mb-3",
                        ),
                        cls="admin-detail-block p-3 mb-4",
                    ),
                    # Tags
                    Div(
                        H3("Tags", cls="admin-subsection-title mb-2"),
                        Div(*[Badge(t, variant="secondary", cls="me-1 mb-1") for t in selected.tags], cls="d-flex flex-wrap gap-1 mb-3"),
                    ),
                    # Metadata block
                    Div(
                        H3("Content Metadata", cls="admin-subsection-title mb-2"),
                        Div(
                            Div(Span("Slug", cls="admin-field-label"), Strong(selected.slug, cls="text-break")),
                            Div(Span("Category", cls="admin-field-label"), Strong(selected.category.replace("-", " ").title())),
                            Div(
                                Span("Sync Status", cls="admin-field-label"),
                                StatusBadge(
                                    "Live sync on" if service_role_is_configured() else "Setup needed",
                                    status="success" if service_role_is_configured() else "warning",
                                    show_dot=True,
                                    pill=True,
                                    cls="admin-badge-sm ms-2",
                                ),
                            ),
                            cls="admin-field-grid admin-detail-block p-3",
                        ),
                    ),
                ),
            ),
            cls=[Fx.base, Fx.fade_in, "admin-surface-card h-100"],
        )
    else:
        snapshot_card = Card(
            Div(
                H3("New Article Snapshot", cls="admin-section-title mb-2"),
                P("Fill in the fields on the right to draft a new article.", cls="admin-module-copy"),
                Div(
                    StatusBadge("Draft Creation Mode", status="info", show_dot=True, pill=True, cls="admin-badge-sm me-2"),
                    StatusBadge("Live sync on" if service_role_is_configured() else "Setup needed", status="success" if service_role_is_configured() else "warning", show_dot=True, pill=True, cls="admin-badge-sm"),
                    cls="mt-3",
                ),
            ),
            cls=[Fx.base, Fx.fade_in, "admin-surface-card h-100 p-3"],
        )

    ai_draft_box = Form(
        Div(
            H4("✨ AI Draft Article", cls="admin-subsection-title mb-1"),
            P("Describe a topic or project and let AI populate the title, slug, summary, tags, and body.", cls="admin-module-copy small mb-2"),
            textarea_field("Topic or Notes", "ai_blog_prompt", "", rows=3, placeholder="e.g. How we built a multi-round discovery & PDF proposal workflow in FastHTML + Faststrap"),
            Div(
                loading_action_button("Generate Article Draft", endpoint="/blog/ai-draft", target="#blog-ai-result", button_cls="btn btn-sm admin-module-btn"),
                cls="mt-2",
            ),
            Div(id="blog-ai-result", cls="mt-2"),
            cls="admin-detail-block p-3 mb-4",
        ),
        action="/blog/ai-draft",
        method="post",
        hx_post="/blog/ai-draft",
        hx_target="#blog-ai-result",
        hx_swap="innerHTML",
    )

    # Article Editor Form Panel (Right Column)
    form_panel = Card(
        Div(
            H3("Article Editor", cls="admin-subsection-title"),
            P("Update title, slug, summary, HTML content, tags, read-time, and publishing state.", cls="admin-module-copy mb-4"),
            A("Preview Public Page", href=f"{public_site_url(brand_profile()).rstrip('/')}/blog/{selected.slug}", target="_blank", rel="noreferrer", cls="btn admin-muted-btn mb-3") if selected and selected.published != "Draft" else "",
            ai_draft_box,
            _editor_form(selected, category=category, search=search),
            _blog_category_create_modal(),
            _blog_draft_preview_modal(),
            cls="admin-panel-stack",
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card h-100"],
    )

    return (
        *SEO(robots="noindex, nofollow",
            title=f"{settings.app_name} | {page_heading}",
            description="Edit article details and publishing status.",
            url=f"{settings.base_url}/blog/edit",
        ),
        *page_frame(
            back_link,
            Row(
                Col(snapshot_card, span=12, lg=5),
                Col(form_panel, span=12, lg=7),
                cls="g-4",
            ),
            current="/blog",
            title="Edit Article" if not creating_new else "New Article",
        ),
    )
