class CrudError(Exception):
    """Base for CRUD domain errors; the entrypoint layer maps them to HTTP."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class CrudNotFoundError(CrudError):
    pass


class CrudConflictError(CrudError):
    pass


class CrudForbiddenError(CrudError):
    pass


class CrudValidationError(CrudError):
    pass
