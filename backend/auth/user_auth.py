
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from fastapi import Request, Depends, HTTPException, Response
from database.models import UserSession
from database.database import get_db

def authenticate_session(request: Request, response: Response, db: Session = Depends(get_db)) -> UserSession:
    session_id = request.cookies.get("user_session_id")
    if not session_id:
        return create_new_session(response, db)
    db_session = db.query(UserSession).filter(UserSession.session_id == session_id).first()
    if db_session and db_session.expires_at > datetime.now(timezone.utc).replace(tzinfo=None):
        return db_session
    if db_session:
        db.delete(db_session)
        db.commit()
        return create_new_session(response, db)
    return create_new_session(response, db)

def authenticate_user(usersession: UserSession = Depends(authenticate_session)) -> UserSession:
    if usersession.user_id is not None:
        return usersession
    raise HTTPException(status_code=401, detail="Użytkownik nie jest zalogowany lub sesja wygasła.")

def create_new_session(response: Response, db: Session, user_id: int = None) -> UserSession:
    session_id = str(uuid.uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(days=1)
    new_session = UserSession(session_id=session_id, user_id=user_id, created_at=datetime.now(timezone.utc), expires_at=expires_at)
    db.add(new_session)
    db.commit() 
    response.set_cookie(key="user_session_id", value=session_id, httponly=True, secure=True, samesite="Lax", path="/", expires=expires_at)
    return new_session

def attach_user_to_session(db_session: UserSession, response: Response, user_id: int, db: Session) -> UserSession:
    if db_session.user_id:
        raise HTTPException(status_code=400, detail="Użytkonik jest już zalogowany w tej sesji.")
    if db_session:
        new_session_id = str(uuid.uuid4())
        db_session.session_id = new_session_id
        db_session.user_id = user_id
        new_expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        db_session.expires_at = new_expires_at
        db.commit()
        response.set_cookie(key="user_session_id", value=new_session_id, httponly=True, secure=True, samesite="Lax", path="/", expires=new_expires_at)
        return db_session
    raise HTTPException(status_code=404, detail="Session not found")