"""Duplicate detection and profile consolidation (spec §4.3).

Two records are the same prospect when they share a normalized name
(case/punctuation-insensitive) OR a canonical social handle
(e.g. the same ``linkedin.com/in/<slug>``). Records are merged into
one prospect: social links unioned (deduped by platform + URL),
contact details unioned, the higher relevance score kept, and the
first non-empty evidence snippet kept.

Deliberate guard: same-name records are NOT merged when their
locations clearly disagree (different city tokens) — that is how two
different people/businesses with the same name stay separate.
"""

from app.schemas import ContactInfo, Prospect, SocialLink
from app.utils.normalizers import canonical_handle, normalize_name, normalize_url


def _location_tokens(location: str) -> set[str]:
    import re

    return set(re.findall(r"[a-z0-9]+", location.lower()))


def _same_location(a: str, b: str) -> bool:
    """True unless both locations are non-empty and share no token."""
    ta, tb = _location_tokens(a), _location_tokens(b)
    if not ta or not tb:
        return True
    return bool(ta & tb)


def _handles(prospect: Prospect) -> set[str]:
    return {
        canonical_handle(link.link)
        for link in prospect.social_link
        if link.platform not in ("Google", "Email")
    }


def _merge_into(target: Prospect, other: Prospect) -> None:
    seen = {(link.platform, normalize_url(link.link)) for link in target.social_link}
    for link in other.social_link:
        key = (link.platform, normalize_url(link.link))
        if key not in seen:
            target.social_link.append(link)
            seen.add(key)
    for email in other.contact.email:
        if email not in target.contact.email:
            target.contact.email.append(email)
    for phone in other.contact.phone:
        if phone not in target.contact.phone:
            target.contact.phone.append(phone)
    for wa in other.contact.whatsapp:
        if wa not in target.contact.whatsapp:
            target.contact.whatsapp.append(wa)
    target.relevance_score = max(target.relevance_score, other.relevance_score)
    if not target.evidence and other.evidence:
        target.evidence = other.evidence
    if not target.location and other.location:
        target.location = other.location


def deduplicate(prospects: list[Prospect]) -> list[Prospect]:
    """Merge duplicate records, preserving first-seen order."""
    merged: list[Prospect] = []
    for prospect in prospects:
        name_key = normalize_name(prospect.name)
        handles = _handles(prospect)
        match: Prospect | None = None
        for existing in merged:
            same_name = normalize_name(existing.name) == name_key and name_key
            shared_handle = bool(handles & _handles(existing))
            if (same_name or shared_handle) and _same_location(
                existing.location, prospect.location
            ):
                match = existing
                break
        if match is None:
            merged.append(prospect)
        else:
            _merge_into(match, prospect)
    return merged
