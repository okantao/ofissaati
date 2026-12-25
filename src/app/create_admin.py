"""Bölüm sekreteri hesabı açar: python -m app.create_admin --email ... --name ..."""

import argparse
import getpass
import sys

from pydantic import ValidationError

from app.db import SessionLocal
from app.models import UserRole
from app.schemas.user import AccountFields
from app.services.errors import AppError
from app.services.users import create_user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bölüm sekreteri (admin) hesabı oluşturur.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    # Şifre argüman olarak alınmaz; kabuk geçmişinde kalmasın.
    password = getpass.getpass("Şifre: ")

    try:
        fields = AccountFields(email=args.email, full_name=args.name, password=password)
    except ValidationError as exc:
        invalid = ", ".join(str(error["loc"][0]) for error in exc.errors())
        print(f"Geçersiz alan: {invalid}", file=sys.stderr)
        return 1

    with SessionLocal() as session:
        try:
            create_user(session, role=UserRole.ADMIN, **fields.model_dump())
        except AppError as exc:
            print(exc.message, file=sys.stderr)
            return 1
    print(f"Hesap oluşturuldu: {fields.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
