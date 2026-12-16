"""Repository boundary for project workspace data."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from app.config import settings
from app.domain.models import AdminProject, ProjectSaveResult, ProjectWorkspaceSummary
from app.infrastructure.supabase_client import service_role_is_configured

DEFAULT_PROJECT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("ai-ml", "AI / ML"),
    ("web-app", "Web App"),
    ("dashboard", "Dashboard"),
    ("automation", "Automation"),
    ("portfolio", "Portfolio"),
)


def _rest_headers(*, use_service_role: bool = False, prefer: str | None = None) -> dict[str, str]:
    key = settings.supabase_service_role_key if use_service_role else settings.supabase_anon_key
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _rest_request(
    method: str,
    path: str,
    *,
    params: dict[str, str] | None = None,
    payload: object | None = None,
    use_service_role: bool = False,
    prefer: str | None = None,
) -> object:
    query = f"?{urlencode(params)}" if params else ""
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/{path}{query}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, method=method, headers=_rest_headers(use_service_role=use_service_role, prefer=prefer))
    with urlopen(request, timeout=20) as response:
        raw = response.read()
        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))


def _project_from_supabase(item: dict) -> AdminProject:
    tech_items = item.get("project_tech_stack") or []
    ordered_tech = tuple(
        row["label"]
        for row in sorted(tech_items, key=lambda row: row.get("sort_order", 100))
        if row.get("label")
    )
    return AdminProject(
        slug=item["slug"],
        title=item["title"],
        category=item["category"],
        summary=item["summary"],
        narrative=item["narrative"],
        tech=ordered_tech,
        image=item.get("image_url") or "",
        complexity=int(item.get("complexity") or 0),
        satisfaction=int(item.get("satisfaction") or 0),
        featured=bool(item.get("featured")),
        published=bool(item.get("published")),
        source="supabase",
        github_url=item.get("github_url") or "",
        live_url=item.get("live_url") or "",
        image_alt=item.get("image_alt") or "",
    )


def _load_supabase_projects() -> tuple[AdminProject, ...]:
    rows = _rest_request(
        "GET",
        "projects",
        params={
            "select": "slug,title,category,summary,narrative,image_url,github_url,live_url,image_alt,complexity,satisfaction,featured,published,sort_order,project_tech_stack(label,sort_order)",
            "order": "sort_order.asc",
        },
        use_service_role=True,
    )
    if not isinstance(rows, list):
        return ()
    return tuple(_project_from_supabase(row) for row in rows)


def _load_projects(*, include_source: bool = False):
    if service_role_is_configured():
        try:
            items = _load_supabase_projects()
            return (items, "supabase", "") if include_source else items
        except Exception as exc:
            return ((), "supabase_error", str(exc)) if include_source else ()
    error = "Supabase service-role access is not configured."
    return ((), "supabase_unavailable", error) if include_source else ()


def list_projects(*, category: str = "all", featured_only: bool = False, search: str = "", include_source: bool = False):
    items, source, error = _load_projects(include_source=True)
    if category != "all":
        items = tuple(item for item in items if item.category == category)
    if featured_only:
        items = tuple(item for item in items if item.featured)
    if search.strip():
        query = search.strip().lower()
        items = tuple(
            item
            for item in items
            if query in item.title.lower() or query in item.summary.lower() or query in item.slug.lower()
        )
    return (items, source, error) if include_source else items


def get_project(slug: str) -> AdminProject | None:
    for item in _load_projects():
        if item.slug == slug:
            return item
    return None


def list_project_categories() -> tuple[tuple[str, str], ...]:
    items = _load_projects()
    seen: list[str] = []
    for item in items:
        if item.category not in seen:
            seen.append(item.category)
    categories = tuple((slug, slug.replace("-", " ").title()) for slug in seen)
    if not categories and not service_role_is_configured():
        categories = DEFAULT_PROJECT_CATEGORIES
    return (("all", "All"),) + categories


def get_project_workspace_summary() -> ProjectWorkspaceSummary:
    items, source, error = _load_projects(include_source=True)
    categories = {item.category for item in items}
    return ProjectWorkspaceSummary(
        total=len(items),
        featured=sum(1 for item in items if item.featured),
        categories=len(categories),
        source=source,
        source_error=error,
    )


def _parse_tech_stack(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _is_http_url(value: str) -> bool:
    if any(character.isspace() for character in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def save_project(
    *,
    original_slug: str,
    slug: str,
    title: str,
    category: str,
    summary: str,
    narrative: str,
    tech_stack: str,
    image_url: str,
    featured: bool,
    published: bool,
    category_custom: str = "",
    github_url: str = "",
    live_url: str = "",
    image_alt: str = "",
) -> ProjectSaveResult:
    resolved_category = (category_custom.strip() or category.strip()).strip()
    if not slug.strip() or not title.strip() or not resolved_category or not summary.strip() or not narrative.strip():
        return ProjectSaveResult(
            success=False,
            tone="warning",
            message="Slug, title, category, summary, and narrative are required before saving.",
            source="Validation",
        )

    if not service_role_is_configured():
        return ProjectSaveResult(
            success=False,
            tone="info",
            message="Supabase write path is not configured yet. Add SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to enable saving.",
            source="Local seed data",
            slug=slug.strip(),
        )

    urls = {"GitHub URL": github_url.strip(), "Live demo URL": live_url.strip()}
    invalid_urls = [
        label
        for label, value in urls.items()
        if value and not _is_http_url(value)
    ]
    if invalid_urls:
        return ProjectSaveResult(
            success=False,
            tone="warning",
            message=f"{', '.join(invalid_urls)} must be a full http:// or https:// URL.",
            source="Validation",
        )

    clean_slug = slug.strip()
    payload = {
        "slug": clean_slug,
        "title": title.strip(),
        "category": resolved_category,
        "summary": summary.strip(),
        "narrative": narrative.strip(),
        "image_url": image_url.strip(),
        "github_url": github_url.strip(),
        "live_url": live_url.strip(),
        "image_alt": image_alt.strip() or title.strip(),
        "featured": featured,
        "published": published,
        "published_at": None,
    }
    if published:
        payload["published_at"] = datetime.now(timezone.utc).isoformat()

    try:
        if original_slug.strip() and original_slug.strip() != clean_slug:
            rows = _rest_request(
                "PATCH",
                "projects",
                params={"slug": f"eq.{quote(original_slug.strip(), safe='')}"},
                payload=payload,
                use_service_role=True,
                prefer="return=representation",
            )
        else:
            rows = _rest_request(
                "POST",
                "projects",
                params={"on_conflict": "slug"},
                payload=payload,
                use_service_role=True,
                prefer="resolution=merge-duplicates,return=representation",
            )
        row = rows[0] if isinstance(rows, list) and rows else None
        if not row or "id" not in row:
            return ProjectSaveResult(
                success=False,
                tone="danger",
                message="Supabase did not return the saved project record.",
                source="Supabase",
                slug=clean_slug,
            )

        project_id = row["id"]
        _rest_request(
            "DELETE",
            "project_tech_stack",
            params={"project_id": f"eq.{quote(project_id, safe='-')}"},
            use_service_role=True,
        )

        tech_items = _parse_tech_stack(tech_stack)
        if tech_items:
            _rest_request(
                "POST",
                "project_tech_stack",
                payload=[
                    {"project_id": project_id, "label": label, "sort_order": index}
                    for index, label in enumerate(tech_items, start=1)
                ],
                use_service_role=True,
                prefer="return=minimal",
            )

        return ProjectSaveResult(
            success=True,
            tone="success",
            message=f"Project '{title.strip()}' saved to Supabase.",
            source="Supabase",
            slug=clean_slug,
        )
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return ProjectSaveResult(
            success=False,
            tone="danger",
            message=f"Supabase rejected the save request. {details or exc.reason}",
            source="Supabase",
            slug=clean_slug,
        )
    except (URLError, TimeoutError, ValueError) as exc:
        return ProjectSaveResult(
            success=False,
            tone="danger",
            message=f"Could not reach Supabase to save this project. {exc}",
            source="Supabase",
            slug=clean_slug,
        )
