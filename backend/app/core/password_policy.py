"""Password policy. Standard library only.

Follows current NIST guidance: a minimum length, a maximum to bound hashing cost, and
a block on trivially guessable passwords. No composition rules.

The embedded list is a small starter set, not a breach corpus. A breached-password
check (for example a k-anonymity range lookup) is a Phase 10 hardening item.
"""

MIN_LENGTH = 10
MAX_LENGTH = 128

_COMMON = frozenset(
    {
        "password",
        "password1",
        "password12",
        "password123",
        "passw0rd123",
        "1234567890",
        "12345678910",
        "123456789012",
        "qwertyuiop",
        "qwerty12345",
        "1q2w3e4r5t",
        "iloveyou123",
        "letmein1234",
        "welcome1234",
        "admin12345",
        "abc1234567",
        "monkey12345",
        "dragon12345",
        "football123",
        "baseball123",
        "0123456789",
        "9876543210",
        "aaaaaaaaaa",
        "1111111111",
        "0000000000",
        "speakmaster",
        "speakmaster1",
        "speakmaster123",
        "ieltsielts",
        "ielts12345",
    }
)


def validate_password(password: str, *, email: str | None = None, full_name: str | None = None) -> list[str]:
    """Return a list of human-readable problems. An empty list means acceptable."""
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Use at most {MAX_LENGTH} characters.")
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) <= 2:
        problems.append("This password is too easy to guess.")
    if email:
        local = email.split("@", 1)[0].lower()
        if len(local) >= 4 and local in lowered:
            problems.append("Do not include your email address in your password.")
    if full_name:
        for part in full_name.lower().split():
            if len(part) >= 4 and part in lowered:
                problems.append("Do not include your name in your password.")
                break
    return problems
