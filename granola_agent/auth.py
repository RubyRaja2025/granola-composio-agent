"""OAuth flow management for Granola connection via Composio."""

import logging
import webbrowser
from typing import Any

from composio import Composio

from .exceptions import (
    AuthConfigNotFoundError,
    ConnectionExpiredError,
    OAuthTimeoutError,
    ComposioConnectionError,
)
from .config import get_settings

logger = logging.getLogger(__name__)

GRANOLA_APP_NAME = "granola_mcp"

# Fallback app names to try if primary doesn't work
_APP_NAME_VARIANTS = ["granola_mcp", "granola"]


def _is_new_sdk() -> bool:
    """Check if using new SDK (v0.8+) based on available attributes."""
    try:
        composio = Composio()
        return hasattr(composio, 'auth_configs')
    except Exception:
        return True


class GranolaAuthManager:
    """Manages OAuth authentication flow for Granola connections."""

    def __init__(self, composio: Composio, app_name: str = GRANOLA_APP_NAME):
        self._composio = composio
        self._app_name = app_name
        self._auth_config_id: str | None = None
        self._new_sdk = _is_new_sdk()

    def _get_auth_config_id(self) -> str:
        """Get the auth config ID for Granola from Composio or config.

        Returns:
            The auth config ID.

        Raises:
            AuthConfigNotFoundError: If no auth config found.
        """
        if self._auth_config_id:
            return self._auth_config_id

        # Try settings first
        try:
            settings = get_settings()
            if settings.composio_auth_config_id:
                self._auth_config_id = settings.composio_auth_config_id
                logger.info(f"Using auth config from settings: {self._auth_config_id}")
                return self._auth_config_id
        except Exception:
            pass

        # Discover from Composio — try all app name variants
        try:
            if self._new_sdk:
                try:
                    auth_configs = self._composio.auth_configs.list()
                    configs = auth_configs.items if hasattr(auth_configs, 'items') else auth_configs
                    for config in configs:
                        toolkit_slug = getattr(config, "toolkit", {})
                        if hasattr(toolkit_slug, "slug"):
                            toolkit_slug = toolkit_slug.slug
                        elif isinstance(toolkit_slug, dict):
                            toolkit_slug = toolkit_slug.get("slug", "")
                        else:
                            toolkit_slug = str(toolkit_slug)
                        if toolkit_slug.lower() in [v.lower() for v in _APP_NAME_VARIANTS]:
                            self._auth_config_id = config.id
                            self._app_name = toolkit_slug
                            logger.info(f"Found Granola auth config: {config.id} (app: {toolkit_slug})")
                            return config.id
                except AttributeError:
                    logger.warning("auth_configs not available, trying legacy integrations")
                    self._new_sdk = False

            if not self._new_sdk:
                integrations = self._composio.integrations.get()
                for integ in integrations:
                    app = getattr(integ, "appName", "")
                    if app.lower() in [v.lower() for v in _APP_NAME_VARIANTS]:
                        self._auth_config_id = integ.id
                        self._app_name = app
                        logger.info(f"Found Granola integration: {integ.id} (app: {app})")
                        return integ.id

            raise AuthConfigNotFoundError(
                f"No Granola auth config found (tried: {_APP_NAME_VARIANTS}). "
                f"Create one at https://app.composio.dev"
            )

        except AuthConfigNotFoundError:
            raise
        except Exception as e:
            logger.error(f"Error finding Granola auth config: {e}")
            raise AuthConfigNotFoundError(
                f"Failed to find Granola auth config: {e}",
                cause=e,
            )

    def get_existing_connection(self, user_id: str) -> Any | None:
        """Check for an existing active Granola connection.

        Args:
            user_id: The user ID to check.

        Returns:
            The connected account if found, None otherwise.
        """
        try:
            accounts = None

            if self._new_sdk:
                try:
                    result = self._composio.connected_accounts.list(
                        user_ids=[user_id],
                        statuses=["ACTIVE"],
                    )
                    accounts = result.items if hasattr(result, 'items') else result
                except TypeError:
                    self._new_sdk = False

            if not self._new_sdk:
                accounts = self._composio.connected_accounts.get(
                    entity_ids=[user_id],
                    active=True,
                )

            if not accounts:
                logger.debug(f"No active connections found for user: {user_id}")
                return None

            if not isinstance(accounts, list):
                accounts = [accounts]

            for account in accounts:
                app_name = ""
                if hasattr(account, "toolkit") and hasattr(account.toolkit, "slug"):
                    app_name = account.toolkit.slug
                elif hasattr(account, "appName"):
                    app_name = account.appName
                elif hasattr(account, "app_name"):
                    app_name = account.app_name

                if app_name.lower() in [v.lower() for v in _APP_NAME_VARIANTS]:
                    logger.info(f"Found existing Granola connection for user: {user_id}")
                    return account

            logger.debug(f"No Granola connection found for user: {user_id}")
            return None

        except Exception as e:
            logger.error(f"Error checking for existing connection: {e}")
            return None

    def initiate_oauth(
        self,
        user_id: str,
        open_browser: bool = True,
    ) -> Any:
        """Initiate OAuth flow for a new Granola connection.

        Args:
            user_id: The user ID to connect.
            open_browser: Whether to automatically open the browser.

        Returns:
            Connection request object with redirect_url.

        Raises:
            AuthConfigNotFoundError: If auth config not found.
        """
        try:
            auth_config_id = self._get_auth_config_id()
            logger.info(f"Initiating OAuth for Granola, user: {user_id}")

            if self._new_sdk:
                connection_request = self._composio.connected_accounts.initiate(
                    user_id=user_id,
                    auth_config_id=auth_config_id,
                )
            else:
                connection_request = self._composio.connected_accounts.initiate(
                    integration_id=auth_config_id,
                    entity_id=user_id,
                )

            redirect_url = (
                getattr(connection_request, "redirect_url", None) or
                getattr(connection_request, "redirectUrl", None)
            )

            if not redirect_url:
                raise AuthConfigNotFoundError(
                    "Could not get OAuth URL from Composio."
                )

            logger.info(f"OAuth URL obtained: {redirect_url[:50]}...")

            if open_browser:
                logger.info("Opening browser for authentication...")
                webbrowser.open(redirect_url)

            return connection_request

        except AuthConfigNotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to initiate OAuth: {e}")
            raise AuthConfigNotFoundError(
                f"Failed to initiate OAuth: {e}",
                cause=e,
            )

    def wait_for_connection(
        self,
        connection_request: Any,
        timeout: int = 300,
    ) -> Any:
        """Wait for user to complete OAuth flow.

        Args:
            connection_request: The connection request from initiate_oauth.
            timeout: Maximum seconds to wait.

        Returns:
            The connected account.

        Raises:
            OAuthTimeoutError: If timeout is reached.
            ConnectionExpiredError: If connection expires.
        """
        logger.info(f"Waiting up to {timeout}s for OAuth completion...")

        try:
            connected_account = None

            if hasattr(connection_request, "wait_for_connection"):
                try:
                    connected_account = connection_request.wait_for_connection(timeout=timeout)
                except TypeError:
                    connected_account = connection_request.wait_for_connection()

            if connected_account is None and hasattr(connection_request, "wait_until_active"):
                try:
                    connected_account = connection_request.wait_until_active(
                        client=self._composio,
                        timeout=timeout,
                    )
                except TypeError:
                    connected_account = connection_request.wait_until_active(timeout=timeout)

            if connected_account:
                logger.info("OAuth completed successfully!")
                return connected_account
            else:
                raise OAuthTimeoutError(timeout)

        except OAuthTimeoutError:
            raise
        except Exception as e:
            error_msg = str(e).lower()
            if "timeout" in error_msg or "timed out" in error_msg:
                raise OAuthTimeoutError(timeout, cause=e)
            elif "expired" in error_msg:
                raise ConnectionExpiredError(cause=e)
            else:
                raise ComposioConnectionError(
                    f"Failed while waiting for OAuth: {e}",
                    cause=e,
                )


