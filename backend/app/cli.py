"""Operational commands. Usage: `python -m app.cli create-admin --email you@example.com`.

There are no default administrator credentials. The first admin is created here, with a
password typed at the prompt (never passed on the command line, so it stays out of shell
history and process listings).
"""

import argparse
import asyncio
import getpass
import sys
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory
from app.core.password_policy import validate_password
from app.core.security import hash_password
from app.models.identity import UserRole
from app.repositories.users import AuthRepository, UserRepository
from app.services.accounts import create_user_with_defaults


async def _create_admin(db: AsyncSession, email: str, full_name: str, password: str | None) -> str:
    users = UserRepository(db)
    admin_role = await users.role_by_name("admin")
    if admin_role is None:
        raise SystemExit("Roles are missing. Run `alembic upgrade head` first.")
    now = datetime.now(UTC)
    user = await users.get_by_email(email)
    if user is None:
        if password is None:
            raise SystemExit("A password is required to create a new user.")
        user = await create_user_with_defaults(
            db,
            email=email,
            full_name=full_name,
            password_hash=await hash_password(password),
            email_verified=True,
            now=now,
        )
        outcome = "created"
    else:
        outcome = "promoted"
    if await db.get(UserRole, (user.id, admin_role.id)) is None:
        db.add(UserRole(user_id=user.id, role_id=admin_role.id))
    AuthRepository(db).add_audit(
        action="admin.bootstrap",
        actor_user_id=None,
        entity_type="user",
        entity_id=str(user.id),
        meta={"outcome": outcome},
    )
    await db.commit()
    return outcome


async def _run(args: argparse.Namespace) -> None:
    email = args.email.strip().lower()
    password: str | None = None
    existing_needs_password = False
    engine = create_engine(get_settings().database_url)
    try:
        factory = create_session_factory(engine)
        async with factory() as db:
            existing_needs_password = await UserRepository(db).get_by_email(email) is None
        if existing_needs_password:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Repeat password: "):
                raise SystemExit("Passwords do not match.")
            problems = validate_password(password, email=email, full_name=args.name)
            if problems:
                raise SystemExit("Password rejected: " + " ".join(problems))
        async with factory() as db:
            outcome = await _create_admin(db, email, args.name, password)
        print(f"Admin {outcome}: {email}")
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser(
        "create-admin", help="Create an administrator, or grant the role to an existing user"
    )
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", default="Administrator")
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        asyncio.run(_run(args))
    else:  # pragma: no cover
        sys.exit(2)


if __name__ == "__main__":
    main()
