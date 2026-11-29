from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, unauthorized
from app.core.config import UPLOAD_PATH
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.db.models import User
from app.schemas.auth import LoginRequest, ProfileUpdateRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
AVATAR_DIR = UPLOAD_PATH / "avatars"
AVATAR_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
# Equalize password verification work for unknown accounts.
_DUMMY_HASH = hash_password("unused-dummy-password")


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = str(body.email).strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(409, "Email already registered")
    user = User(email=email, full_name=body.full_name, hashed_password=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered") from None
    db.refresh(user)
    return TokenResponse(access_token=create_access_token({"sub": str(user.id)}), user_id=user.id, email=user.email, full_name=user.full_name)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    email = str(body.email).strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    valid = verify_password(body.password, user.hashed_password if user else _DUMMY_HASH)
    if not user or not valid or not user.is_active:
        raise unauthorized("Invalid email or password")
    return TokenResponse(access_token=create_access_token({"sub": str(user.id)}), user_id=user.id, email=user.email, full_name=user.full_name)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdateRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if body.full_name is not None and not body.full_name.strip():
        raise HTTPException(400, "Full name cannot be empty")
    for field in ("full_name", "bio", "job_title", "organization"):
        value = getattr(body, field)
        if value is not None:
            setattr(user, field, value.strip() or None)
    user.updated_at = datetime.utcnow(); db.commit(); db.refresh(user)
    return user


def _serve_avatar(user: User):
    if not user.avatar_path or not Path(user.avatar_path).exists():
        raise HTTPException(404, "No avatar set")
    return FileResponse(user.avatar_path, headers={"Cache-Control": "max-age=3600"})


@router.post("/me/avatar", response_model=UserOut)
async def upload_avatar(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if file.content_type not in AVATAR_TYPES:
        raise HTTPException(400, "Only PNG, JPEG, or WebP images are allowed")
    content = await file.read()
    if not content or len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Avatar must be between 1 byte and 5 MB")
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    if user.avatar_path:
        Path(user.avatar_path).unlink(missing_ok=True)
    destination = AVATAR_DIR / f"user_{user.id}.{AVATAR_TYPES[file.content_type]}"
    destination.write_bytes(content)
    user.avatar_path = str(destination); db.commit(); db.refresh(user)
    return user


@router.delete("/me/avatar", response_model=UserOut)
def delete_avatar(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.avatar_path:
        Path(user.avatar_path).unlink(missing_ok=True)
    user.avatar_path = None; db.commit(); db.refresh(user)
    return user


@router.get("/users/{user_id}/avatar")
def get_avatar(user_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    return _serve_avatar(user)
