import json
import secrets
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    SESSION_COOKIE_NAME,
    create_user_session,
    extract_token,
    get_current_user,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.db_models import AuthenticationAccount, Session as DBSession, User, UserSettings
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserOut

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


async def _serialize_user(db: AsyncSession, user: User) -> UserOut:
    res = await db.execute(
        select(AuthenticationAccount.provider).where(AuthenticationAccount.user_id == user.id)
    )
    providers = sorted(set(res.scalars().all()))
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
        providers=providers,
        created_at=user.created_at,
    )


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.SESSION_EXPIRE_HOURS * 3600,
        path="/",
    )


async def _ensure_user_settings(db: AsyncSession, user_id: str) -> None:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    if not res.scalar_one_or_none():
        db.add(UserSettings(user_id=user_id))
        await db.commit()


async def _upsert_oauth_user(
    db: AsyncSession,
    provider: str,
    provider_user_id: str,
    email: str,
    full_name: str,
    avatar_url: Optional[str] = None,
) -> User:
    acc_res = await db.execute(
        select(AuthenticationAccount).where(
            AuthenticationAccount.provider == provider,
            AuthenticationAccount.provider_user_id == provider_user_id,
        )
    )
    acc = acc_res.scalar_one_or_none()
    if acc:
        user_res = await db.execute(select(User).where(User.id == acc.user_id))
        user = user_res.scalar_one()
        return user

    user_res = await db.execute(select(User).where(User.email == email.lower()))
    user = user_res.scalar_one_or_none()
    if not user:
        user = User(
            email=email.lower(),
            full_name=full_name or email.split("@")[0],
            avatar_url=avatar_url,
        )
        db.add(user)
        await db.flush()

    db.add(
        AuthenticationAccount(
            user_id=user.id,
            provider=provider,
            provider_user_id=provider_user_id,
            provider_email=email.lower(),
        )
    )
    await db.commit()
    await db.refresh(user)
    await _ensure_user_settings(db, user.id)
    return user


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register_email(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    email = payload.email.lower().strip()
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()

    db.add(
        AuthenticationAccount(
            user_id=user.id,
            provider="email",
            provider_user_id=email,
            provider_email=email,
        )
    )
    db.add(UserSettings(user_id=user.id))
    await db.commit()
    await db.refresh(user)

    token = await create_user_session(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_session_cookie(response, token)
    return AuthResponse(user=await _serialize_user(db, user), access_token=token)


@router.post("/login", response_model=AuthResponse)
async def login_email(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    email = payload.email.lower().strip()
    res = await db.execute(select(User).where(User.email == email))
    user = res.scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = await create_user_session(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_session_cookie(response, token)
    return AuthResponse(user=await _serialize_user(db, user), access_token=token)


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _serialize_user(db, current_user)


@router.post("/logout")
async def logout(
    response: Response,
    token: Optional[str] = Depends(extract_token),
    db: AsyncSession = Depends(get_db),
):
    if token:
        digest = hash_token(token)
        res = await db.execute(select(DBSession).where(DBSession.token_hash == digest))
        sess = res.scalar_one_or_none()
        if sess:
            sess.revoked_at = datetime.now(timezone.utc)
            await db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/providers")
async def auth_providers_status():
    return {
        "google_enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "apple_enabled": bool(settings.APPLE_CLIENT_ID and settings.APPLE_TEAM_ID),
        "email_enabled": True,
    }


@router.get("/google/login")
async def google_login():
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env.",
        )
    state = secrets.token_urlsafe(24)
    params = urlencode(
        {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "select_account",
            "state": state,
        }
    )
    return RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/google/callback")
async def google_callback(
    code: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured.")

    async with httpx.AsyncClient(timeout=15) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Google OAuth token exchange failed.")
        tokens = token_resp.json()

        userinfo_resp = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Failed to fetch Google user profile.")
        profile = userinfo_resp.json()

    user = await _upsert_oauth_user(
        db=db,
        provider="google",
        provider_user_id=profile["sub"],
        email=profile["email"],
        full_name=profile.get("name", ""),
        avatar_url=profile.get("picture"),
    )
    session_token = await create_user_session(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL}/?auth_token={session_token}")
    _set_session_cookie(redirect, session_token)
    return redirect


@router.get("/apple/login")
async def apple_login():
    if not settings.APPLE_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail="Apple Sign-In is not configured. Set APPLE_CLIENT_ID, APPLE_TEAM_ID, APPLE_KEY_ID, and APPLE_PRIVATE_KEY in backend .env.",
        )
    state = secrets.token_urlsafe(24)
    params = urlencode(
        {
            "client_id": settings.APPLE_CLIENT_ID,
            "redirect_uri": settings.APPLE_REDIRECT_URI,
            "response_type": "code id_token",
            "response_mode": "form_post",
            "scope": "name email",
            "state": state,
        }
    )
    return RedirectResponse(url=f"https://appleid.apple.com/auth/authorize?{params}")


@router.post("/apple/callback")
async def apple_callback(
    request: Request,
    id_token: str = Form(...),
    user_json: Optional[str] = Form(default=None, alias="user"),
    db: AsyncSession = Depends(get_db),
):
    if not settings.APPLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Apple Sign-In is not configured.")

    try:
        # Verify Apple ID token against Apple's JWKS
        async with httpx.AsyncClient(timeout=15) as client:
            jwks_resp = await client.get("https://appleid.apple.com/auth/keys")
            jwks = jwks_resp.json()
        header = jwt.get_unverified_header(id_token)
        key_data = next((k for k in jwks["keys"] if k["kid"] == header["kid"]), None)
        if not key_data:
            raise HTTPException(status_code=401, detail="Invalid Apple signing key.")
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(key_data))
        claims = jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=settings.APPLE_CLIENT_ID,
            issuer="https://appleid.apple.com",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid Apple ID token: {exc}") from exc

    full_name = ""
    if user_json:
        try:
            u = json.loads(user_json)
            name_obj = u.get("name", {})
            full_name = f"{name_obj.get('firstName', '')} {name_obj.get('lastName', '')}".strip()
        except Exception:
            pass

    email = claims.get("email") or f"{claims['sub']}@privaterelay.appleid.com"
    user = await _upsert_oauth_user(
        db=db,
        provider="apple",
        provider_user_id=claims["sub"],
        email=email,
        full_name=full_name or "Apple User",
    )
    session_token = await create_user_session(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL}/?auth_token={session_token}", status_code=303)
    _set_session_cookie(redirect, session_token)
    return redirect
