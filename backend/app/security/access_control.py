"""
Access Control — enforced at the data layer.
The LLM prompt alone is NOT the security boundary.

User context is passed to every tool call.
Customer users are restricted to their own account_id.
Internal support has broader access.
"""
from typing import Optional
from pydantic import BaseModel


class UserContext(BaseModel):
    """Represents the authenticated user making a request."""
    user_id: str
    role: str  # "customer" | "internal_support"
    account_id: Optional[str] = None  # customers must have this set

    @property
    def is_customer(self) -> bool:
        return self.role == "customer"

    @property
    def is_internal_support(self) -> bool:
        return self.role == "internal_support"


class AccessDeniedError(Exception):
    """Raised when a user attempts to access data they are not authorised to see."""
    pass


def require_account_access(user: UserContext, requested_account_id: str) -> None:
    """
    Ensure the user is allowed to access the given account.
    Raises AccessDeniedError if the customer is accessing another account's data.
    Internal support users always pass.
    """
    if user.is_internal_support:
        return  # internal support has system-wide access

    if user.account_id is None:
        raise AccessDeniedError(
            "Customer user context is missing account_id. Access denied."
        )

    if user.account_id != requested_account_id:
        raise AccessDeniedError(
            f"Access denied: you are not authorised to access account '{requested_account_id}'."
        )


def get_effective_account_id(user: UserContext, requested_account_id: Optional[str]) -> Optional[str]:
    """
    Return the account_id filter to apply to database queries.

    - If the user is a customer, always return their own account_id
      (ignoring any requested override).
    - If the user is internal_support, return whatever was requested.
    """
    if user.is_customer:
        return user.account_id
    return requested_account_id
