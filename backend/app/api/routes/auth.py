from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import admin_only, audit, get_current_user
from app.core.security import create_access_token, hash_password, login_limiter, stream_tickets, verify_password
from app.db.models import User
from app.db.session import get_db
from app.schemas import LoginIn, Page, PasswordChange, TokenOut, UserCreate, UserOut, UserUpdate

router = APIRouter(tags=["auth"])

# Equalise timing between unknown emails and wrong passwords.
_DUMMY_HASH = hash_password("timing-equaliser-password-1")


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else '?'}:{body.email.lower()}"
    if not login_limiter.hit(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Try again in a minute.")
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    ok = verify_password(body.password, user.hashed_password if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        audit(db, request, user, "auth.login_failed", "user", user.id if user else None, email=body.email.lower())
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    user.last_login_at = datetime.utcnow().replace(microsecond=0)
    audit(db, request, user, "auth.login", "user", user.id)
    db.commit()
    token, expires = create_access_token(user.id, user.role)
    return TokenOut(access_token=token, expires_in=expires, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.hashed_password = hash_password(body.new_password)
    audit(db, request, user, "auth.password_changed", "user", user.id)
    db.commit()


@router.post("/auth/stream-ticket")
def stream_ticket(user: User = Depends(get_current_user)):
    return {"ticket": stream_tickets.issue(user.id), "expires_in": stream_tickets.ttl}


@router.get("/users", response_model=Page[UserOut])
def list_users(page: int = 1, page_size: int = 50, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    page_size = min(max(page_size, 1), 200)
    total = db.scalar(select(func.count()).select_from(User)) or 0
    items = db.scalars(select(User).order_by(User.id).offset((max(page, 1) - 1) * page_size).limit(page_size)).all()
    return Page(items=[UserOut.model_validate(u) for u in items], total=total, page=page, page_size=page_size)


@router.get("/users/directory")
def user_directory(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Minimal list used for assignment pickers (any signed-in user)."""
    users = db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(("admin", "controller"))).order_by(User.full_name)).all()
    return [{"id": u.id, "full_name": u.full_name, "role": u.role} for u in users]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, actor: User = Depends(admin_only), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    user = User(email=body.email.lower(), full_name=body.full_name, role=body.role, hashed_password=hash_password(body.password))
    db.add(user)
    db.flush()
    audit(db, request, actor, "user.created", "user", user.id, email=user.email, role=user.role)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, request: Request, actor: User = Depends(admin_only), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == actor.id and (body.role not in (None, "admin") or body.is_active is False):
        raise HTTPException(400, "You cannot demote or deactivate your own account")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v)
    audit(db, request, actor, "user.updated", "user", user.id, **changes)
    db.commit()
    return user
