from abc import ABC, abstractmethod
from datetime import datetime

from scout.features.auth.domain import User


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: str) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    async def roles_for(self, user_id: str) -> list[str]: ...

    @abstractmethod
    async def create_session(self, user_id: str, jti: str, expires_at: datetime) -> None: ...

    @abstractmethod
    async def is_session_active(self, user_id: str, jti: str) -> bool: ...

    @abstractmethod
    async def revoke_session(self, user_id: str, jti: str) -> None: ...
