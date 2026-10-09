from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.access import ADMIN_ROLE, USER_ROLE, normalize_permissions
from app.core.database import get_db
from app.core.deps import require_admin
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate, UserListOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

LAST_ADMIN = "At least one active Admin is required. Make another account Admin first."
OWN_ROLE_OR_STATUS = "You cannot change your own role or status. Ask another Admin to do it."
OWN_ACCOUNT_DELETE = "You cannot delete your own account."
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


def _is_active_admin(user: User) -> bool:
    return user.role == ADMIN_ROLE and bool(user.is_active)


def _require_another_active_admin(db: Session, user: User) -> None:
    """Refuse to remove the last active Admin.

    The active Admin rows are locked first, so two Admins removing each other at the
    same moment cannot both succeed and leave nobody in charge.
    """
    others = (
        db.query(User.id)
        .filter(User.role == ADMIN_ROLE, User.is_active.is_(True), User.id != user.id)
        .with_for_update()
        .all()
    )
    if not others:
        raise HTTPException(status_code=400, detail=LAST_ADMIN)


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
    # An Admin can use every module, so stored permissions only apply to Users.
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
    current_user: User = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    data = body.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"] is not None:
        data["full_name"] = data["full_name"].strip()
    if data.get("role") is None:
        data.pop("role", None)
    else:
        data["role"] = _parse_role(data["role"])
    if data.get("is_active") is None:
        data.pop("is_active", None)

    next_role = data.get("role", user.role)
    next_active = data.get("is_active", user.is_active)
    changes_access = next_role != user.role or next_active != user.is_active

    if changes_access and user.id == current_user.id:
        raise HTTPException(status_code=400, detail=OWN_ROLE_OR_STATUS)
    if _is_active_admin(user) and not (next_role == ADMIN_ROLE and next_active):
        _require_another_active_admin(db, user)

    if next_role == ADMIN_ROLE:
        data["permissions"] = {}
    elif "permissions" in data:
        data["permissions"] = _clean_permissions(data["permissions"])
    elif user.role == ADMIN_ROLE:
        # A former Admin gets only the access that is chosen for them, none by default.
        data["permissions"] = {}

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
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail=OWN_ACCOUNT_DELETE)
    if _is_active_admin(user):
        _require_another_active_admin(db, user)
    db.delete(user)
    db.commit()
    return Response(status_code=204)
