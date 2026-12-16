"""Lightweight HTTP signal-hunting adapters and website signal analyzer for /leads."""

from __future__ import annotations

import hashlib
import httpx
import httpcore
import json
import os
import re
import ipaddress
import socket
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlencode
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup


_USER_AGENT = "NeoAdminSignalHunter/1.0"
_MAX_HTML_BYTES = 250_000
_PROJECT_WORK_RE = re.compile(r"\b(contract(?:or|ing)?|freelance|consult(?:ant|ing)|fractional|project[- ]based|fixed[- ]term|temporary)\b", re.I)


def _public_http_url(value: str) -> tuple[str, tuple[str, ...]]:
    """Return a URL and validated public IPs to which the request may be pinned."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Website URL is empty")
    url = raw if "://" in raw else f"https://{raw}"
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public HTTP or HTTPS website URLs are supported")
    if parsed.username or parsed.password:
        raise ValueError("Website URLs must not contain embedded credentials")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("Private or local website addresses are not allowed")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)]
        except (OSError, ValueError) as exc:
            raise ValueError("Website host could not be resolved") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private or local website addresses are not allowed")
    return url, tuple(str(address) for address in addresses)


def _fetch_public_website(value: str, *, timeout: float = 5, max_redirects: int = 1) -> tuple[str, bytes]:
    """Fetch a bounded page while pinning the socket to its validated public IP."""
    current_url = value
    for _ in range(max_redirects + 1):
        current_url, addresses = _public_http_url(current_url)
        last_error: Exception | None = None
        for address in addresses:
            try:
                backend = _PinnedNetworkBackend(address)
                transport = httpx.HTTPTransport(trust_env=False, retries=0)
                # httpx's transport creates the pool internally; replace it with a pool
                # using a backend fixed to this already-validated address.
                transport._pool.close()
                transport._pool = httpcore.ConnectionPool(network_backend=backend)
                with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, transport=transport) as client:
                    with client.stream("GET", current_url, headers={"User-Agent": _USER_AGENT}) as response:
                        if response.is_redirect:
                            location = response.headers.get("location")
                            if not location:
                                raise ValueError("Website returned a redirect without a destination")
                            current_url = urljoin(current_url, location)
                            break
                        response.raise_for_status()
                        body = bytearray()
                        for chunk in response.iter_bytes():
                            body.extend(chunk[: max(0, _MAX_HTML_BYTES - len(body))])
                            if len(body) >= _MAX_HTML_BYTES:
                                break
                        return current_url, bytes(body)
            except httpx.TransportError as exc:
                last_error = exc
        else:
            if last_error:
                raise last_error
            raise ValueError("No public website address was available")
    raise ValueError("Website redirected more than the allowed number of times")


class _PinnedNetworkBackend(httpcore.NetworkBackend):
    """httpcore backend that ignores later DNS and dials one validated IP only."""

    def __init__(self, address: str):
        self.address = address
        self.backend = httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        return self.backend.connect_tcp(self.address, port, timeout, local_address, socket_options)

    def connect_unix_socket(self, path, timeout=None, socket_options=None):
        return self.backend.connect_unix_socket(path, timeout, socket_options)

    def sleep(self, seconds):
        return self.backend.sleep(seconds)

SOURCE_LABELS = {
    "remotive": "Remotive (Remote Tech)",
    "remoteok": "RemoteOK (Global Remote)",
    "hn_freelance": "Hacker News (Hiring / Freelance)",
    "github": "GitHub (Open Help / Startups)",
    "google_places": "Google Places (Local & Foreign Biz)",
    "manual": "Manual Entry",
}


def _external_key(source_type: str, unique_part: str) -> str:
    digest = hashlib.sha256(f"{source_type}:{unique_part.strip().lower()}".encode("utf-8")).hexdigest()[:24]
    return f"{source_type}_{digest}"


def _is_project_work(text: str) -> bool:
    """Keep employment feeds focused on explicit external or temporary engagements."""
    return bool(_PROJECT_WORK_RE.search(text or ""))


def _fetch_json(url: str, *, method: str = "GET", payload: dict | None = None, headers: dict[str, str] | None = None, timeout: int = 15) -> Any:
    hdrs = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = Request(url, data=data, method=method, headers=hdrs)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8", errors="replace"))


def analyze_website_signals(website: str, *, rating: float | None = None, review_count: int | None = None) -> tuple[int, list[dict[str, str]]]:
    """Inspect a prospect's website/online presence and return (score 0-100, signals[])."""
    signals: list[dict[str, str]] = []
    score = 0
    url = (website or "").strip()

    if not url:
        signals.append({
            "type": "NO_WEBSITE",
            "label": "No website URL recorded",
            "evidence": "No website URL was supplied; this is missing information, not a measured website defect.",
        })
    else:
        try:
            url, _address = _public_http_url(url)
        except ValueError as exc:
            return 35, [{"type": "UNSAFE_OR_INVALID_WEBSITE", "label": "Website not scanned", "evidence": str(exc)}]
        if url.startswith("http://"):
            score += 20
            signals.append({
                "type": "NO_HTTPS",
                "label": "No HTTPS",
                "evidence": f"Website uses insecure HTTP ({url}).",
            })
        try:
            url, body = _fetch_public_website(url)
            html = body.decode("utf-8", errors="replace")
            soup = BeautifulSoup(html, "html.parser")
            viewport = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
            if not viewport:
                score += 20
                signals.append({
                    "type": "NOT_MOBILE_FRIENDLY",
                    "label": "Missing mobile viewport",
                    "evidence": "No <meta name='viewport'> tag detected; likely poor mobile experience.",
                })
            cta_terms = re.compile(r"\b(contact|book|schedule|appointment|consultation|whatsapp|call us|get in touch)\b", re.I)
            action_terms = re.compile(r"(wa\.me/|whatsapp|calendly|booking|appointment|contact)", re.I)
            has_contact_action = False
            for node in soup.find_all(["a", "button", "form"]):
                text = node.get_text(" ", strip=True)
                action = str(node.get("href") or node.get("action") or "").strip()
                actionable = bool(action) or (node.name == "form" and bool(node.find(["button", "input"])))
                if actionable and (cta_terms.search(text) or action_terms.search(action)):
                    has_contact_action = True
                    break
            if not has_contact_action:
                score += 15
                signals.append({
                    "type": "NO_CONVERSION_CTA",
                    "label": "No clear contact action detected",
                    "evidence": "No linked contact, booking, or WhatsApp action was detected in the fetched HTML; review manually, since some sites render actions with JavaScript.",
                })
            text_len = len(soup.get_text(" ", strip=True))
            # Sparse initial HTML is not enough to call a site thin: client-rendered
            # applications often place most visible copy behind JavaScript.
            if text_len < 250 and not soup.find("script"):
                score += 8
                signals.append({
                    "type": "THIN_SITE",
                    "label": "Limited text in initial HTML",
                    "evidence": f"Only {text_len} characters of text were present in the fetched HTML. This may miss content rendered after JavaScript runs; review manually.",
                })
        except (HTTPError, URLError, TimeoutError, ValueError, OSError, httpx.HTTPError) as exc:
            score += 35
            signals.append({
                "type": "BROKEN_WEBSITE",
                "label": "Website unreachable / error",
                "evidence": f"Could not load {url}: {exc}",
            })

    if review_count is not None and review_count >= 50:
        if rating is not None and rating < 4.5:
            score += 25
            signals.append({
                "type": "HIGH_REVIEWS_LOW_RATING",
                "label": f"{review_count} reviews · {rating:.1f}★",
                "evidence": "Active customer volume with room to improve digital experience.",
            })
        else:
            score += 15
            signals.append({
                "type": "ESTABLISHED_DEMAND",
                "label": f"{review_count} reviews",
                "evidence": "Proven local demand; likely has budget for a digital upgrade.",
            })

    return min(100, score), signals


