"""Projects workspace for Neo Admin — split records list, root-level quick preview modal, and dedicated editor page."""

from __future__ import annotations

from urllib.parse import urlencode

from fasthtml.common import A, Button, Div, Fieldset, Form, H2, H3, Img, Input, Label, Option, P, Select, Span, Strong
from faststrap import Badge, Card, Col, EmptyState, FormSection, Fx, Icon, Modal, Row, SEO, Spinner, StatusBadge

from app.config import settings
from app.infrastructure.project_repository import (
    get_project,
    get_project_workspace_summary,
    list_project_categories,
    list_projects,
)
from app.infrastructure.supabase_client import service_role_is_configured
from app.presentation.page_helpers import SectionWrap, action_group, action_link, floating_field, loading_action_button, search_filter_bar, status_alert, summary_card, textarea_field
from app.presentation.media_picker import media_picker_field
from app.presentation.shell import brand_profile, page_frame, public_site_url


def _project_image_url(image: str) -> str:
    if not image:
        return f"{public_site_url(brand_profile()).rstrip('/')}/assets/images/hero-bg.jpg"
    if image.startswith(("http://", "https://")):
        return image
    return f"{public_site_url(brand_profile()).rstrip('/')}/{image.lstrip('/')}"


def project_save_status_fragment(title: str, message: str, tone: str = "info", slug: str = "", *, published: bool = False) -> Div:
    return Div(
        status_alert(title, message, tone),
        action_group(
            action_link("Open Saved Project", f"/projects/edit?slug={slug}", variant="secondary"),
            A("View Public Project", href=f"{public_site_url(brand_profile()).rstrip('/')}/project/{slug}", target="_blank", rel="noreferrer", cls="btn admin-muted-btn") if slug and published else "",
            action_link("Create Another", "/projects/edit?new=1", variant="secondary"),
            action_link("Open Media Library", "/media", variant="secondary"),
        )
        if slug and tone == "success"
        else "",
    )


