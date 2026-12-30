import argparse
import asyncio
import warnings
from getpass import GetPassWarning, getpass

from pydantic import ValidationError

from incident_platform.config import get_settings
from incident_platform.core.enums import UserRole
from incident_platform.core.exceptions import (
    AppError,
    ConflictError,
)
from incident_platform.core.security import PasswordManager
from incident_platform.db.session import (
    create_db_engine,
    create_session_factory,
)
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.user import UserRegister


async def create_initial_administrator(
    payload: UserRegister,
):

    settings = get_settings()

    manager = PasswordManager()

    password_hash = await manager.hash_password(payload.password.get_secret_value())

    engine = create_db_engine(settings)

    session_factory = create_session_factory(engine)

    try:
        async with session_factory() as session:
            repository = UserRepository(session)

            async with session.begin():
                await repository.lock_user_administration()

                if await repository.has_active_administrator():
                    raise ConflictError("An active administrator already exists")

                user = await repository.create(
                    name=payload.name,
                    email=payload.email,
                    password_hash=password_hash,
                    role=UserRole.ADMINISTRATOR,
                )

                if user is None:
                    raise ConflictError("Email already exists. Use a new administrator email.")

                user_id = user.id

            return user_id

    finally:
        await engine.dispose()


def main() -> None:

    parser = argparse.ArgumentParser(description="Create the initial administrator")

    parser.add_argument(
        "--name",
        required=True,
    )

    parser.add_argument(
        "--email",
        required=True,
    )

    args = parser.parse_args()

    try:
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                GetPassWarning,
            )

            password = getpass("Administrator password: ")

            confirmation = getpass("Confirm administrator password: ")

    except GetPassWarning:
        parser.error(
            "Secure password input is unavailable. Use an interactive PowerShell terminal."
        )

    if password != confirmation:
        parser.error("Passwords do not match")

    try:
        payload = UserRegister(
            name=args.name,
            email=args.email,
            password=password,
        )

        user_id = asyncio.run(create_initial_administrator(payload))

    except ValidationError:
        parser.error("Invalid name, email or password. Password must contain 15–128 characters.")

    except AppError as exc:
        parser.error(exc.message)

    print(f"Administrator created successfully: {user_id}")


if __name__ == "__main__":
    main()
