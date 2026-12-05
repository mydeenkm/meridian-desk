import os
from fastmcp.server.auth import AccessToken, AuthProvider


class MeridianTokenAuthProvider(AuthProvider):
    """Bearer token verifier mapping tokens to MCP scopes (e.g. meridian:read, meridian:write)."""

    def __init__(self, token_scopes: dict[str, list[str]] | None = None) -> None:
        super().__init__()
        self._token_scopes: dict[str, list[str]] = token_scopes or {}

    @classmethod
    def from_env(cls) -> "MeridianTokenAuthProvider":
        read_token = os.getenv("MERIDIAN_READ_TOKEN", "dev-read-token").strip()
        write_token = os.getenv("MERIDIAN_WRITE_TOKEN", "dev-write-token").strip()

        mapping: dict[str, list[str]] = {}
        if read_token:
            mapping[read_token] = ["meridian:read"]
        if write_token:
            mapping[write_token] = ["meridian:read", "meridian:write"]

        # Optional extra tokens via MERIDIAN_EXTRA_TOKENS="tok1:meridian:read,tok2:meridian:read|meridian:write"
        extra = os.getenv("MERIDIAN_EXTRA_TOKENS", "").strip()
        if extra:
            for entry in extra.split(","):
                if ":" in entry:
                    tok, raw_scopes = entry.split(":", 1)
                    scopes = [s.strip() for s in raw_scopes.split("|") if s.strip()]
                    if tok.strip() and scopes:
                        mapping[tok.strip()] = scopes

        return cls(mapping)

    async def verify_token(self, token: str) -> AccessToken | None:
        scopes = self._token_scopes.get(token)
        if not scopes:
            return None
        return AccessToken(
            token=token,
            client_id="meridian-http-client",
            scopes=scopes,
        )