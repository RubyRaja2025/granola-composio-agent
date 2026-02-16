"""Custom exceptions for the Granola agent."""


class GranolaAgentError(Exception):
    """Base exception for Granola agent errors."""

    def __init__(self, message: str, cause: Exception | None = None):
        super().__init__(message)
        self.cause = cause


class ConfigurationError(GranolaAgentError):
    """Raised when configuration is invalid or missing."""

    pass


class AuthConfigNotFoundError(GranolaAgentError):
    """Raised when no auth config exists in Composio for Granola."""

    def __init__(self, message: str | None = None, cause: Exception | None = None):
        default_msg = (
            "No Granola auth config found. Please create one at "
            "https://app.composio.dev (Auth Configs > Create > Granola)"
        )
        super().__init__(message or default_msg, cause)


class OAuthTimeoutError(GranolaAgentError):
    """Raised when user doesn't complete OAuth in time."""

    def __init__(self, timeout: int, cause: Exception | None = None):
        message = f"OAuth flow timed out after {timeout} seconds. Please try again."
        super().__init__(message, cause)
        self.timeout = timeout


class ConnectionExpiredError(GranolaAgentError):
    """Raised when the Granola connection has expired and needs re-authentication."""

    def __init__(self, message: str | None = None, cause: Exception | None = None):
        default_msg = "Granola connection has expired. Please reconnect your account."
        super().__init__(message or default_msg, cause)


class ComposioConnectionError(GranolaAgentError):
    """Raised when connection to Composio fails."""

    pass


class GranolaAPIError(GranolaAgentError):
    """Raised when Granola API returns an error."""

    def __init__(
        self, message: str, status_code: int | None = None, cause: Exception | None = None
    ):
        super().__init__(message, cause)
        self.status_code = status_code


class RateLimitError(GranolaAPIError):
    """Raised when Granola API rate limit is exceeded (429)."""

    def __init__(
        self,
        message: str | None = None,
        retry_after: int | None = None,
        cause: Exception | None = None,
    ):
        if message is None:
            message = "Granola API rate limit exceeded."
            if retry_after:
                message += f" Retry after {retry_after} seconds."
        super().__init__(message, status_code=429, cause=cause)
        self.retry_after = retry_after


class NoMeetingsFoundError(GranolaAgentError):
    """Raised when no meetings are found."""

    def __init__(self, message: str | None = None, cause: Exception | None = None):
        default_msg = (
            "No meeting records found. You may not have any recent meetings, "
            "or they may be outside the query range."
        )
        super().__init__(message or default_msg, cause)


class AgentExecutionError(GranolaAgentError):
    """Raised when agent execution fails."""

    pass
