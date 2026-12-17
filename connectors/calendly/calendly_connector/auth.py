"""Login. Secrets come from the vault at call time and are never stored on the object."""
from .errors import AuthExpired

# Read-only scopes, the smallest set that returns users and usage.
SCOPES = ["users:read", "organizations:read", "activity_log:read", "scheduled_events:read"]


class PersonalToken:
    """One company connecting its own Calendly account."""

    def __init__(self, vault, secret_name):
        self.vault, self.secret_name = vault, secret_name

    def header(self):
        token = self.vault.get(self.secret_name)
        if not token:
            raise AuthExpired("no token in vault")
        return {"Authorization": f"Bearer {token}"}

    def refresh(self):
        raise AuthExpired("personal tokens cannot be refreshed")


class OAuthToken:
    """OAuth login. Calendly refresh tokens work once, so each refresh replaces both tokens."""

    def __init__(self, vault, access_name, refresh_name, exchange):
        self.vault = vault
        self.access_name, self.refresh_name = access_name, refresh_name
        self.exchange = exchange  # callable: refresh_token -> (status, json)

    def header(self):
        token = self.vault.get(self.access_name)
        if not token:
            raise AuthExpired("no access token in vault")
        return {"Authorization": f"Bearer {token}"}

    def refresh(self):
        status, body = self.exchange(self.vault.get(self.refresh_name))
        if status in (400, 401):
            # invalid_grant: the token was already used. Clear and ask the admin to reconnect.
            self.vault.delete(self.access_name)
            self.vault.delete(self.refresh_name)
            raise AuthExpired("refresh token already used", status=status)
        self.vault.put_many({self.access_name: body["access_token"],
                             self.refresh_name: body["refresh_token"]})
