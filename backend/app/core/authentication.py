from datetime import datetime, timezone
from app.core.common import AppError
from app.core.security import hash_password, issue_token, verify_password
from app.repos.authentication import (
    find_user_by_email, 
    find_user_by_id, 
    insert_user,
    update_user_profile,
)
from app.types.authentication import (
    AuthenticationPayload,
    Identity,
    UserPublic,
    UserRole,
    UserRow,
)
from app.repos.database import UniqueConstraintViolationError


def _to_public(row: UserRow) -> UserPublic:
    return UserPublic(
        id=row.id, 
        name=row.name, 
        email=row.email, 
        role=row.role,
        avatarUrl=row.avatar_url,  # 新增
    )


def register(
    name: str, email: str, password: str, role: UserRole
) -> AuthenticationPayload:
    existing_user = find_user_by_email(email)
    if existing_user is not None:
        raise AppError(409, "Email is already registered")
    password_hash = hash_password(password)
    created_at = datetime.now(timezone.utc).isoformat()
    try:
        user = insert_user(
            name=name,
            email=email,
            password_hash=password_hash,
            role=role,
            created_at=created_at,
        )
    except UniqueConstraintViolationError:
        raise AppError(409, "Email is already registered") from None
    token = issue_token(user.id, user.role)
    return AuthenticationPayload(token=token, user=_to_public(user))


def login(
    email: str,
    password: str,
) -> AuthenticationPayload:
    user = find_user_by_email(email)
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(401, "Invalid email or password")
    token = issue_token(user.id, user.role)
    return AuthenticationPayload(token=token, user=_to_public(user))


def me(identity: Identity) -> UserPublic:
    user = find_user_by_id(identity.user_id)
    if user is None:
        raise AppError(401, "Session expired, please log in again")
    return _to_public(user)


def update_profile(
    identity: Identity, *, name: str | None, avatar_url: str | None
) -> UserPublic:
    if avatar_url and (
        not avatar_url.startswith("/api/uploads/") or len(avatar_url) > 300
    ):
        raise AppError(400, "Invalid avatar URL")

    user = update_user_profile(identity.user_id, name=name, avatar_url=avatar_url)
    if user is None:
        raise AppError(401, "Session expired, please log in again")
    return _to_public(user)
