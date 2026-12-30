import pytest

from incident_platform.core.security import PasswordManager


@pytest.mark.asyncio
async def test_password_hashing_and_verification():

    manager = PasswordManager()

    password = "example-only-long-password"

    password_hash = await manager.hash_password(password)

    assert password_hash != password
    assert password_hash.startswith("$argon2id$")

    assert await manager.verify_password(
        password,
        password_hash,
    )


@pytest.mark.asyncio
async def test_same_password_has_different_hashes():

    manager = PasswordManager()

    password = "example-only-long-password"

    first_hash = await manager.hash_password(password)
    second_hash = await manager.hash_password(password)

    assert first_hash != second_hash


@pytest.mark.asyncio
async def test_wrong_password_and_invalid_hash():

    manager = PasswordManager()

    password_hash = await manager.hash_password("example-only-long-password")

    assert not await manager.verify_password(
        "incorrect-example-password",
        password_hash,
    )

    assert not await manager.verify_password(
        "example-only-long-password",
        "invalid-hash",
    )


@pytest.mark.asyncio
async def test_password_whitespace_is_preserved():

    manager = PasswordManager()

    password = "  example-only-long-password  "

    password_hash = await manager.hash_password(password)

    assert await manager.verify_password(
        password,
        password_hash,
    )

    assert not await manager.verify_password(
        password.strip(),
        password_hash,
    )
