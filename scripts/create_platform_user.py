#!/usr/bin/env python3
"""Create a platform identity; password is read interactively and never logged."""
import argparse
import getpass
import uuid

from passlib.context import CryptContext

from app.platform_database import create_platform_session_factory
from app.platform_models import PlatformUser

parser = argparse.ArgumentParser()
parser.add_argument("--username", required=True)
parser.add_argument("--super-admin", action="store_true")
args = parser.parse_args()
password = getpass.getpass("New password (minimum 12 characters): ")
if len(password) < 12 or len(password.encode("utf-8")) > 72:
    raise SystemExit("Password must contain 12-72 UTF-8 bytes")
factory = create_platform_session_factory()
db = factory()
try:
    if db.query(PlatformUser).filter_by(username=args.username).first():
        raise SystemExit("Username already exists")
    db.add(PlatformUser(
        id=str(uuid.uuid4()), username=args.username,
        password_hash=CryptContext(schemes=["bcrypt"], deprecated="auto").hash(password),
        is_active=True, is_platform_super_admin=args.super_admin,
    ))
    db.commit()
    print("Platform user created.")
finally:
    db.close()