def hunt_remotive(query: str = "python", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    params = {"category": "software-dev", "limit": str(max(5, min(limit * 2, 40)))}
    if query.strip():
        params["search"] = query.strip()
    url = f"https://remotive.com/api/remote-jobs?{urlencode(params)}"
    try:
        data = _fetch_json(url)
        jobs = data.get("jobs") or []
        leads = []
        for job in jobs:
            if len(leads) >= limit:
                break
            company = str(job.get("company_name") or "Remote Company").strip()
            title = str(job.get("title") or "Software Role").strip()
            job_url = str(job.get("url") or "").strip()
            loc = str(job.get("candidate_required_location") or "Remote / Global").strip()
            job_type = str(job.get("job_type") or "remote").strip()
            if not _is_project_work(f"{title} {job_type}"):
                continue
            leads.append({
                "source_type": "remotive",
                "external_key": _external_key("remotive", str(job.get("id") or job_url or f"{company}:{title}")),
                "business_name": company,
                "contact_name": "",
                "email": "",
                "phone": "",
                "website": "",
                "source_url": job_url,
                "location": loc,
                "category": f"{title} ({job_type})",
                "signal_score": 0,
                "signals": [{
                    "type": "HIRING_SIGNAL",
                    "label": "Explicit contract / freelance listing",
                    "evidence": f"{title} at {company} ({loc}) — {job_type}.",
                }],
                "notes": f"Salary/Tags: {job.get('salary') or 'Not listed'}",
            })
        return True, f"Fetched {len(leads)} explicit contract/freelance opportunities from Remotive.", leads
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, AttributeError, TypeError) as exc:
        return False, f"Remotive could not be reached: {exc}", []


