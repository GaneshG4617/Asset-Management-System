from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import USER_ROLE, normalize_permissions
from app.core.database import get_db
from app.core.deps import require_admin
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate, UserListOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

LAST_ADMIN = "Cannot deactivate the last Admin account."


def _clean_permissions(raw: dict[str, str] | None) -> dict[str, str]:
    try:
        return normalize_permissions(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _active_admin_count(db: Session) -> int:
    return (
        db.query(User)
        .filter(User.role == "Admin", User.is_active.is_(True))
        .count()
    )


@router.get("", response_model=list[UserListOut])
@router.get("/", response_model=list[UserListOut], include_in_schema=False)
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return db.query(User).order_by(User.full_name, User.email).all()


@router.post("", response_model=UserListOut, status_code=201)
@router.post("/", response_model=UserListOut, status_code=201, include_in_schema=False)
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    email = str(body.email).strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
        role=USER_ROLE,
        permissions=_clean_permissions(body.permissions),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.put("/{user_id}", response_model=UserListOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    data = body.model_dump(exclude_unset=True)
    if "permissions" in data:
        data["permissions"] = _clean_permissions(data["permissions"])
    if "full_name" in data and data["full_name"] is not None:
        data["full_name"] = data["full_name"].strip()
    if data.get("is_active") is False and user.role == "Admin" and user.is_active:
        if _active_admin_count(db) <= 1:
            raise HTTPException(status_code=400, detail=LAST_ADMIN)

    for key, value in data.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user
