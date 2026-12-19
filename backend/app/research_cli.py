"""Provision an isolated inactive owner for local multi-agent research."""
import argparse

from app.config import get_settings
from app.core.exceptions import AppError
from app.database.session import SessionLocal
from app.services.research_service import provision_dev_user


def main():
    parser = argparse.ArgumentParser(description="FinSight local research administration")
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("provision-dev-user")
    provision.add_argument("--id")
    args = parser.parse_args()
    try:
        with SessionLocal() as db:
            identifier = provision_dev_user(db, get_settings(), args.id)
        print(f"RESEARCH_DEV_USER_ID={identifier}")
        return 0
    except (AppError, ValueError):
        print("Failed to provision the dedicated local research user.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