def hunt_remoteok(query: str = "python", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    url = "https://remoteok.com/api"
    try:
        raw = _fetch_json(url)
        items = [x for x in (raw or []) if isinstance(x, dict) and x.get("position")]
        q = query.strip().lower()
        if q:
            items = [x for x in items if q in f"{x.get('position', '')} {x.get('company', '')} {' '.join(x.get('tags') or [])}".lower()]
        leads = []
        for item in items:
            if len(leads) >= limit:
                break
            company = str(item.get("company") or "RemoteOK Company").strip()
            pos = str(item.get("position") or "Developer").strip()
            tags = " ".join(item.get("tags") or [])
            if not _is_project_work(f"{pos} {tags}"):
                continue
            item_url = str(item.get("url") or "").strip()
            loc = str(item.get("location") or "Worldwide").strip()
            leads.append({
                "source_type": "remoteok",
                "external_key": _external_key("remoteok", str(item.get("id") or item_url or f"{company}:{pos}")),
                "business_name": company,
                "contact_name": "",
                "email": "",
                "phone": "",
                "website": "",
                "source_url": item_url,
                "location": loc,
                "category": pos,
                "signal_score": 0,
                "signals": [{
                    "type": "HIRING_SIGNAL",
                    "label": "Explicit contract / freelance listing",
                    "evidence": f"{pos} at {company} ({loc}).",
                }],
                "notes": f"Tags: {', '.join((item.get('tags') or [])[:6])}",
            })
        return True, f"Fetched {len(leads)} explicit contract/freelance listings from RemoteOK.", leads
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, AttributeError, TypeError) as exc:
        return False, f"RemoteOK could not be reached: {exc}", []


def hunt_hn_freelance(query: str = "freelance", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    q = quote_plus(query.strip() or "freelance")
    url = f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=comment&hitsPerPage={max(5, min(limit, 25))}"
    try:
        data = _fetch_json(url)
        hits = data.get("hits") or []
        leads = []
        for hit in hits:
            if len(leads) >= limit:
                break
            author = str(hit.get("author") or "HN Founder").strip()
            text = BeautifulSoup(str(hit.get("comment_text") or ""), "html.parser").get_text(" ", strip=True)
            if not _is_project_work(text):
                continue
            obj_id = str(hit.get("objectID") or "")
            hn_url = f"https://news.ycombinator.com/item?id={obj_id}" if obj_id else ""
            leads.append({
                "source_type": "hn_freelance",
                "external_key": _external_key("hn_freelance", obj_id or text[:80]),
                "business_name": f"HN Post by {author}",
                "contact_name": author,
                "email": "",
                "phone": "",
                "website": "",
                "source_url": hn_url,
                "location": "Remote / Startup",
                "category": "Founder / Hiring Comment",
                "signal_score": 0,
                "signals": [{
                    "type": "HIRING_SIGNAL",
                    "label": "Public contract / freelance request",
                    "evidence": text[:240],
                }],
                "notes": text[:600],
            })
        return True, f"Fetched {len(leads)} Hacker News posts.", leads
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, AttributeError, TypeError) as exc:
        return False, f"Hacker News API could not be reached: {exc}", []


