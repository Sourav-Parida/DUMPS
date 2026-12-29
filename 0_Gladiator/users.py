from datetime import datetime
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from shero_backend.models.user import User, UserSession

def get_user(db: Session, user_id: str) -> User | None:
    """Find a user by ID."""
    return db.get(User, user_id)

def get_user_by_email(db: Session, email: str) -> User | None:
    """Find a user by normalized email address."""
    return db.scalar(select(User).where(User.email == email.strip().lower()))

def get_user_by_name(db: Session, name: str) -> User | None:
    """Find a user by login name."""
    return db.scalar(select(User).where(User.name == name.strip()))

def create_user(db: Session, name: str, email: str, password_hash: str, role: str = "customer") -> User:
    """Add a user with a pre-hashed password."""
    user = User(name=name, email=email.strip().lower(), password_hash=password_hash, role=role)
    db.add(user)
    db.flush()
    return user

def create_session(db: Session, user_id: str, token_hash: str, expires_at: datetime) -> UserSession:
    """Persist a refresh-token session."""
    session = UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    db.add(session)
    db.flush()
    return session

def get_active_session(db: Session, token_hash: str, now: datetime) -> UserSession | None:
    """Find a non-revoked session by its refresh-token hash."""
    return db.scalar(select(UserSession).join(User).where(
        UserSession.token_hash == token_hash, UserSession.revoked_at.is_(None),
        UserSession.expires_at > now, User.is_active.is_(True)))

def revoke_session(db: Session, session: UserSession, now: datetime) -> None:
    """Mark a session revoked at logout."""
    session.revoked_at = now
    db.flush()


def save_user(db: Session, user_id: str, name: str, email: str, password_hash: str,
            role: str, is_active: bool) -> User:
    """Create or update a user during imports."""
    user = db.get(User, user_id)
    existing = get_user_by_email(db, email)
    if (user is not None and user.email != email) or (existing is not None and existing.id != user_id):
        raise ValueError("User ID or email belongs to a different account")
    if user is None:
        user = User(id=user_id, name=name, email=email, password_hash=password_hash,
                    role=role, is_active=is_active)
        db.add(user)
    else:
        user.name, user.password_hash, user.role, user.is_active = name, password_hash, role, is_active
    db.flush()
    return user


def lock_reviewer_assignment(db: Session) -> None:
    """Serialize assignment before reading workloads in the configured SQLite database."""
    if db.get_bind().dialect.name != "sqlite":
        raise NotImplementedError("Reviewer assignment locking requires SQLite")
    # Even a no-op UPDATE acquires SQLite's transaction-scoped writer lock.
    db.execute(update(User).where(User.id == "").values(is_active=User.is_active))


def least_busy_reviewer(db: Session, open_statuses: tuple[str, ...]) -> User | None:
    """Find the active reviewer with the fewest open tickets, breaking ties by ID."""
    from shero_backend.models.ticket import Ticket

    workload = (
        select(Ticket.assigned_reviewer_id, func.count(Ticket.id).label("total"))
        .where(Ticket.status.in_(open_statuses))
        .group_by(Ticket.assigned_reviewer_id)
        .subquery()
    )
    return db.scalar(
        select(User).outerjoin(workload, workload.c.assigned_reviewer_id == User.id)
        .where(User.role == "reviewer", User.is_active.is_(True))
        .order_by(func.coalesce(workload.c.total, 0), User.id).limit(1)
    )


def list_active_reviewers(db: Session) -> list[User]:
    """List active reviewers for administrative assignment."""
    return list(db.scalars(select(User).where(User.role == "reviewer", User.is_active.is_(True))
                        .order_by(User.name, User.id)))
