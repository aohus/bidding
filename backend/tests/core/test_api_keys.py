"""개인 API 키 생성/해시/형식 검증 테스트."""
from app.core.api_keys import (
    API_KEY_PREFIX,
    generate_api_key,
    hash_api_key,
    is_well_formed_api_key,
)


def test_generate_returns_plain_prefix_and_hash():
    plain, display_prefix, key_hash = generate_api_key()

    assert plain.startswith(API_KEY_PREFIX)
    assert plain.startswith(display_prefix)
    assert len(display_prefix) == len(API_KEY_PREFIX) + 6
    assert key_hash == hash_api_key(plain)
    assert len(key_hash) == 64


def test_generated_keys_are_unique():
    keys = {generate_api_key()[0] for _ in range(50)}
    assert len(keys) == 50


def test_hash_is_deterministic_and_does_not_contain_plain():
    plain, _, _ = generate_api_key()
    assert hash_api_key(plain) == hash_api_key(plain)
    assert plain not in hash_api_key(plain)


def test_well_formed_accepts_generated_key():
    plain, _, _ = generate_api_key()
    assert is_well_formed_api_key(plain)


def test_well_formed_rejects_bad_values():
    assert not is_well_formed_api_key("")
    assert not is_well_formed_api_key("abc")
    assert not is_well_formed_api_key("bk_short")
    assert not is_well_formed_api_key("xx_" + "a" * 43)
    assert not is_well_formed_api_key(API_KEY_PREFIX + "a" * 500)
    assert not is_well_formed_api_key(API_KEY_PREFIX + "한" * 43)
