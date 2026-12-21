"""Request dependencies: database session and the signed-in analyst."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import security
from .database import get_db
from .models import Analyst

_bearer = HTTPBearer(auto_error=False)


def get_current_analyst(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Analyst:
    """Every endpoint except sign-in requires a valid token, so every
    action is attributable to the analyst who did it."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to use this app.",
        )
    payload = security.decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Sign in again.",
        )
    analyst = db.query(Analyst).filter_by(id=int(payload["sub"])).first()
    if analyst is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is no longer valid. Sign in again.",
        )
    return analyst
