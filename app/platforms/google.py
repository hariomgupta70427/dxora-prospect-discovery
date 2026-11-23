"""Google — the discovery source (spec §3).

Discovery target: publicly indexed profiles and websites. A
prospect's official website is reported under platform ``Google``,
because the spec's platform list has no 'Website' entry and §3
defines Google's target as profiles *and websites*.

``google.com`` itself never appears as a prospect link (it is the
search engine, not a prospect).
"""

NAME = "Google"
DOMAINS: tuple[str, ...] = ()
SEARCH_HINT = ""


def is_profile_url(url: str) -> bool:
    return False
