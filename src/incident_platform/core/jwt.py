from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt

from incident_platform.config import JWTSettings
from incident_platform.core.exceptions import UnauthorizedError


class JWTManager:
    ALGORITHM = "HS256"

    def __init__(self, settings: JWTSettings) -> None:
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
        auth_version: int = 0,
    ) -> str:
        now = datetime.now(UTC)

        claims = {
            "sub": str(user_id),
            "iss": self._issuer,
            "aud": self._audience,
            "iat": now,
            "nbf": now,
            "exp": now + timedelta(minutes=self._access_token_minutes),
            "jti": str(uuid4()),
            "token_type": "access",
            "ver": auth_version,
        }

        return jwt.encode(
            claims,
            self._secret,
            algorithm=self.ALGORITHM,
        )

    def decode_access_claims(
        self,
        token: str,
    ) -> tuple[UUID, int]:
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
                        "ver",
                    ],
                    "strict_aud": True,
                },
            )

        except jwt.InvalidTokenError as exc:
            raise UnauthorizedError("Invalid or expired access token") from exc

        if claims["token_type"] != "access":
            raise UnauthorizedError("Invalid or expired access token")

        version = claims["ver"]

        if not isinstance(version, int) or isinstance(version, bool) or version < 0:
            raise UnauthorizedError("Invalid or expired access token")

        subject = claims["sub"]

        if not isinstance(subject, str):
            raise UnauthorizedError("Invalid or expired access token")

        try:
            user_id = UUID(subject)

        except ValueError as exc:
            raise UnauthorizedError("Invalid or expired access token") from exc

        return user_id, version

    def decode_access_token(
        self,
        token: str,
    ) -> UUID:
        user_id, _ = self.decode_access_claims(token)
        return user_id
