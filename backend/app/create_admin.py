"""Create the first (or another) admin from the command line.

    python -m app.create_admin
    python -m app.create_admin --email head@institute.com --name "Head of Programs"
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .migrate import run_migrations
from .models import User
from .security import hash_password
from .validators import EMAIL_RE, check_password


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--name")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    run_migrations(engine)
    email = (a.email or input("Admin e-mail: ")).strip().lower()
    if not EMAIL_RE.match(email):
        sys.exit("That is not a valid e-mail address.")
    name = (a.name or input("Full name: ")).strip() or "Program Admin"
    pw = getpass.getpass("Password (min 8 characters): ")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    try:
        check_password(pw, email)
    except Exception as e:
        sys.exit(getattr(e, "detail", str(e)))
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            sys.exit("A user with that e-mail already exists.")
        db.add(User(email=email, password_hash=hash_password(pw), full_name=name, role="admin"))
        db.commit()
    print(f"Admin {email} created. Sign in on the Staff tab.")


if __name__ == "__main__":
    main()