def _project_card(project, *, category: str, featured_only: bool, search: str, selected: bool = False) -> Card:
    href = f"/projects/edit?slug={project.slug}"
    preview_modal_id = f"preview-modal-{project.slug}"
    card_id = f"project-card-{project.slug}"

    card_body = Div(
        Div(
            Div(
                Span(project.category.replace("-", " ").title(), cls="admin-project-category"),
                Badge("Featured", cls="text-bg-info admin-project-flag") if project.featured else "",
                cls="d-flex align-items-center gap-2 flex-wrap",
            ),
            Badge("Published", cls="text-bg-success admin-project-flag") if project.published else Badge("Draft", cls="text-bg-secondary admin-project-flag"),
            cls="d-flex justify-content-between align-items-start gap-2",
        ),
        H3(
            project.title,
            Span(cls="admin-card-loading-spinner"),
            cls="admin-project-title d-flex justify-content-between align-items-center",
        ),
        P(project.summary, cls="admin-project-copy"),
        Div(*[Badge(item, variant="secondary", cls="me-1") for item in project.tech], cls="admin-tech-row"),
        Div(
            Span(project.slug, cls="admin-project-meta"),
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
        # Card quick action bar (outside main link so Quick Preview button can open modal directly)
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


def _quick_preview_modal(project) -> Modal:
    """Render a Quick Preview Faststrap modal for a given project at xl size."""
    modal_id = f"preview-modal-{project.slug}"
    return Modal(
        Div(
            # Hero Image Banner
            Div(
                Img(
                    src=_project_image_url(project.image),
                    alt=project.image_alt or project.title,
                    cls="admin-hero-preview-img rounded-top",
                    width=1200,
                    height=750,
                    loading="lazy",
                ),
                cls="position-relative mb-4",
            ),
            Div(
                Div(
                    Badge(project.category.replace("-", " ").title(), cls="text-bg-secondary me-2 fs-6"),
                    Badge("Featured", cls="text-bg-info me-2 fs-6") if project.featured else "",
                    Badge("Published", cls="text-bg-success fs-6") if project.published else Badge("Draft", cls="text-bg-secondary fs-6"),
                    cls="d-flex flex-wrap gap-1 mb-3",
                ),
                H2(project.title, cls="admin-section-title mb-2 fs-3"),
                P(project.summary, cls="admin-module-copy mb-4 fs-6"),
                Div(
                    Span("Tech Stack & Architecture", cls="admin-field-label mb-2 d-block fw-bold"),
                    Div(*[Badge(item, variant="secondary", cls="me-1 fs-6 p-2") for item in project.tech], cls="d-flex flex-wrap gap-1 mb-4"),
                ),
                Div(
                    Span("Case Study Narrative Excerpt", cls="admin-field-label mb-2 d-block fw-bold"),
                    P(project.narrative[:400] + ("..." if len(project.narrative) > 400 else ""), cls="admin-module-copy text-muted fst-italic mb-0"),
                    cls="admin-detail-block p-3 mb-3",
                ),
            ),
            # Footer CTA
            Div(
                A(
                    Icon("pencil", cls="me-1"),
                    "Edit Full Record →",
                    href=f"/projects/edit?slug={project.slug}",
                    cls="btn admin-module-btn",
                ),
                Button("Close Preview", type="button", cls="btn admin-muted-btn", data_bs_dismiss="modal"),
                cls="d-flex justify-content-between align-items-center mt-4 pt-3 border-top border-secondary border-opacity-10",
            ),
        ),
        modal_id=modal_id,
        title=f"Project Snapshot: {project.title}",
        size="xl",
        scrollable=True,
        centered=True,
    )


def _filter_toggle_buttons(category: str, featured_only: bool, search: str) -> Div:
    """Render category & featured filter links as branded Faststrap button toggle group."""
    categories = list_project_categories()
    category_buttons = [
        A(
            label,
            href=f"/projects?category={item_slug}&featured={'1' if featured_only else '0'}&search={search}",
            aria_label=f"Category filter: {label}",
            cls=f"btn admin-toggle-btn{' active' if item_slug == category else ''}",
        )
        for item_slug, label in categories
    ]
    featured_button = A(
        Icon("star-fill" if featured_only else "star", cls="me-1"),
        "Featured only",
        href=f"/projects?category={category}&featured={'0' if featured_only else '1'}&search={search}",
        aria_label="Toggle featured projects only",
        cls=f"btn admin-toggle-btn{' active' if featured_only else ''}",
    )
    return Div(
        Div(*category_buttons, cls="admin-filter-toggle-group flex-wrap me-2 mb-2"),
        Div(featured_button, cls="admin-filter-toggle-group mb-2"),
        cls="d-flex flex-wrap align-items-center mb-3",
    )


def _editor_form(selected, *, category: str, featured_only: bool, search: str) -> Form:
    writable = service_role_is_configured()
    category_options = list_project_categories()[1:]
    selected_category = selected.category if selected else ""
    return Form(
        Fieldset(
        Input(type="hidden", name="original_slug", value=selected.slug if selected else ""),
        Input(type="hidden", name="current_category", value=category),
        Input(type="hidden", name="current_featured", value="1" if featured_only else "0"),
        Input(type="hidden", name="current_search", value=search),
        FormSection(
            Row(
                Col(floating_field("Title", "title", selected.title if selected else "", placeholder="Project title", required=True), span=12, md=8),
                Col(floating_field("Slug", "slug", selected.slug if selected else "", placeholder="project-slug", required=True), span=12, md=4, cls="mt-3 mt-md-0"),
                cls="g-3",
            ),
            Div(
                Label("Category", cls="admin-form-label"),
                Select(
                    Option("Choose category", value=""),
                    *[
                        Option(label, value=value, selected=value == selected_category)
                        for value, label in category_options
                    ],
                    name="category",
                    cls="form-select admin-form-control",
                    id="project-category-select",
                ),
                Div(
                    Button("+ New Category", type="button", cls="btn admin-muted-btn btn-sm",
                           data_bs_toggle="modal", data_bs_target="#category-create-modal"),
                    cls="mt-2",
                ),
                cls="admin-form-group",
            ),
            title="Project details",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            media_picker_field("Project image", "image_url", selected.image if selected else ""),
            floating_field("Image description (alt text)", "image_alt", selected.image_alt if selected else "", placeholder="Describe what the project image shows"),
            textarea_field("Summary", "summary", selected.summary if selected else "", rows=3, required=True, placeholder="Short public-facing project summary"),
            textarea_field("Narrative", "narrative", selected.narrative if selected else "", rows=6, required=True, placeholder="Longer case-study narrative"),
            floating_field("Tech Stack", "tech_stack", ", ".join(selected.tech) if selected else "", placeholder="Python, FastAPI, PostgreSQL"),
            floating_field("GitHub repository URL", "github_url", selected.github_url if selected else "", input_type="url", placeholder="https://github.com/owner/project"),
            floating_field("Live demo URL", "live_url", selected.live_url if selected else "", input_type="url", placeholder="https://example.com"),
            title="Public story and media",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            Div(
                Div(
                    Input(
                        type="file",
                        id="project-image-file-input",
                        name="image_file",
                        accept="image/*",
                        hx_post="/projects/upload-image",
                        hx_encoding="multipart/form-data",
                        hx_target="#project-image-upload-result",
                        hx_swap="innerHTML",
                        cls="form-control admin-form-control w-100",
                    ),
                    cls="d-flex flex-wrap align-items-center gap-2",
                ),
                Div(id="project-image-upload-result", cls="mt-2"),
                P("Upload a new image; the picker above selects an existing one.", cls="admin-module-copy mt-2 mb-0"),
                cls="admin-detail-block",
            ),
            title="Image upload",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            Div(
                Label(
                    Input(type="checkbox", name="featured", checked=(selected.featured if selected else False), cls="form-check-input admin-check-input"),
                    Span("Featured on key discovery surfaces", cls="admin-check-label"),
                    cls="admin-check-row",
                ),
                Label(
                    Input(type="checkbox", name="published", checked=(selected.published if selected else False), cls="form-check-input admin-check-input"),
                    Span("Published and visible publicly", cls="admin-check-label"),
                    cls="admin-check-row",
                ),
                cls="admin-check-grid",
            ),
            title="Visibility",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        disabled=not writable,
        cls="admin-project-editor-fields border-0 p-0 m-0",
        ),
        Div(
            loading_action_button("Save Project", endpoint="/projects/save", target="#project-save-result", disabled=not writable),
            Span("Live sync enabled" if writable else "Preview only · Add the service-role key to enable saving", cls="admin-save-note"),
            cls="admin-form-actions mt-4",
        ),
        Div(id="project-save-result", cls="mt-3"),
        action="/projects/save",
        method="post",
        hx_post="/projects/save",
        hx_target="#project-save-result",
        hx_swap="innerHTML",
        cls="admin-project-form",
        **{"data-write-enabled": str(writable).lower()},
    )


def _category_create_modal() -> Modal:
    return Modal(
        Form(
            floating_field("Category Name", "new_category_name", "", placeholder="e.g. Data Science"),
            Div(
                Button("Create Category", type="submit", cls="btn admin-module-btn"),
                Button("Cancel", type="button", cls="btn admin-muted-btn", data_bs_dismiss="modal"),
                cls="d-flex gap-2 justify-content-end mt-3",
            ),
            hx_post="/projects/category/create",
            hx_target="#project-category-select",
            hx_swap="outerHTML",
            cls="admin-settings-form",
            **{"hx-on::after-request": "if(event.detail.successful){let m=document.getElementById('category-create-modal');let btn=m.querySelector('[data-bs-dismiss=modal]');if(btn)btn.click();}"},
        ),
        modal_id="category-create-modal",
        title="New Category",
        size="sm",
        centered=True,
    )


def _projects_list_panel(projects, selected, *, category: str, featured_only: bool, search: str, summary) -> Card:
    """Render the project list grid panel — reusable for both full page and live search fragment."""
    toggle_bar = _filter_toggle_buttons(category=category, featured_only=featured_only, search=search)
    search_form = search_filter_bar(
        endpoint="/projects/search",
        placeholder="Search title, slug, or summary (live)",
        search_value=search,
        hidden_fields={
            "category": category,
            "featured": "1" if featured_only else "0",
        },
        form_cls="admin-search-form admin-filter-bar mb-4",
        hx_target="#projects-list-panel",
        hx_swap="outerHTML",
        mode="auto",
    )
    return Card(
        Div(
            Div(
                Div(
                    H2("Project Records", cls="admin-section-title"),
                    P("Browse, search, and inspect portfolio case studies. Click any record to edit or preview.", cls="admin-module-copy mb-0"),
                ),
                Div(
                    A(
                        Icon("plus-lg", cls="me-1"),
                        Span("New Project"),
                        href=f"/projects/edit?new=1&category={category}&featured={'1' if featured_only else '0'}&search={search}",
                        cls="btn admin-module-btn",
                    ),
                    A(
                        Icon("folder2-open", cls="me-1"),
                        Span("Media Library"),
                        href="/media?kind=image",
                        cls="btn admin-muted-btn",
                    ),
                    cls="d-flex flex-wrap gap-2 mt-3 mt-md-0",
                ),
                cls="d-flex flex-column flex-md-row justify-content-between align-items-start align-items-md-center gap-3 mb-4",
            ),
            toggle_bar,
            search_form,
            Row(
                *[
                    Col(
                        _project_card(
                            item,
                            selected=bool(selected and item.slug == selected.slug),
                            category=category,
                            featured_only=featured_only,
                            search=search,
                        ),
                        span=12,
                        md=6,
                        lg=4,
                    )
                    for item in projects
                ],
                cls="g-4",
            )
            if projects
            else EmptyState(
                icon="kanban",
                title="No projects found" if summary.total > 0 else "No portfolio projects yet",
                description="Try adjusting your category filter, turning off featured-only view, or clearing your search term.",
                action=A(
                    Icon("plus-lg", cls="me-1"),
                    "Create Project",
                    href="/projects/edit?new=1",
                    cls="btn admin-module-btn mt-3",
                ),
                cls="py-5",
            ),
            cls="admin-panel-stack",
        ),
        id="projects-list-panel",
        cls="admin-surface-card h-100",
    )


def projects_page(*, category: str = "all", featured: str = "0", search: str = "", slug: str = "") -> tuple:
    featured_only = featured == "1"
    projects, source, source_error = list_projects(category=category, featured_only=featured_only, search=search, include_source=True)
    summary = get_project_workspace_summary()
    selected = next((item for item in projects if item.slug == slug), None)
    if selected is None and projects:
        selected = projects[0]
    selected_slug = selected.slug if selected else ""

    def projects_href(*, next_category=category, next_featured=featured, next_search=search, next_slug=selected_slug):
        return "/projects?" + urlencode({
            "category": next_category,
            "featured": next_featured,
            "search": next_search,
            "slug": next_slug,
        })

    category_filter = Div(
        *[
            A(
                label,
                href=projects_href(next_category=value),
                hx_get=projects_href(next_category=value),
                hx_target="body",
                hx_swap="innerHTML",
                hx_push_url="true",
                cls=f"btn admin-toggle-btn{' active' if value == category else ''}",
            )
            for value, label in list_project_categories()
        ],
        A(
            Icon("star-fill" if featured_only else "star", cls="me-1"),
            "Featured only",
            href=projects_href(next_featured="0" if featured_only else "1"),
            hx_get=projects_href(next_featured="0" if featured_only else "1"),
            hx_target="body",
            hx_swap="innerHTML",
            hx_push_url="true",
            aria_label="Toggle featured projects only",
            cls=f"btn admin-toggle-btn{' active' if featured_only else ''}",
        ),
        cls="admin-filter-toggle-group flex-wrap mb-3",
    )
    search_form = search_filter_bar(
        endpoint="/projects",
        placeholder="Search project title, client-facing summary, or slug",
        search_value=search,
        hidden_fields={"category": category, "featured": featured, "slug": selected_slug},
        form_cls="admin-search-form admin-filter-bar mb-3",
        hx_target="body",
        hx_swap="innerHTML",
        push_url=True,
    )

    project_rows = []
    for project in projects:
        row_href = projects_href(next_slug=project.slug)
        project_rows.append(
            A(
                Div(
                    Div(
                        H3(project.title, cls="admin-workspace-item-title"),
                        P(project.category.replace("-", " ").title(), cls="admin-workspace-item-client mb-0"),
                        cls="min-w-0",
                    ),
                    Badge("Published" if project.published else "Draft", cls=f"admin-workspace-status {'admin-workspace-status-success' if project.published else 'admin-workspace-status-secondary'}"),
                    cls="d-flex justify-content-between align-items-start gap-2",
                ),
                Div(
                    Span("Featured" if project.featured else "Standard", cls="admin-workspace-item-stage"),
                    Span(", ".join(project.tech[:3]) or "No tech tags", cls="admin-workspace-item-date"),
                    cls="d-flex justify-content-between align-items-center gap-2 mt-2",
                ),
                href=row_href,
                hx_get=row_href,
                hx_target="body",
                hx_swap="innerHTML",
                hx_push_url="true",
                aria_current="true" if selected_slug == project.slug else None,
                cls=f"admin-workspace-item{' is-selected' if selected_slug == project.slug else ''}",
            )
        )

    list_panel = Div(
        Div(
            Div(
                H2("Portfolio projects", cls="admin-subsection-title mb-0"),
                Span(f"{len(projects)} shown · {source.replace('_', ' ')}", cls="admin-workspace-item-count"),
                cls="d-flex justify-content-between align-items-center gap-2 mb-2",
            ),
            status_alert("Local portfolio seed data", "These records are local examples; saving is disabled until Supabase write access is configured.", "warning") if source == "local" else "",
            status_alert("Supabase project data unavailable", source_error or "Project records could not be loaded.", "warning" if source == "supabase_unavailable" else "danger") if source in {"supabase_unavailable", "supabase_error"} else "",
            Div(*project_rows, cls="admin-workspace-list") if project_rows else EmptyState(
                icon="kanban",
                title="No projects match this view",
                description="Adjust the category, featured filter, or search; create a project if the list is empty.",
                action=A("Create Project", href="/projects/edit?new=1", cls="btn admin-module-btn mt-3"),
                cls="py-4",
            ),
            cls="admin-panel-stack",
        ),
        cls="admin-surface-card admin-workspace-list-panel h-100",
    )

    if selected:
        project_detail = Div(
            Div(
                Div(
                    Span("PORTFOLIO PROJECT", cls="admin-kicker"),
                    H2(selected.title, cls="admin-section-title mb-1"),
                    P(selected.summary, cls="admin-module-copy mb-0"),
                    cls="min-w-0",
                ),
                Div(
                    Badge(selected.category.replace("-", " ").title(), cls="admin-workspace-status admin-workspace-status-info"),
                    Badge("Featured" if selected.featured else "Not featured", cls="admin-workspace-status admin-workspace-status-warning" if selected.featured else "admin-workspace-status-secondary"),
                    Badge("Published" if selected.published else "Draft", cls="admin-workspace-status admin-workspace-status-success" if selected.published else "admin-workspace-status-secondary"),
                    cls="d-flex flex-wrap gap-2 mt-3",
                ),
                Div(
                    A("Open focused editor", href=f"/projects/edit?slug={selected.slug}", cls="btn admin-muted-btn btn-sm"),
                    A("Media Library", href="/media?kind=image", cls="btn admin-muted-btn btn-sm"),
                    cls="d-flex flex-wrap gap-2 mt-3",
                ),
                cls="admin-workspace-detail-head",
            ),
            Div(
                H3("Edit project", cls="admin-subsection-title"),
                _editor_form(selected, category=category, featured_only=featured_only, search=search),
                _category_create_modal(),
                cls="admin-panel-stack",
            ),
            cls="admin-surface-card admin-workspace-detail h-100",
        )
    else:
        project_detail = Div(
            EmptyState(
                icon="kanban",
                title="Select a project to edit",
                description="Choose a portfolio record from the list, or create a new project.",
                action=A("Create Project", href="/projects/edit?new=1", cls="btn admin-module-btn mt-3"),
                cls="py-5",
            ),
            cls="admin-surface-card admin-workspace-detail h-100",
        )

    workspace = Row(
        Col(list_panel, span=12, lg=4),
        Col(project_detail, span=12, lg=8),
        cls="g-4 align-items-start",
    )

    return (
        *SEO(robots="noindex, nofollow",
            title=f"{settings.app_name} | Projects",
            description="Projects workspace for managing portfolio case studies and publishing details.",
            url=f"{settings.base_url}/projects",
        ),
        *page_frame(
            Div(
                Div(
                    Div(
                        H2("Portfolio projects", cls="admin-section-title mb-1"),
                P(f"{summary.total} records · {summary.featured} featured · {summary.categories} categories · Source: {source.replace('_', ' ')}", cls="admin-module-copy mb-0"),
                    ),
                    A(Icon("plus-lg", cls="me-1"), "New Project", href="/projects/edit?new=1", cls="btn admin-module-btn"),
                    cls="d-flex flex-column flex-md-row justify-content-between align-items-start align-items-md-center gap-3 mb-3",
                ),
                category_filter,
                search_form,
                workspace,
            ),
            current="/projects",
            title="Projects",
        ),
    )


def project_edit_page(*, slug: str = "", category: str = "all", featured: str = "0", search: str = "", new: str = "") -> tuple:
    """Dedicated Project Editor Page — Back link, visual hero snapshot card, progress gauges, full editor form."""
    featured_only = featured == "1"
    creating_new = new == "1"
    selected = None if creating_new else get_project(slug)
    summary = get_project_workspace_summary()

    page_heading = "Create New Project" if creating_new else f"Edit Project: {selected.title if selected else 'Not Found'}"

    back_link = A(
        Icon("arrow-left", cls="me-2"),
        "Back to Projects Workspace",
        Spinner(size="sm", cls="admin-back-spinner ms-2"),
        href="/projects",
        hx_get="/projects",
        hx_target="body",
        hx_swap="innerHTML",
        hx_push_url="true",
        hx_indicator="#projects-back-link",
        id="projects-back-link",
        cls="admin-back-link mb-3",
    )

    if not creating_new and not selected:
        editor_panel = Card(
            EmptyState(
                icon="kanban",
                title="Project not found",
                description=f"No portfolio project matches slug '{slug}'.",
                action=A("Back to Projects", href="/projects", cls="btn admin-module-btn mt-3"),
                cls="py-5",
            ),
            cls="admin-surface-card h-100",
        )
        return (
            *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | Project Not Found", url=f"{settings.base_url}/projects/edit"),
            *page_frame(back_link, editor_panel, current="/projects", title="Project Not Found"),
        )

    # Hero Visual Snapshot Card (Left Column)
    if selected:
        snapshot_card = Card(
            Div(
                Div(
                    Img(
                        src=_project_image_url(selected.image),
                        alt=selected.image_alt or selected.title,
                        cls="admin-hero-preview-img rounded-top",
                        width=1200,
                        height=750,
                        loading="lazy",
                    ),
                    cls="position-relative mb-3",
                ),
                Div(
                    Div(
                        Badge(selected.category.replace("-", " ").title(), cls="text-bg-secondary me-2"),
                        Badge("Featured", cls="text-bg-info me-2") if selected.featured else "",
                        Badge("Published", cls="text-bg-success") if selected.published else Badge("Draft", cls="text-bg-secondary"),
                        cls="d-flex flex-wrap gap-1 mb-2",
                    ),
                    H3(selected.title, cls="admin-section-title mb-2"),
                    P(selected.summary, cls="admin-module-copy mb-4"),
                    # Metadata Compact Badges
                    Div(
                        H3("Content Metadata", cls="admin-subsection-title mb-2"),
                        Div(
                            Div(Span("Slug", cls="admin-field-label"), Strong(selected.slug, cls="text-break")),
                            Div(Span("Category", cls="admin-field-label"), Strong(selected.category.replace("-", " ").title())),
                            Div(
                                Span("Source", cls="admin-field-label"),
                                Badge(summary.source, cls="text-bg-secondary admin-badge-sm ms-2"),
                            ),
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
        # A blank preview cannot help create a record; keep the mobile workflow
        # focused on the actual fields and save action.
        snapshot_card = ""

    # Form Panel (Right Column)
    form_panel = Card(
        Div(
            H3("Project Editor", cls="admin-subsection-title"),
            A("Preview Public Project", href=f"{public_site_url(brand_profile()).rstrip('/')}/project/{selected.slug}", target="_blank", rel="noreferrer", cls="btn admin-muted-btn mb-3") if selected and selected.published else "",
            _editor_form(selected, category=category, featured_only=featured_only, search=search),
            _category_create_modal(),
            cls="admin-panel-stack",
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card h-100"],
    )

    return (
        *SEO(robots="noindex, nofollow",
            title=f"{settings.app_name} | {page_heading}",
            description="Edit portfolio project record and publishing details.",
            url=f"{settings.base_url}/projects/edit",
        ),
        *page_frame(
            back_link,
            Row(
                Col(snapshot_card, span=12, lg=5) if selected else "",
                Col(form_panel, span=12, lg=7) if selected else Col(form_panel, span=12),
                cls="g-4",
            ),
            current="/projects",
            title="Edit Project" if not creating_new else "New Project",
        ),
    )
