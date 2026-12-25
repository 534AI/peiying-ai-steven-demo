"""认证路由：登录签发 JWT、获取当前用户。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.common.schemas import ok
from app.core.config import settings
from app.core.db.session import get_db
from app.core.security import create_access_token, get_current_user
from app.modules.accounts.models import User
from app.modules.accounts.schemas import Token, UserLogin, UserRead
from app.modules.accounts.service import authenticate_user

router = APIRouter(prefix=f"{settings.API_V1_PREFIX}/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(body: UserLogin, db: Session = Depends(get_db)) -> Token:
    user = authenticate_user(db, body.username, body.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=user.username)
    return Token(access_token=token)


@router.get("/me")
def me(current_user: User = Depends(get_current_user)) -> dict:
    return ok(data=UserRead.model_validate(current_user).model_dump())
