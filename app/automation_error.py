from __future__ import annotations


class AutomationError(RuntimeError):
    def __init__(self, failure_type: str, message: str):
        super().__init__(message)
        self.failure_type = failure_type
        self.message = message

    def to_dict(self) -> dict[str, str]:
        return {"failure_type": self.failure_type, "message": self.message}
