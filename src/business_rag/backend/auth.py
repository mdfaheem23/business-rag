import os
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

SECRET = os.environ["JWT_SECRET"]   # loaded from .env in backend/__init__.py
hasher = PasswordHash.recommended()
bearer = HTTPBearer()


def create_token(user_id, role):
    exp = datetime.now(timezone.utc) + timedelta(hours=1)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp}, SECRET, "HS256")


def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        data = jwt.decode(creds.credentials, SECRET, ["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    return {"user_id": data["sub"], "role": data["role"]}
