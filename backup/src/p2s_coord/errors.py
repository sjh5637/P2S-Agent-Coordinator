class P2SError(Exception):
    exit_code = 2


class ConfigError(P2SError):
    pass


class GitError(P2SError):
    pass


class ConflictError(P2SError):
    exit_code = 1


class StateConsistencyError(ConflictError):
    def __init__(
        self, operation: str, primary_error: BaseException, rollback_error: BaseException
    ) -> None:
        self.operation = operation
        self.primary_error = primary_error
        self.rollback_error = rollback_error
        super().__init__(
            f"state consistency failure during {operation}; "
            f"primary: {primary_error}; rollback: {rollback_error}"
        )


class PlanChangedError(P2SError):
    exit_code = 1
