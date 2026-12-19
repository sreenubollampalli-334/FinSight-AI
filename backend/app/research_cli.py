"""Create an administrator with an interactive password."""
import argparse
from getpass import getpass

from email_validator import validate_email
from app.auth.service import register
from app.database.session import SessionLocal
from app.models.enums import UserRole


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    password = getpass("Password (minimum 12 characters): ")
    if len(password) < 12 or len(password) > 1024 or password != getpass("Confirm password: "):
        parser.error("Invalid password or confirmation")
    email = validate_email(args.email, check_deliverability=False).normalized
    with SessionLocal() as db:
        user = register(db, email, args.name, password, UserRole.ADMIN)
    print(f"Administrator created: {user.id}")


if __name__ == "__main__":
    main()
