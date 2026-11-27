
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import User
from app.security.password import hash_password, verify_password
from app.schemas.user import UserCreate


class UserService:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_username(self, username: str) -> User | None:
        statement = select(User).where(User.username == username)
        return self.db.scalar(statement)

    def create_user(self, user_data: UserCreate) -> User:
        user = User(
            username=user_data.username,
            email=str(user_data.email) if user_data.email else None,
            hashed_password=hash_password(user_data.password),
            role="public",
            is_active=True,
        )

        self.db.add(user)

        try:
            self.db.commit()
            self.db.refresh(user)
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Username or email already exists")

        return user

    def authenticate(
        self,
        username: str,
        password: str,
    ) -> User | None:
        user = self.get_by_username(username)

        if user is None:
            return None

        if not verify_password(password, user.hashed_password):
            return None

        if not user.is_active:
            return None

        return user
