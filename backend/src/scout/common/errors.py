class ScoutError(Exception):
    """Base class for all expected application-level errors.

    Raising ``ScoutError("message")`` overrides the default ``detail``;
    ``code``/``status_code`` come from the subclass.
    """

    code: str = "scout_error"
    status_code: int = 500
    detail: str = "Unexpected application error."

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.detail)
        if detail:
            self.detail = detail


class NotFoundError(ScoutError):
    code = "not_found"
    status_code = 404
    detail = "Resource not found."


class ConflictError(ScoutError):
    code = "conflict"
    status_code = 409


class UnauthorizedError(ScoutError):
    code = "unauthorized"
    status_code = 401
    detail = "Authentication required."


class ForbiddenError(ScoutError):
    code = "forbidden"
    status_code = 403
    detail = "Operation not permitted."


class ValidationDomainError(ScoutError):
    code = "validation_error"
    status_code = 422


class TenantRequiredError(ScoutError):
    code = "tenant_required"
    status_code = 400
    detail = "Tenant context is required for this operation."
