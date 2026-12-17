from fastapi import HTTPException


class DomainHTTPError(HTTPException):
    pass


class CustomHTTPError(HTTPException):
    def __init__(self, status_code: int) -> None:
        super().__init__(409 if status_code == 404 else status_code)


class MissingHTTPError(HTTPException):
    def __init__(self) -> None:
        super().__init__(404, "Missing")


class MissingItemError(MissingHTTPError):
    pass


class ConfigurableMissingError(HTTPException):
    def __init__(self, *, code: int = 404) -> None:
        super().__init__(code)
