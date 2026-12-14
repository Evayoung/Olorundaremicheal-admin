"""Blog routes — workspace page, dedicated edit page, and save handler."""

from __future__ import annotations

from typing import Any

from fasthtml.common import Option, Select

try:
    from ..infrastructure.blog_repository import get_blog_post, get_blog_workspace_summary, list_blog_categories, list_blog_posts, save_blog_post
    from ..presentation.pages.blog_admin import blog_edit_page, blog_save_status_fragment, blog_workspace_page
except ImportError:
    from infrastructure.blog_repository import get_blog_post, get_blog_workspace_summary, list_blog_categories, list_blog_posts, save_blog_post
    from presentation.pages.blog_admin import blog_edit_page, blog_save_status_fragment, blog_workspace_page


def setup_blog_routes(app: Any) -> None:
    @app.get("/blog")
    def blog(category: str = "all", search: str = "", slug: str = "") -> Any:
        return blog_workspace_page(category=category, search=search, slug=slug)

    @app.get("/blog/edit")
    def blog_edit(slug: str = "", category: str = "all", search: str = "", new: str = "") -> Any:
        return blog_edit_page(slug=slug, category=category, search=search, new=new)

    @app.post("/blog/category/create")
    def blog_category_create(new_category_name: str = "") -> Any:
        """HTMX endpoint — returns a refreshed Select element with the new category pre-selected."""
        new_slug = new_category_name.strip().lower().replace(" ", "-")
        if not new_slug:
            return Select(
                Option("Choose category", value=""),
                name="category",
                cls="form-select admin-form-control",
                id="blog-category-select",
            )
        categories = list_blog_categories()[1:]  # skip the "all" sentinel
        return Select(
            Option("Choose category", value=""),
            *[
                Option(label, value=value, selected=(value == new_slug))
                for value, label in categories
            ],
            Option(new_category_name.strip(), value=new_slug, selected=True),
            name="category",
            cls="form-select admin-form-control",
            id="blog-category-select",
        )

    @app.post("/blog/ai-draft")
    def blog_ai_draft(session, ai_blog_prompt: str = "") -> Any:
        import json as _json
        from fasthtml.common import Div, Script
        try:
            from ..infrastructure.ai_draft_repository import generate_blog_draft
        except ImportError:
            from infrastructure.ai_draft_repository import generate_blog_draft

        if not ai_blog_prompt.strip():
            return Div("Enter a topic or rough notes first.", cls="alert alert-warning py-2 mb-0")
        res = generate_blog_draft(context_text=ai_blog_prompt, actor_email=session.get("admin_login_email", ""))
        if not res.success:
            return Div(res.message, cls=f"alert alert-{res.tone} py-2 mb-0")
        data = res.structured or {"content_html": f"<p>{res.draft}</p>"}
        js = Script(f"""
        (() => {{
            const d = {_json.dumps(data)};
            const setVal = (sel, v) => {{ const el = document.querySelector(sel); if (el && v !== undefined && v !== null) el.value = v; }};
            setVal('[name="title"]', d.title);
            setVal('[name="slug"]', d.slug);
            setVal('[name="summary"]', d.summary);
            setVal('[name="tags"]', d.tags);
            setVal('[name="read_minutes"]', d.read_minutes);
            setVal('#blog-content-html', d.content_html);
            const ed = document.querySelector('[data-blog-content-editor]');
            if (ed && d.content_html) ed.innerHTML = d.content_html;
        }})();
        """)
        return Div(Div("AI draft populated into the editor below. Review and save when ready.", cls="alert alert-success py-2 mb-0"), js)

    @app.post("/blog/save")
    def blog_save(
        original_slug: str = "",
        slug: str = "",
        title: str = "",
        category: str = "",
        summary: str = "",
        content_html: str = "",
        image_url: str = "",
        read_minutes: str = "5",
        tags: str = "",
        published: str = "",
    ) -> Any:
        result = save_blog_post(
            original_slug=original_slug,
            slug=slug,
            title=title,
            category=category,
            summary=summary,
            content_html=content_html,
            image_url=image_url,
            read_minutes=read_minutes,
            tags=tags,
            published=bool(published),
        )
        if result.success:
            return blog_save_status_fragment(
                "Blog post saved",
                result.message,
                tone="success",
                slug=result.slug,
                published=bool(published),
            )
        title_text = "Save not completed"
        return blog_save_status_fragment(title_text, result.message, tone=result.tone, slug=result.slug or "", published=bool(published))
