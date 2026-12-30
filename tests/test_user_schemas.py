import pytest
from pydantic import ValidationError

from incident_platform.schemas.user import UserRegister

VALID_USER = {
    "name": "Alice Smith",
    "email": "alice@example.com",
    "password": "example-only-long-password",
}


def test_registration_normalization():

    payload = UserRegister(
        name="  Alice Smith  ",
        email="ALICE@EXAMPLE.COM",
        password="  example-only-long-password  ",
    )

    assert payload.name == "Alice Smith"
    assert payload.email == "alice@example.com"

    assert payload.password.get_secret_value() == ("  example-only-long-password  ")


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"email": "invalid-email"},
        {"password": "123"},
        {"password": "a" * 129},
        {"role": "ADMINISTRATOR"},
        {"is_active": False},
    ],
)
def test_invalid_registration(changes):

    with pytest.raises(ValidationError):
        UserRegister.model_validate(
            {
                **VALID_USER,
                **changes,
            }
        )
