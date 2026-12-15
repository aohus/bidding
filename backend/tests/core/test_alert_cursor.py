from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.services.alert_cursor import decode_cursor, encode_cursor


def test_roundtrip_preserves_parts():
    ts = datetime(2026, 12, 15, 1, 2, 3, 456789, tzinfo=timezone.utc)
    key = uuid4()

    cursor = encode_cursor(ts.isoformat(), str(key))

    assert decode_cursor(cursor, 2) == [ts.isoformat(), str(key)]
    assert "=" not in cursor  # URL 쿼리에 그대로 쓸 수 있게 패딩 제거


def test_roundtrip_int_part():
    assert decode_cursor(encode_cursor(42), 1) == [42]


@pytest.mark.parametrize(
    "bad",
    ["", "!!!", "bm90LWpzb24", encode_cursor("a"), encode_cursor({"x": 1}, 2), "x" * 500],
)
def test_rejects_malformed(bad):
    with pytest.raises(ValueError):
        decode_cursor(bad, 2)
