"""Read-only art candidates, audiovisual references and scholarly metadata.

NASA archive references are *not* automatically copyright-cleared. Europe PMC
abstract excerpts are *not* independently appraised findings or full-text reuse
permissions. Both serve the open-ended creative research process, never source
custody or automatic footage import.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from .creative_research import (
    _check, _plain, _public_https, _request_params, CreativeResearchError,
)


def nasa_video_references(fetch_json, query, limit):
    query=_check(query,limit)
    url=_request_params("https://images-api.nasa.gov/search",{
        "q":query,"media_type":"video","page_size":limit})
    response=fetch_json(url)
    collection=response.get("collection") if isinstance(response,dict) else None
    records=collection.get("items") if isinstance(collection,dict) else None
    if not isinstance(records,list):
        raise CreativeResearchError("NASA archive search schema unavailable")
    found=[]
    for item in records[:limit]:
        if not isinstance(item,dict) or not isinstance(item.get("data"),list):
            continue
        if len(item["data"])<1 or not isinstance(item["data"][0],dict):
            continue
        info=item["data"][0]
        identity=info.get("nasa_id")
        if (not isinstance(identity,str) or
                not re.fullmatch(r"[A-Za-z0-9_-](?:[A-Za-z0-9_ -]{0,118}[A-Za-z0-9_-])?",identity) or
                info.get("media_type")!="video"):
            continue
        found.append({
            "title":_plain(info.get("title"),180) or identity,
            "source_page":"https://images.nasa.gov/details/"+quote(identity,safe=""),
            "reference_type":"archival_video",
            "rights_status":"unreviewed_government_or_third_party",
            "source_reuse_not_authorized":True,
            "model_has_not_watched_video":True,
        })
    return found


def europe_pmc_abstracts(fetch_json,query,limit):
    query=_check(query,limit)
    url=_request_params(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",{
            "query":query,"pageSize":limit,"resultType":"core",
            "format":"json"})
    response=fetch_json(url)
    records=(response.get("resultList") if isinstance(response,dict) else None)
    records=records.get("result") if isinstance(records,dict) else None
    if not isinstance(records,list):
        raise CreativeResearchError("Europe PMC scholarly API malformed")
    found=[]
    for entry in records[:limit]:
        if not isinstance(entry,dict):
            continue
        ident, origin=entry.get("id"),entry.get("source")
        if (not isinstance(ident,str) or
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,89}",ident) or
                origin not in ("MED","PMC","PPR","AGR","PAT")):
            continue
        title=_plain(entry.get("title"),180)
        if not title:
            continue
        published=entry.get("pubYear")
        year=int(published) if (isinstance(published,str) and
            re.fullmatch(r"(?:1[5-9]\d\d|20\d\d|2[1-9]\d\d)",published)) else None
        abstract=_plain(entry.get("abstractText"),320)
        found.append({
            "title":title,
            "source_page":"https://europepmc.org/article/"+origin+"/"+ident,
            "year":year,
            "abstract_excerpt":abstract,
            "abstract_is_unreviewed_source_text":True,
            "study_results_verified":False,
            "peer_review_independently_verified":False,
            "research_not_a_media_reuse_license":True,
        })
    return found



def pubmed_reference_metadata(fetch_json, query, limit):
    """US NCBI PubMed ESearch + ESummary: read-only, bounded, no key.

    Search identities are checked before a second network request. A partial
    summary is an error, not proof of an empty or peer-reviewed bibliography.
    No abstracts, article bodies or media are fetched.
    """
    query = _check(query, limit)
    root = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    search = fetch_json(_request_params(root + "esearch.fcgi", {
        "db": "pubmed", "term": query, "retmax": limit, "retmode": "json"}))
    data = search.get("esearchresult") if isinstance(search, dict) else None
    identities = data.get("idlist") if isinstance(data, dict) else None
    if (not isinstance(identities, list) or len(identities) > limit or
            any(not isinstance(ident, str) or
                not re.fullmatch(r"[1-9][0-9]{0,11}", ident)
                for ident in identities) or
            len(set(identities)) != len(identities)):
        raise CreativeResearchError("PubMed search returned untrusted identities")
    if not identities:
        return []
    summary = fetch_json(_request_params(root + "esummary.fcgi", {
        "db": "pubmed", "id": ",".join(identities), "retmode": "json"}))
    rows = summary.get("result") if isinstance(summary, dict) else None
    uids = rows.get("uids") if isinstance(rows, dict) else None
    if (not isinstance(uids, list) or len(uids) != len(identities) or
            set(uids) != set(identities) or
            any(not isinstance(rows.get(ident), dict) or
                rows[ident].get("uid") != ident for ident in identities)):
        raise CreativeResearchError("PubMed summary did not match searched identities")
    found = []
    for ident in identities:
        row = rows[ident]
        title = _plain(row.get("title"), 180)
        if not title:
            continue
        date = row.get("pubdate")
        match = re.match(r"(?:1[5-9]\d\d|20\d\d|21\d\d)\b",
                         date) if isinstance(date, str) else None
        found.append({
            "kind": "scholarly_metadata",
            "title": title,
            "journal": _plain(row.get("fulljournalname"), 140),
            "year": int(match.group(0)) if match else None,
            "source_page": "https://pubmed.ncbi.nlm.nih.gov/" + ident + "/",
            "study_results_verified": False,
            "peer_review_independently_verified": False,
            "abstract_or_full_text_reviewed": False,
        })
    return found


def cleveland_images(fetch, query, limit):
    """Official no-key CMA API; explicit per-artwork CC0, never metadata-only."""
    query = _check(query, limit)
    url = _request_params("https://openaccess-api.clevelandart.org/api/artworks/", {
        "q": query, "cc0": "", "has_image": 1, "limit": limit,
        "fields": "id,title,accession_number,share_license_status,images"})
    response = fetch(url)
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, list):
        raise CreativeResearchError("CMA metadata malformed")
    output = []
    for record in data[:limit]:
        if not isinstance(record, dict) or str(
                record.get("share_license_status", "")).upper() != "CC0":
            continue
        ident = record.get("accession_number")
        pics = record.get("images")
        if (not isinstance(ident, str) or
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.]{0,31}", ident) or
                not isinstance(pics, dict) or not isinstance(pics.get("web"), dict)
                or not _public_https(pics["web"].get("url"))):
            continue
        output.append({"title": _plain(record.get("title")) or "Untitled",
                       "source_page": "https://www.clevelandart.org/art/" + ident,
                       "declared_license": "CC0",
                       "license_evidence_source": "cleveland_museum_share_license_status",
                       "rights_status": "candidate_unverified", "media_type": "image"})
    return output
