from ingestion.signing import MAX_SKEW_SECONDS, sign


def test_sign_known_vector() -> None:
    # hmac.new(b"sk_test", b'1700000000.{"a":1}', "sha256").hexdigest()
    assert (
        sign("sk_test", "1700000000", b'{"a":1}')
        == "sha256=fef2f598ea3748ff324c791e52ae0fac70340f964cd15105231f9f71149f999b"
    )


def test_max_skew() -> None:
    assert MAX_SKEW_SECONDS == 300
