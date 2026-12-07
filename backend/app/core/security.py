import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, status
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.db_models import Session as DBSession, User

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SESSION_COOKIE_NAME = "assistant_session"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def generate_session_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_user_session(
    db: AsyncSession,
    user: User,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> str:
    raw_token = generate_session_token()
    token_digest = hash_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.SESSION_EXPIRE_HOURS)

    db_session = DBSession(
        user_id=user.id,
        token_hash=token_digest,
        user_agent=user_agent[:500] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
        expires_at=expires_at,
    )
    db.add(db_session)
    await db.commit()
    return raw_token


async def get_user_from_token(db: AsyncSession, raw_token: str) -> Optional[User]:
    if not raw_token:
        return None
    token_digest = hash_token(raw_token)
    now = datetime.now(timezone.utc)

    stmt = (
        select(DBSession, User)
        .join(User, DBSession.user_id == User.id)
        .where(
            DBSession.token_hash == token_digest,
            DBSession.revoked_at.is_(None),
            DBSession.expires_at > now,
            User.is_active.is_(True),
        )
    )
    result = await db.execute(stmt)
    row = result.first()
    if not row:
        return None
    db_sess, user = row
    db_sess.last_seen_at = now
    await db.commit()
    return user


def extract_token(
    authorization: Optional[str] = Header(default=None),
    session_cookie: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return session_cookie


async def get_current_user(
    token: Optional[str] = Depends(extract_token),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    user = await get_user_from_token(db, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    return user