def hunt_github_help(query: str = "fastapi", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    q = quote_plus(f"{query.strip() or 'fastapi'} help-wanted in:topics")
    url = f"https://api.github.com/search/repositories?q={q}&sort=updated&per_page={max(5, min(limit, 20))}"
    try:
        data = _fetch_json(url)
        items = data.get("items") or []
        leads = []
        for repo in items[:limit]:
            full_name = str(repo.get("full_name") or "").strip()
            html_url = str(repo.get("html_url") or "").strip()
            homepage = str(repo.get("homepage") or "").strip()
            desc = str(repo.get("description") or "").strip()
            owner = (repo.get("owner") or {}).get("login") or ""
            leads.append({
                "source_type": "github",
                "external_key": _external_key("github", full_name or html_url),
                "business_name": full_name or "GitHub Project",
                "contact_name": str(owner),
                "email": "",
                "phone": "",
                "website": homepage,
                "source_url": html_url,
                "location": "Global / Open Source",
                "category": str(repo.get("language") or "Software"),
                "signal_score": 0,
                "signals": [{
                    "type": "GITHUB_SIGNAL",
                    "label": "Public repository; buying intent unverified",
                    "evidence": desc[:220] or f"Repository: {full_name}. Review its own issues and funding before considering outreach.",
                }],
                "notes": desc[:500],
            })
        return True, f"Fetched {len(leads)} repositories from GitHub.", leads
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, AttributeError, TypeError) as exc:
        return False, f"GitHub API could not be reached: {exc}", []


def hunt_google_places(query: str, location: str = "", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    api_key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    if not api_key:
        return False, "GOOGLE_PLACES_API_KEY is not configured in environment variables.", []
    text_query = f"{query.strip()} in {location.strip()}".strip() if location.strip() else query.strip()
    if not text_query:
        return False, "Enter a business niche and city/country for Google Places.", []
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.nationalPhoneNumber,places.websiteUri,places.googleMapsUri,places.rating,places.userRatingCount,places.primaryTypeDisplayName",
    }
    try:
        # Each website scan is a blocking outbound fetch with redirect checks.
        # Bound per-request work so a Places hunt stays within serverless limits.
        limit = min(4, max(1, limit))
        data = _fetch_json(url, method="POST", payload={"textQuery": text_query, "maxResultCount": min(20, max(5, limit))}, headers=headers)
        places = data.get("places") or []
        leads = []
        for p in places[:limit]:
            name = str((p.get("displayName") or {}).get("text") or "Local Business").strip()
            website = str(p.get("websiteUri") or "").strip()
            rating = p.get("rating")
            rev_count = p.get("userRatingCount")
            score, signals = analyze_website_signals(website, rating=float(rating) if rating is not None else None, review_count=int(rev_count) if rev_count is not None else None)
            leads.append({
                "source_type": "google_places",
                "external_key": _external_key("google_places", str(p.get("id") or f"{name}:{p.get('formattedAddress', '')}")),
                "business_name": name,
                "contact_name": "",
                "email": "",
                "phone": str(p.get("nationalPhoneNumber") or "").strip(),
                "website": website,
                "source_url": str(p.get("googleMapsUri") or "").strip(),
                "location": str(p.get("formattedAddress") or location).strip(),
                "category": str((p.get("primaryTypeDisplayName") or {}).get("text") or query).strip(),
                "signal_score": score,
                "signals": signals,
                "notes": f"Google rating: {rating or '-'} ({rev_count or 0} reviews)",
            })
        message = f"Fetched and scored {len(leads)} businesses from Google Places."
        if len(places) > limit:
            message += " Limited to four per hunt to keep website checks within request time limits."
        return True, message, leads
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, AttributeError, TypeError) as exc:
        return False, f"Google Places API error: {exc}", []


def run_signal_hunt(source_type: str, query: str = "", location: str = "", *, limit: int = 12) -> tuple[bool, str, list[dict[str, Any]]]:
    if source_type == "remotive":
        return hunt_remotive(query, limit=limit)
    if source_type == "remoteok":
        return hunt_remoteok(query, limit=limit)
    if source_type == "hn_freelance":
        return hunt_hn_freelance(query, limit=limit)
    if source_type == "github":
        return hunt_github_help(query, limit=limit)
    if source_type == "google_places":
        return hunt_google_places(query, location=location, limit=limit)
    return False, f"Unsupported signal source '{source_type}'.", []
