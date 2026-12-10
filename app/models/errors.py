from dataclasses import dataclass


@dataclass(frozen=True)
class ApiError(Exception):
    status: int
    code: str

    def __str__(self) -> str:
        return self.code


BAD_JSON = ApiError(400, "MALFORMED_JSON")
MISSING_FIELD = ApiError(400, "MISSING_FIELD")
INVALID_FIELD = ApiError(400, "INVALID_FIELD")
UNKNOWN_TYPE = ApiError(400, "UNKNOWN_TYPE")
UNKNOWN_SESSION = ApiError(400, "UNKNOWN_SESSION")
UNKNOWN_ACCOUNT = ApiError(400, "UNKNOWN_ACCOUNT")
PAYLOAD_MISMATCH = ApiError(409, "PAYLOAD_MISMATCH")
STALE_SEQ = ApiError(409, "STALE_SEQ")
COMPILATION_FAILED = ApiError(422, "COMPILATION_FAILED")
