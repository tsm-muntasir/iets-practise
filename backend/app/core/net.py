"""Client IP resolution behind reverse proxies. Standard library only.

`X-Forwarded-For` is attacker-controlled except for the entries our own proxies append.
With N trusted proxies, the client address is the N-th entry from the right.
"""


def resolve_client_ip(peer: str | None, forwarded_for: str | None, trusted_proxy_count: int) -> str:
    if trusted_proxy_count <= 0 or not forwarded_for:
        return peer or "unknown"
    hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
    if len(hops) < trusted_proxy_count:
        return peer or "unknown"
    return hops[-trusted_proxy_count]
