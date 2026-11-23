"""Email — publicly published email addresses.

Email has no directory to search. The only legitimate discovery is a
``mailto:`` link or a published address on a prospect's own public
page (see profile_extractor). Addresses are syntax-validated and
reported as 'publicly published', never as 'verified to exist' —
this API never sends mail to check.
"""

NAME = "Email"
DOMAINS: tuple[str, ...] = ()
SEARCH_HINT = ""


def is_profile_url(url: str) -> bool:
    return url.lower().startswith("mailto:")