def ensure_granola_connection(
    composio: Composio,
    entity_id: str,
    timeout: int = 300,
    open_browser: bool = True,
) -> Any:
    """Ensure user has an active Granola connection.

    Checks for existing connection and initiates OAuth if needed.

    Args:
        composio: Initialized Composio client.
        entity_id: The entity ID (user identifier).
        timeout: Timeout for OAuth if needed.
        open_browser: Whether to auto-open browser for OAuth.

    Returns:
        The connected account.

    Raises:
        AuthConfigNotFoundError: If integration not found.
        OAuthTimeoutError: If OAuth times out.
        ConnectionExpiredError: If connection is expired.
    """
    auth_manager = GranolaAuthManager(composio, GRANOLA_APP_NAME)

    # Check for existing connection
    existing = auth_manager.get_existing_connection(entity_id)
    if existing:
        logger.info("Using existing Granola connection")
        return existing

    # No existing connection - initiate OAuth
    print("\n" + "=" * 60)
    print("Granola Authentication Required")
    print("=" * 60)
    print("\nA browser window will open for you to authorize access.")
    print("Please sign in with your Granola account.\n")

    connection_request = auth_manager.initiate_oauth(
        user_id=entity_id,
        open_browser=open_browser,
    )

    redirect_url = (
        getattr(connection_request, "redirect_url", "") or
        getattr(connection_request, "redirectUrl", "")
    )
    print(f"If the browser didn't open, visit this URL:")
    print(f"\n  {redirect_url}\n")
    print("Waiting for authentication...")
    print("=" * 60 + "\n")

    connected_account = auth_manager.wait_for_connection(
        connection_request,
        timeout=timeout,
    )

    print("\nGranola authentication successful!")
    return connected_account
