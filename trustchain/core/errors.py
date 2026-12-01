"""Exception types."""


class TrustChainError(Exception):
    """Base class."""


class ConfigError(TrustChainError):
    pass


class IntegrityError(TrustChainError):
    pass


class VerificationError(TrustChainError):
    pass
