"""Command-line tools for the backend.

Usage (from the backend folder):

    uv run python -m app.cli create-admin admin@example.com
    uv run python -m app.cli embed-posts 1      # embed brand 1's past posts for RAG
"""

import argparse
import getpass
import sys

from sqlmodel import Session, select

from app.core.security import MAX_PASSWORD_BYTES, hash_password
from app.db.session import engine
from app.models import User
from app.schemas.auth import Role

MIN_PASSWORD_LENGTH = 8  # same rule as sign-up (RegisterRequest)


class CliError(Exception):
    """A problem to show the user as a short message, without a traceback."""


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CliError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise CliError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes.")


def prompt_password() -> str:
    """Ask for the password twice. getpass hides what you type."""
    password = getpass.getpass("Password: ")
    check_password(password)
    if getpass.getpass("Repeat password: ") != password:
        raise CliError("Passwords do not match.")
    return password


def create_admin(session: Session, email: str, password: str) -> User:
    """Create a user with the admin role. Refuses an email that already exists."""
    email = email.strip().lower()
    if "@" not in email:
        raise CliError("That doesn't look like an email address.")
    check_password(password)
    if session.exec(select(User).where(User.email == email)).first():
        raise CliError(f"A user with the email {email} already exists.")
    user = User(email=email, hashed_password=hash_password(password), role=Role.ADMIN)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli", description="BrandVoice backend tools."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser(
        "create-admin", help="Create a system admin (one-time setup)."
    )
    create.add_argument("email", help="The new admin's email address.")
    embed = commands.add_parser(
        "embed-posts", help="Embed a brand's past posts that have no vector yet (RAG)."
    )
    embed.add_argument("brand_id", type=int)
    args = parser.parse_args(argv)

    if args.command == "embed-posts":
        from app.services.embedding_service import embed_missing_past_posts  # loads Gemini client

        with Session(engine) as session:
            count = embed_missing_past_posts(session, args.brand_id)
        print(f"Embedded {count} past post(s) for brand {args.brand_id}.")
        return 0

    try:
        password = prompt_password()
        with Session(engine) as session:
            user = create_admin(session, args.email, password)
    except CliError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Created admin {user.email} (id {user.id}). They can now log in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
