from app.core.password_policy import MAX_LENGTH, MIN_LENGTH, validate_password
from app.core.tokens import (
    constant_time_equals,
    generate_token,
    hash_token,
    pkce_challenge,
    pkce_verifier,
)


def test_generated_tokens_are_unique_and_long():
    tokens = {generate_token() for _ in range(200)}
    assert len(tokens) == 200
    assert all(len(t) >= 43 for t in tokens)  # 32 bytes, base64url


def test_hash_is_deterministic_and_not_the_token():
    token = generate_token()
    assert hash_token(token) == hash_token(token)
    assert hash_token(token) != token
    assert len(hash_token(token)) == 64


def test_constant_time_equals():
    assert constant_time_equals("abc", "abc")
    assert not constant_time_equals("abc", "abd")
    assert not constant_time_equals("abc", "abcd")


def test_pkce_challenge_matches_rfc7636_appendix_b_vector():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert pkce_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_pkce_verifier_length_within_rfc_bounds():
    for _ in range(20):
        assert 43 <= len(pkce_verifier()) <= 128


def test_strong_password_accepted():
    assert validate_password("correct horse battery staple") == []


def test_short_password_rejected():
    too_short = "abcdefghi"[: MIN_LENGTH - 1]
    assert len(too_short) == MIN_LENGTH - 1
    assert any("at least" in p for p in validate_password(too_short))
    assert not any("at least" in p for p in validate_password("abcdefghij"[:MIN_LENGTH]))


def test_long_password_rejected():
    assert any("at most" in p for p in validate_password("x1" * MAX_LENGTH))


def test_common_and_repetitive_passwords_rejected():
    assert validate_password("Password123")  # case-insensitive match on common list
    assert validate_password("aaaaaaaaaaaa")
    assert validate_password("abababababab")


def test_password_may_not_contain_email_local_part_or_name():
    assert validate_password("xx-jonathan-xx-99", email="jonathan@example.com")
    assert validate_password("my-name-is-Rahman-1", full_name="Abdur Rahman")


def test_short_email_local_part_is_not_over_matched():
    assert validate_password("a-perfectly-fine-passphrase", email="ab@example.com") == []
