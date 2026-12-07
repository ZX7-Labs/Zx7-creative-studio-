"""Read-only research connectors for genuinely open creative discovery.

License metadata is a *lead*, never ownership or permission to import media.
No downloading assets, scraping websites, automatic creative decisions or paid API.
Every network invocation requires the BODY's explicit 'network' access grant.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
from time import monotonic, sleep
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.client import HTTPException
from threading import Lock


REFERENCE_LANGUAGE_PATTERN = r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,3}"
ASSET_RESEARCH_MEDIA = ("image", "audio", "video", "3d", "texture", "hdri")
# Fixed, host-installed source capabilities; omission preserves the established
# fallback order. A named provider never silently queries a different service.
_ASSET_PROVIDER_MEDIA = {
    "openverse": ("image", "audio"),
    "art_institute_chicago": ("image",),
    "cleveland_museum": ("image",),
    "sfxmint_free_library": ("audio",),
    "wikimedia_commons": ("image", "audio", "video"),
    "poly_haven": ("3d", "texture", "hdri"),
    "ambientcg": ("3d", "texture", "hdri"),
}
ASSET_RESEARCH_PROVIDERS = tuple(_ASSET_PROVIDER_MEDIA)
STUDY_RESEARCH_PROVIDERS = ("auto", "crossref", "europe_pmc", "pubmed")
_AUTO_STUDY_PROVIDERS = ("crossref", "europe_pmc", "pubmed")
REFERENCE_RESEARCH_PROVIDERS = ("wikipedia", "searxng", "nasa_archive")
_DEFAULT_ASSET_PROVIDERS = {
    "image": ("openverse", "art_institute_chicago", "wikimedia_commons"),
    "audio": ("openverse", "sfxmint_free_library", "wikimedia_commons"),
    "video": ("wikimedia_commons",),
    "3d": ("poly_haven", "ambientcg"),
    "texture": ("poly_haven", "ambientcg"),
    "hdri": ("poly_haven", "ambientcg"),
}
_WIKIPEDIA_HOST = re.compile(r"([a-z]{2,8}(?:-[a-z0-9]{1,8}){0,3})\.wikipedia\.org")
_WIKIMEDIA_SITE_MATRIX = "https://meta.wikimedia.org/w/api.php"
_NCBI_REQUEST_LOCK = Lock()
_NCBI_NEXT_REQUEST_AT = 0.0


class CreativeResearchError(ValueError):
    """Rejected request, untrusted response or unavailable free provider."""


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _plain(value, max_chars=240):
    if not isinstance(value, str):
        return ""
    parser = _Text()
    parser.feed(value[:max_chars * 8])
    parser.close()
    return " ".join("".join(parser.parts).split())[:max_chars]


def _public_https(value):
    """Untrusted provider links are presented only; never fetched automatically."""
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        uri = urllib.parse.urlsplit(value)
        host = uri.hostname
        if uri.scheme != "https" or not host or uri.username or uri.password:
            return None
        # URL parsers and browsers accept loopback spellings that
        # ipaddress.ip_address() alone does not parse: 127.1, octal/hex
        # IPv4, and a trailing DNS root dot. These are references only,
        # but must never be advertised to a creative model as public links.
        if "%" in host:
            return None
        hostname = host.rstrip(".").encode("idna").decode("ascii").lower()
        if (not hostname or hostname == "localhost" or
                hostname.endswith((".local", ".internal"))):
            return None
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            try:
                # inet_aton normalizes legacy numeric IPv4 forms without
                # resolving DNS or contacting an attacker-controlled host.
                address = ipaddress.IPv4Address(socket.inet_aton(hostname))
            except (OSError, ValueError):
                if "." not in hostname or ".." in hostname:
                    return None
                address = None
        if address is not None and not address.is_global:
            return None
        return value
    except ValueError:
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_searxng_url(value):
    """Accept a host-configured literal loopback service and canonicalize its base."""
    if value is None:
        return None
    match = re.fullmatch(r"http://(127\.0\.0\.1|\[::1\]):([0-9]{1,5})/?", value,
                         flags=re.IGNORECASE) if isinstance(value, str) else None
    if match is None or not 1 <= int(match[2]) <= 65535:
        raise CreativeResearchError("SearXNG requires a literal loopback HTTP base with an explicit port")
    return f"http://{match[1]}:{int(match[2])}"


def _public_api_json(url):
    """Validate fixed public HTTPS providers before using the JSON transport."""
    hosts = {"api.openverse.org", "api.crossref.org", "commons.wikimedia.org",
             "api.artic.edu", "sfxmint.com"}
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname
    wikimedia_api = parsed.path == "/w/api.php" and (
        host == "meta.wikimedia.org" or bool(_WIKIPEDIA_HOST.fullmatch(host or "")))
    # Recover previously implemented #189 3D metadata adapters, not an
    # arbitrary provider or download route. Only their documented GET paths.
    specialist_api = (host, parsed.path) in {
        ("api.polyhaven.com", "/search"),
        ("ambientcg.com", "/api/v3/assets"),
        ("openaccess-api.clevelandart.org", "/api/artworks/"),
        ("images-api.nasa.gov", "/search"),
        ("www.ebi.ac.uk", "/europepmc/webservices/rest/search"),
        ("eutils.ncbi.nlm.nih.gov", "/entrez/eutils/esearch.fcgi"),
        ("eutils.ncbi.nlm.nih.gov", "/entrez/eutils/esummary.fcgi"),
    }
    if (parsed.scheme != "https" or parsed.netloc != host or parsed.fragment or
            (host not in hosts and not wikimedia_api and not specialist_api)):
        raise CreativeResearchError("Research request is not an approved free API")
    if host == "eutils.ncbi.nlm.nih.gov":
        # NCBI limits anonymous E-utilities calls to 3 requests per second.
        # Serialize and space local process requests without inventing a key.
        global _NCBI_NEXT_REQUEST_AT
        with _NCBI_REQUEST_LOCK:
            now = monotonic()
            if now < _NCBI_NEXT_REQUEST_AT:
                sleep(_NCBI_NEXT_REQUEST_AT - now)
            _NCBI_NEXT_REQUEST_AT = monotonic() + 0.36
        return _bounded_json_get(url)
    try:
        return _bounded_json_get(url)
    except CreativeResearchError as exc:
        # Only the approved Europe PMC metadata GET is safe to retry.
        # Real 7 Dec 2026 public CI observed 5xx and connection timeouts;
        # this read is idempotent under RFC 9110. Retry the *same* URL once,
        # never a new provider, never a write, never a 429/403/redirect/JSON
        # failure. Respect a server-supplied Retry-After by failing closed
        # instead of issuing an early request or waiting unboundedly.
        cause = exc.__cause__
        timeout = (isinstance(cause, TimeoutError) or
                   (isinstance(cause, urllib.error.URLError) and
                    isinstance(cause.reason, TimeoutError)))
        server_error = (isinstance(cause, urllib.error.HTTPError)
                        and type(cause.code) is int
                        and cause.code in (500, 502, 503, 504))
        headers = cause.headers if server_error else None
        retry_after = headers.get("Retry-After") if headers is not None else None
        approved = (host, parsed.path) == (
            "www.ebi.ac.uk", "/europepmc/webservices/rest/search")
        if not approved or not (timeout or server_error) or retry_after is not None:
            raise
        if server_error:
            # One modest fixed backoff; the overall request budget stays
            # bounded by two existing 10s socket timeouts plus this delay.
            sleep(0.5)
        return _bounded_json_get(url)


def _bounded_json_get(url):
    """Fetch from a caller-validated URL without ambient proxies or redirects."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    request = urllib.request.Request(url, headers={
        "User-Agent": "ZX7-BODY-CreativeResearch/0.1 (https://github.com/ZX7-Labs/Zx7-creative-studio-; metadata-only)",
        "Accept": "application/json"})
    stage = "connect_or_headers"
    try:
        with opener.open(request, timeout=10) as response:
            if response.status != 200:
                raise CreativeResearchError("Research provider returned an unsuccessful status")
            stage = "body_read"
            # A bounded HTTPResponse.read(n) can return a shorter body on
            # premature EOF without raising IncompleteRead. Never parse a
            # valid JSON prefix of an incomplete declared representation.
            declared_length = response.length
            if type(declared_length) is int and declared_length > 1_000_000:
                raise CreativeResearchError("Research metadata exceeds response budget")
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise CreativeResearchError("Research metadata exceeds response budget")
            if type(declared_length) is int and len(raw) != declared_length:
                raise HTTPException("Incomplete research metadata body")
            stage = "json_decode"
            payload = json.loads(raw)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError,
            ValueError, HTTPException, RecursionError) as exc:
        if isinstance(exc, CreativeResearchError):
            raise
        # Never include the provider's response text, redirect location, URL,
        # query, DNS details or arbitrary exception message in the model/log.
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        if isinstance(exc, urllib.error.HTTPError):
            # RFC 9110 / RFC 6585 semantics are enough to distinguish the
            # next diagnostic action, without exposing a server-controlled
            # reason phrase, private URL/query, response headers or body.
            # Classification NEVER changes retry/redirect/provider policy:
            # even 429 and 5xx still fail closed with one request.
            code = exc.code
            if type(code) is int and code in (401, 403):
                kind = "http_denied"
            elif type(code) is int and code == 429:
                kind = "http_rate_limited"
            elif type(code) is int and code == 404:
                kind = "http_not_found"
            elif type(code) is int and 500 <= code <= 599:
                kind = "http_server_error"
            else:
                kind = "http_status"
        elif isinstance(cause, TimeoutError):
            kind = "timeout"
        elif isinstance(cause, socket.gaierror):
            kind = "dns"
        elif stage == "json_decode":
            kind = "invalid_json"
        elif isinstance(cause, HTTPException):
            kind = "http_protocol"
        else:
            kind = "transport"
        raise CreativeResearchError(
            f"Research provider unavailable or returned invalid JSON ({stage}:{kind})") from exc
    if not isinstance(payload, dict):
        raise CreativeResearchError("Research provider did not return a JSON object")
    return payload


