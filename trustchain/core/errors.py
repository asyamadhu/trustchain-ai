"""Exception types."""


class TrustChainError(Exception):
    """Base class."""


class ConfigError(TrustChainError):
    pass


class IntegrityError(TrustChainError):
    pass


class VerificationError(TrustChainError):
    pass


class DuplicateCase(TrustChainError):
    """A decision already exists for this case_id. One case, one decision."""
