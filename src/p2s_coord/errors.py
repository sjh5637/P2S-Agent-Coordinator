class P2SError(Exception):
    exit_code = 2


class ConfigError(P2SError):
    pass


class ConflictError(P2SError):
    exit_code = 1


class PlanChangedError(P2SError):
    exit_code = 1
