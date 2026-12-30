from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt

from incident_platform.config import JWTSettings
from incident_platform.core.exceptions import UnauthorizedError


class JWTManager:
    ALGORITHM = "HS256"

    def __init__(
        self,
        settings: JWTSettings,
    ) -> None:

        self._secret = settings.jwt_secret.get_secret_value()

        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience

        self._access_token_minutes = settings.jwt_access_token_minutes

    @property
    def expires_in(self) -> int:

        return self._access_token_minutes * 60

    def create_access_token(
        self,
        user_id: UUID,
    ) -> str:

        now = datetime.now(UTC)

        expires_at = now + timedelta(minutes=self._access_token_minutes)

        claims = {
            "sub": str(user_id),
            "iss": self._issuer,
            "aud": self._audience,
            "iat": now,
            "nbf": now,
            "exp": expires_at,
            "jti": str(uuid4()),
            "token_type": "access",
        }

        return jwt.encode(
            claims,
            self._secret,
            algorithm=self.ALGORITHM,
        )

    def decode_access_token(
        self,
        token: str,
    ) -> UUID:

        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[self.ALGORITHM],
                issuer=self._issuer,
                audience=self._audience,
                options={
                    "require": [
                        "sub",
                        "iss",
                        "aud",
                        "iat",
                        "nbf",
                        "exp",
                        "jti",
                        "token_type",
                    ],
                    "strict_aud": True,
                },
            )

            if claims["token_type"] != "access":
                raise jwt.InvalidTokenError("Unexpected token type")

            return UUID(claims["sub"])

        except (
            jwt.InvalidTokenError,
            ValueError,
            TypeError,
        ) as exc:
            raise UnauthorizedError("Invalid or expired access token") from exc
