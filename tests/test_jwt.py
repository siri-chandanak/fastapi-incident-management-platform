from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import jwt
import pytest
from pydantic import SecretStr

from incident_platform.config import JWTSettings
from incident_platform.core.exceptions import UnauthorizedError
from incident_platform.core.jwt import JWTManager


@pytest.fixture
def jwt_settings():

    return JWTSettings(
        jwt_secret=SecretStr(token_urlsafe(64)),
        jwt_issuer="test-issuer",
        jwt_audience="test-audience",
        jwt_access_token_minutes=15,
    )


def test_access_token_round_trip(jwt_settings):

    manager = JWTManager(jwt_settings)

    user_id = uuid4()

    token = manager.create_access_token(user_id)

    decoded_user_id = manager.decode_access_token(token)

    assert decoded_user_id == user_id
    assert manager.expires_in == 900


@pytest.mark.parametrize(
    "scenario",
    [
        "expired",
        "not_yet_valid",
        "wrong_issuer",
        "wrong_audience",
        "wrong_key",
        "invalid_subject",
        "wrong_token_type",
        "missing_expiration",
        "wrong_algorithm",
        "tampered_signature",
    ],
)
def test_invalid_access_tokens(
    jwt_settings,
    scenario,
):

    manager = JWTManager(jwt_settings)

    now = datetime.now(UTC)

    claims = {
        "sub": str(uuid4()),
        "iss": jwt_settings.jwt_issuer,
        "aud": jwt_settings.jwt_audience,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=15),
        "jti": str(uuid4()),
        "token_type": "access",
    }

    key = jwt_settings.jwt_secret.get_secret_value()

    algorithm = "HS256"

    if scenario == "expired":
        claims["iat"] = now - timedelta(minutes=2)
        claims["nbf"] = now - timedelta(minutes=2)
        claims["exp"] = now - timedelta(minutes=1)

    elif scenario == "not_yet_valid":
        claims["nbf"] = now + timedelta(minutes=5)

    elif scenario == "wrong_issuer":
        claims["iss"] = "untrusted-issuer"

    elif scenario == "wrong_audience":
        claims["aud"] = "different-api"

    elif scenario == "wrong_key":
        key = token_urlsafe(64)

    elif scenario == "invalid_subject":
        claims["sub"] = "not-a-uuid"

    elif scenario == "wrong_token_type":
        claims["token_type"] = "refresh"

    elif scenario == "missing_expiration":
        del claims["exp"]

    elif scenario == "wrong_algorithm":
        algorithm = "HS384"

    token = jwt.encode(
        claims,
        key,
        algorithm=algorithm,
    )

    if scenario == "tampered_signature":
        header, payload, signature = token.split(".")

        replacement = "A" if signature[0] != "A" else "B"

        token = f"{header}.{payload}.{replacement}{signature[1:]}"

    with pytest.raises(UnauthorizedError) as error:
        manager.decode_access_token(token)

    assert error.value.status_code == 401
