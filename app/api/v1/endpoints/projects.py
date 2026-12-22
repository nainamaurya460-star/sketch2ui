import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user_optional
from app.models.user import User
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/projects", tags=["Projects"])


def _normalize_guest_session_id(x_guest_session_id: Optional[str]) -> Optional[str]:
    if x_guest_session_id and x_guest_session_id.strip():
        return x_guest_session_id.strip()
    return None


def _authorize_project_access(
    project: Project,
    current_user: Optional[User],
    guest_id: Optional[str],
    action: str = "access",
) -> None:
    """Enforces strict tenant isolation for both authenticated users and guest sessions."""
    if project.user_id is not None:
        if not current_user or current_user.id != project.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied to {action} this project",
            )
        return

    if project.guest_session_id is not None:
        if not guest_id or guest_id != project.guest_session_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied to {action} this project",
            )
    elif guest_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied to {action} this project",
        )


@router.get("", response_model=List[ProjectResponse])
def list_projects(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_id: Optional[str] = Header(default=None, alias="X-Guest-Session-Id"),
):
    """
    Returns list of projects belonging to the current user.
    If unauthenticated (Guest Mode), returns only projects matching X-Guest-Session-Id,
    or [] if no guest session header is supplied.
    """
    if current_user:
        projects = (
            db.query(Project)
            .filter(Project.user_id == current_user.id)
            .order_by(Project.updated_at.desc())
            .all()
        )
    else:
        guest_id = _normalize_guest_session_id(x_guest_session_id)
        if not guest_id:
            return []
        projects = (
            db.query(Project)
            .filter(Project.user_id.is_(None), Project.guest_session_id == guest_id)
            .order_by(Project.updated_at.desc())
            .all()
        )
    return projects


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_id: Optional[str] = Header(default=None, alias="X-Guest-Session-Id"),
):
    """
    Creates a new project record.
    Associates with authenticated user if logged in, or scopes to X-Guest-Session-Id in Guest Mode.
    """
    user_id = current_user.id if current_user else None
    guest_id = None if current_user else _normalize_guest_session_id(x_guest_session_id)
    new_project = Project(
        user_id=user_id,
        guest_session_id=guest_id,
        title=payload.title or "Untitled Wireframe",
        thumbnail_url=payload.thumbnail_url or "",
        ast_json=payload.ast_json,
        jsx_code=payload.jsx_code or "",
        tailwind_code=payload.tailwind_code or ""
    )
    try:
        db.add(new_project)
        db.commit()
        db.refresh(new_project)
    except Exception:
        db.rollback()
        raise
    return new_project


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_id: Optional[str] = Header(default=None, alias="X-Guest-Session-Id"),
):
    """
    Retrieves a single project by ID with tenant and guest session isolation checks.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    guest_id = _normalize_guest_session_id(x_guest_session_id)
    _authorize_project_access(project, current_user, guest_id, action="access")

    return project


@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_id: Optional[str] = Header(default=None, alias="X-Guest-Session-Id"),
):
    """
    Updates an existing project record with tenant and guest session isolation checks.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    guest_id = _normalize_guest_session_id(x_guest_session_id)
    _authorize_project_access(project, current_user, guest_id, action="modify")

    try:
        if payload.title is not None:
            project.title = payload.title
        if payload.thumbnail_url is not None:
            project.thumbnail_url = payload.thumbnail_url
        if payload.ast_json is not None:
            project.ast_json = payload.ast_json
        if payload.jsx_code is not None:
            project.jsx_code = payload.jsx_code
        if payload.tailwind_code is not None:
            project.tailwind_code = payload.tailwind_code

        db.commit()
        db.refresh(project)
    except Exception:
        db.rollback()
        raise
    return project


@router.delete("/{project_id}", status_code=status.HTTP_200_OK)
def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    x_guest_session_id: Optional[str] = Header(default=None, alias="X-Guest-Session-Id"),
):
    """
    Deletes an existing project record with tenant and guest session validation.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    guest_id = _normalize_guest_session_id(x_guest_session_id)
    _authorize_project_access(project, current_user, guest_id, action="delete")

    try:
        db.delete(project)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "status": "success",
        "message": f"Project '{project_id}' deleted successfully",
        "id": project_id
    }