def _request_params(base, params):
    return base + "?" + urllib.parse.urlencode(params)


def _check(query, limit):
    if not isinstance(query, str) or not query.strip() or len(query.encode("utf-8")) > 240:
        raise CreativeResearchError("Research query must be 1–240 UTF-8 bytes")
    if type(limit) is not int or not 1 <= limit <= 12:
        raise CreativeResearchError("Research result limit must be between 1 and 12")
    return query.strip()


class CreativeResearch:
    """Creative asset, scholarly, and public reference leads.

    An injected transport supports deterministic offline protocol tests.
    Production transport alone restricts network destinations and response size.
    """

    def __init__(self, fetch_json=None, *, searxng_url=None):
        self._fetch = fetch_json or _public_api_json
        self._searxng_url = validate_searxng_url(searxng_url)
        self._fetch_web = fetch_json or _bounded_json_get
        self._site_catalog = None
        self._site_lock = Lock()

    def web(self, *, query, limit=8, language=None, provider=None):
        query = _check(query, limit)
        if language is not None:
            if not isinstance(language, str) or not re.fullmatch(REFERENCE_LANGUAGE_PATTERN, language):
                raise CreativeResearchError("Reference search requires a valid language tag")
        if provider is None:
            provider = "wikipedia" if self._searxng_url is None else "searxng"
        if not isinstance(provider, str) or provider not in REFERENCE_RESEARCH_PROVIDERS:
            raise CreativeResearchError("Reference research provider is not installed")
        if provider == "wikipedia":
            language, base = self._resolve_wikipedia_site((language or "en").lower())
            results = self._wikipedia_references(query, limit, base)
        elif provider == "searxng":
            if self._searxng_url is None:
                raise CreativeResearchError("SearXNG requires owner configuration")
            results = self._searxng_references(query, limit, language)
        else:
            if language is not None:
                raise CreativeResearchError("NASA archive does not accept a language selector")
            from .creative_research_sources import nasa_video_references
            results = nasa_video_references(self._fetch, query, limit)
        return {
            "kind": "research_web_references", "provider": provider, "results": results,
            "language": language,
            "result_content_untrusted": True, "source_pages_reviewed": False,
            "rights_verified": False, "import_authorized": False,
        }

    def _wikipedia_sites(self):
        # Cache only the public site registry. It contains no research query.
        with self._site_lock:
            if self._site_catalog is not None:
                return self._site_catalog
            url = _request_params(_WIKIMEDIA_SITE_MATRIX, {
                "action": "sitematrix", "format": "json", "smtype": "language",
                "smlangprop": "code|site", "smsiteprop": "code|url", "smlimit": "max",
            })
            payload = self._fetch(url)
            matrix = payload.get("sitematrix")
            if not isinstance(matrix, dict) or "continue" in payload:
                raise CreativeResearchError("Wikimedia site registry is unavailable or incomplete")
            languages = {}
            aliases = {}
            for row in matrix.values():
                if not isinstance(row, dict):
                    continue
                code, sites = row.get("code"), row.get("site")
                if not isinstance(code, str) or not re.fullmatch(REFERENCE_LANGUAGE_PATTERN, code):
                    continue
                if not isinstance(sites, list):
                    continue
                for site in sites:
                    if (not isinstance(site, dict) or site.get("code") != "wiki" or
                            any(flag in site for flag in ("closed", "private", "fishbowl", "nonglobal"))):
                        continue
                    base = site.get("url")
                    if not isinstance(base, str) or not base.startswith("https://"):
                        continue
                    host = _WIKIPEDIA_HOST.fullmatch(base.removeprefix("https://"))
                    if host is None:
                        continue
                    entry = (code.lower(), base)
                    languages[entry[0]] = entry
                    aliases[host[1]] = entry
            if not languages:
                raise CreativeResearchError("Wikimedia site registry contains no searchable Wikipedia sites")
            self._site_catalog = aliases | languages
            return self._site_catalog

    def _resolve_wikipedia_site(self, language):
        if language == "all":
            raise CreativeResearchError("Choose a Wikipedia language, or use all with SearXNG")
        sites = self._wikipedia_sites()
        while language:
            if language in sites:
                return sites[language]
            language = language.rpartition("-")[0]
        raise CreativeResearchError("Wikipedia has no public search site for the requested language")

    def _wikipedia_references(self, query, limit, base):
        url = _request_params(base + "/w/api.php", {
            "action": "query", "list": "search", "format": "json", "srnamespace": 0,
            "srprop": "snippet", "srsearch": query, "srlimit": limit,
        })
        payload = self._fetch(url)
        # MediaWiki search may return HTTP 200 with a documented search-error
        # object instead of query.search. Give that *one* transient backend
        # failure a single same-origin/same-query recovery read. Every result
        # still passes the existing ID/title/rights validation; all other
        # provider errors and malformed responses continue to fail closed.
        # Never forward the untrusted error.info, query or raw payload.
        if (type(payload) is dict and type(payload.get("error")) is dict and
                payload["error"].get("code") == "search-error"):
            payload = self._fetch(url)
        data = payload.get("query") if isinstance(payload, dict) else None
        raw = data.get("search") if isinstance(data, dict) else None
        if not isinstance(raw, list):
            raise CreativeResearchError("Wikipedia reference metadata is malformed")
        results = []
        seen = set()
        for item in raw:
            if not isinstance(item, dict):
                continue
            page_id = item.get("pageid")
            title = _plain(item.get("title"))
            if type(page_id) is not int or not 0 < page_id < 2**63 or not title or page_id in seen:
                continue
            seen.add(page_id)
            results.append({"title": title, "snippet": _plain(item.get("snippet"), 360),
                            "source_page": f"{base}/?curid={page_id}"})
            if len(results) == limit:
                break
        return results

    def _searxng_references(self, query, limit, language):
        params = {"q": query, "format": "json"}
        if language is not None:
            params["language"] = language
        url = _request_params(self._searxng_url + "/search", params)
        raw = self._fetch_web(url).get("results")
        if not isinstance(raw, list):
            raise CreativeResearchError("SearXNG reference metadata is malformed")
        results = []
        seen = set()
        for item in raw:
            if not isinstance(item, dict):
                continue
            page = _public_https(item.get("url"))
            title = _plain(item.get("title"))
            if not page or not title or page in seen:
                continue
            seen.add(page)
            results.append({"title": title, "snippet": _plain(item.get("content"), 360),
                            "source_page": page})
            if len(results) == limit:
                break
        return results

    def assets(self, *, query, media, limit=8, provider=None):
        query = _check(query, limit)
        if media not in ASSET_RESEARCH_MEDIA:
            raise CreativeResearchError("Unsupported creative asset media type")
        if provider is None:
            choices = _DEFAULT_ASSET_PROVIDERS[media]
        else:
            if (not isinstance(provider, str) or provider not in _ASSET_PROVIDER_MEDIA
                    or media not in _ASSET_PROVIDER_MEDIA[provider]):
                raise CreativeResearchError("Asset provider is not installed for this media type")
            choices = (provider,)
        failures = []
        empty_sources = []
        for index, provider in enumerate(choices):
            try:
                items = self._assets_from_provider(provider, query, media, limit)
            except CreativeResearchError:
                # An explicitly named provider never changes destinations.
                # Unavailable source metadata is not the same as no matches.
                if index == len(choices) - 1:
                    raise
                failures.append(provider + "_unavailable_or_invalid")
                continue
            if items or index == len(choices) - 1:
                break
            # Search may validly return zero usable candidates after rights
            # filtering. Try the next already-approved source, without making
            # a rights claim, importing data, or adding network destinations.
            empty_sources.append(provider)
        return {
            "kind": "research_asset_candidates",
            "provider": provider,
            "provider_failures": failures,
            "provider_empty_results": empty_sources,
            **({"provider_credit": "Powered by Poly Haven"} if provider == "poly_haven" else {}),
            "fallback_used": bool(failures or empty_sources),
            "media": media,
            "query": query,
            "results": items,
            "rights_verified": False,
            "import_authorized": False,
            "required_next_step": (
                "Inspect the original file page and current license, provenance, "
                "third-party privacy/trademark/personality/music rights and media bytes "
                "before any use. Search metadata is not legal clearance."),
        }

    def _assets_from_provider(self, provider, query, media, limit):
        if provider == "openverse":
            return self._openverse(query, media, limit)
        if provider == "art_institute_chicago":
            return self._artic_images(query, limit)
        if provider == "cleveland_museum":
            from .creative_research_sources import cleveland_images
            return cleveland_images(self._fetch, query, limit)
        if provider == "sfxmint_free_library":
            return self._sfxmint_audio(query, limit)
        if provider == "wikimedia_commons":
            return self._commons_media(query, media, limit)
        # Existing source-attested #189 metadata adapters; no new download
        # path or network authority. Provider/media compatibility was checked.
        from .creative_research_3d import poly_haven_assets, ambientcg_assets
        if provider == "poly_haven":
            return poly_haven_assets(self._fetch, query, limit, type_name={
                "3d": "models", "texture": "textures", "hdri": "hdris"}[media])
        if provider == "ambientcg":
            return ambientcg_assets(self._fetch, query, limit, type_name={
                "3d": "3d-model", "texture": "material", "hdri": "hdri"}[media])
        raise CreativeResearchError("Asset provider is not installed")

    def studies(self, *, query, limit=8, provider="auto"):
        """Bounded scholarly lookup; only auto can cross public providers.

        The host-owned network grant and exact allowed destinations remain
        mandatory. Requested exact providers never silently use another host.
        """
        query = _check(query, limit)
        if not isinstance(provider, str) or provider not in STUDY_RESEARCH_PROVIDERS:
            raise CreativeResearchError("Scholarly research provider is not installed")
        choices = _AUTO_STUDY_PROVIDERS if provider == "auto" else (provider,)
        failures, empty_sources = [], []
        selected, out = None, []
        for source in choices:
            try:
                if source == "europe_pmc":
                    from .creative_research_sources import europe_pmc_abstracts
                    found = europe_pmc_abstracts(self._fetch, query, limit)
                elif source == "pubmed":
                    from .creative_research_sources import pubmed_reference_metadata
                    found = pubmed_reference_metadata(self._fetch, query, limit)
                else:
                    found = self._crossref_studies(query, limit)
            except CreativeResearchError:
                if provider != "auto":
                    raise
                # Only installed source names, never remote bodies/errors,
                # source query text, owner paths or private data.
                failures.append(source)
                continue
            if provider != "auto" or found:
                selected, out = source, found
                break
            empty_sources.append(source)
        if selected is None:
            if not empty_sources:
                raise CreativeResearchError("All approved scholarly providers unavailable")
            selected = empty_sources[-1]
        claim = (
            "Abstract excerpts are unreviewed source text, not "
            "independent evidence of audience or creative effects."
            if selected == "europe_pmc" else
            "Bibliographic search leads only. A paper title is not "
            "evidence that an editing or storytelling style improves "
            "retention, emotional response, or audience preference.")
        return {
            "kind": "creative_audience_research",
            "query": query, "provider": selected, "results": out,
            "fallback_used": provider == "auto" and bool(failures or empty_sources),
            "provider_failures": failures, "provider_empty_results": empty_sources,
            "research_incomplete": selected in empty_sources and bool(failures),
            "claim": claim,
            "required_next_step": (
                "Read eligible papers and methods; distinguish tested audiences, "
                "causality, genre and platform. Validate selected hypotheses "
                "with permissioned audience experiments and real outcomes.")}

    def _crossref_studies(self, query, limit):
        url = _request_params("https://api.crossref.org/works", {
            "query.bibliographic": query, "filter": "type:journal-article",
            "rows": limit, "select": "DOI,title,container-title,published,type"})
        payload = self._fetch(url)
        message = payload.get("message")
        raw = message.get("items") if isinstance(message, dict) else None
        if not isinstance(raw, list):
            raise CreativeResearchError("Crossref scholarly metadata is malformed")
        out = []
        for item in raw[:limit]:
            if not isinstance(item, dict) or item.get("type") != "journal-article":
                continue
            doi = item.get("DOI")
            if not isinstance(doi, str) or not re.fullmatch(
                    r"10\.\d{4,9}/[a-zA-Z0-9._;()/:+-]{1,200}", doi):
                continue
            title = item.get("title")
            title = _plain(title[0]) if isinstance(title, list) and title else ""
            if not title:
                continue
            publication = item.get("container-title")
            journal = _plain(publication[0], 140) if isinstance(
                publication, list) and publication else ""
            published = item.get("published")
            dates = published.get("date-parts") if isinstance(published, dict) else None
            year = (dates[0][0] if isinstance(dates, list) and dates and
                    isinstance(dates[0], list) and dates[0] and
                    type(dates[0][0]) is int and 1000 <= dates[0][0] <= 3000
                    else None)
            out.append({
                "kind": "scholarly_metadata", "title": title,
                "journal": journal, "year": year, "doi": doi,
                "source_page": "https://doi.org/" + urllib.parse.quote(doi, safe="/.:;+()-_"),
                "study_results_verified": False,
                "peer_review_independently_verified": False,
                "abstract_or_full_text_reviewed": False})
        return out

    def _openverse(self, query, media, limit):
        url = _request_params("https://api.openverse.org/v1/" + (
            "images" if media == "image" else "audio") + "/", {
            "q": query, "license": "cc0", "mature": "false",
            "page_size": limit, "page": 1})
        raw = self._fetch(url).get("results")
        if not isinstance(raw, list):
            raise CreativeResearchError("Openverse asset metadata is malformed")
        items = []
        for asset in raw[:limit]:
            if not isinstance(asset, dict) or str(asset.get("license", "")).lower() != "cc0":
                continue
            page = _public_https(asset.get("foreign_landing_url"))
            if not page:
                continue
            items.append({
                "title": _plain(asset.get("title")) or "Untitled",
                "creator": _plain(asset.get("creator"), 120),
                "source_page": page, "declared_license": "CC0",
                "license_evidence_source": "openverse_index_metadata",
                "rights_status": "candidate_unverified",
                "media_type": media})
        return items

    def _artic_images(self, query, limit):
        """Museum artwork leads, only works explicitly marked public-domain."""
        url = _request_params("https://api.artic.edu/api/v1/artworks/search", {
            "q": query, "query[term][is_public_domain]": "true",
            "fields": "id,title,image_id,is_public_domain", "limit": limit})
        data = self._fetch(url).get("data")
        if not isinstance(data, list):
            raise CreativeResearchError("Museum public-domain metadata is malformed")
        items = []
        for record in data[:limit]:
            if not isinstance(record, dict) or record.get("is_public_domain") is not True:
                continue
            aid, image_id = record.get("id"), record.get("image_id")
            if (type(aid) is not int or aid <= 0 or
                    not isinstance(image_id, str) or
                    not re.fullmatch(r"[0-9a-fA-F-]{36}", image_id)):
                continue
            items.append({
                "title": _plain(record.get("title")) or "Untitled",
                "source_page": "https://www.artic.edu/artworks/" + str(aid),
                "declared_license": "CC0",
                "license_evidence_source": "artic_public_domain_flag_and_open_access_policy",
                "rights_status": "candidate_unverified", "media_type": "image"})
        return items

    def _sfxmint_audio(self, query, limit):
        """Search only the no-key CC0 library; never use paid sound generation."""
        url = _request_params("https://sfxmint.com/api/v1/search", {
            "q": query, "limit": limit, "response": "structured"})
        result = self._fetch(url)
        # The API can evolve between structured response families; reject any
        # unknown shape rather than pretending source results were verified.
        raw = next((result[key] for key in ("matches", "results", "sounds", "exact")
                    if isinstance(result.get(key), list)), None)
        if raw is None:
            raise CreativeResearchError("SFX public-library schema is unavailable")
        items = []
        for sound in raw[:limit]:
            if not isinstance(sound, dict):
                continue
            license_name = str(sound.get("license", "")).lower().replace(" ", "")
            if license_name not in ("cc0", "cc01.0", "cc0-1.0"):
                continue
            page = _public_https(sound.get("page_url"))
            if not page or urllib.parse.urlsplit(page).hostname != "sfxmint.com":
                continue
            items.append({
                "title": _plain(sound.get("title")) or "Untitled SFX",
                "source_page": page, "declared_license": "CC0",
                "license_evidence_source": "sfxmint_free_library_metadata",
                "rights_status": "candidate_unverified", "media_type": "audio"})
        return items

    def _commons_media(self, query, media, limit):
        filetype = {"image": "bitmap", "audio": "audio", "video": "video"}[media]
        url = _request_params("https://commons.wikimedia.org/w/api.php", {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": "filetype:" + filetype + " " + query,
            "gsrnamespace": 6, "gsrlimit": limit,
            "prop": "imageinfo", "iiprop": "url|mime|extmetadata",
            "iiextmetadatafilter": "LicenseShortName|LicenseUrl"})
        result = self._fetch(url)
        query_data = result.get("query", {})
        pages = query_data.get("pages", {}) if isinstance(query_data, dict) else None
        if not isinstance(pages, dict):
            raise CreativeResearchError("Commons media metadata is malformed")
        items = []
        for record in pages.values():
            if not isinstance(record, dict):
                continue
            imageinfo = record.get("imageinfo")
            if not isinstance(imageinfo, list) or not imageinfo or not isinstance(imageinfo[0], dict):
                continue
            info = imageinfo[0]
            if not isinstance(info.get("mime"), str) or not info["mime"].startswith(media + "/"):
                continue
            meta = info.get("extmetadata")
            if not isinstance(meta, dict):
                continue
            label = meta.get("LicenseShortName")
            evidence = meta.get("LicenseUrl")
            if not isinstance(label, dict) or not isinstance(evidence, dict):
                continue
            license_name = _plain(label.get("value"), 60)
            license_url = _public_https(evidence.get("value"))
            if (license_name.upper() not in ("CC0", "CC0 1.0") or
                    license_url not in (
                        "https://creativecommons.org/publicdomain/zero/1.0/",
                        "https://creativecommons.org/publicdomain/zero/1.0/deed.en")):
                continue
            page = _public_https(info.get("descriptionurl"))
            if not page or urllib.parse.urlsplit(page).hostname != "commons.wikimedia.org":
                continue
            items.append({
                "title": _plain(record.get("title")) or "Untitled",
                "source_page": page, "declared_license": "CC0",
                "license_evidence_source": "commons_file_metadata",
                "rights_status": "candidate_unverified",
                "media_type": media})
        return items[:limit]
