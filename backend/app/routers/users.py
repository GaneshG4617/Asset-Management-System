from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.access import ADMIN_ROLE, USER_ROLE, normalize_permissions, operator_permissions
from app.core.database import get_db
from app.core.deps import require_admin
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate, UserListOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

LAST_ADMIN = "Promote another user to Admin first. There must always be one Admin."
ALLOWED_ROLES = {ADMIN_ROLE, USER_ROLE}


def _clean_permissions(raw: dict[str, str] | None) -> dict[str, str]:
    try:
        return normalize_permissions(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _parse_role(value: str) -> str:
    role = value.strip()
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Role must be Admin or User")
    return role


def _active_admin_count(db: Session) -> int:
    return (
        db.query(User)
        .filter(User.role == ADMIN_ROLE, User.is_active.is_(True))
        .count()
    )


def _demote_other_admins(db: Session, keep_id: int | None = None) -> None:
    query = db.query(User).filter(User.role == ADMIN_ROLE)
    if keep_id is not None:
        query = query.filter(User.id != keep_id)
    for admin in query.all():
        admin.role = USER_ROLE
        admin.permissions = operator_permissions()
        admin.is_active = True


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
    role = _parse_role(body.role)
    if role == ADMIN_ROLE:
        _demote_other_admins(db)
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
        role=role,
        permissions={} if role == ADMIN_ROLE else _clean_permissions(body.permissions),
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
    if "role" in data and data["role"] is not None:
        data["role"] = _parse_role(data["role"])
    if "permissions" in data:
        data["permissions"] = _clean_permissions(data["permissions"])
    if "full_name" in data and data["full_name"] is not None:
        data["full_name"] = data["full_name"].strip()

    next_role = data.get("role", user.role)
    next_active = data.get("is_active", user.is_active)
    becoming_admin = next_role == ADMIN_ROLE and next_active is True
    losing_admin = user.role == ADMIN_ROLE and user.is_active and not becoming_admin
    if losing_admin and _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail=LAST_ADMIN)
    if becoming_admin:
        _demote_other_admins(db, keep_id=user.id)
        data["role"] = ADMIN_ROLE
        data["permissions"] = {}
        data["is_active"] = True

    for key, value in data.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role == ADMIN_ROLE and user.is_active:
        raise HTTPException(
            status_code=400,
            detail="Promote another user to Admin first, then you can delete this account.",
        )
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")
    db.delete(user)
    db.commit()
    return Response(status_code=204)
