"""Client for the SolvisPortal REST API.

Authentication follows the portal web client: Cognito user pool login (SRP),
exchange of the id token for temporary AWS credentials from the identity pool
and SigV4 signed requests against the portal API gateway.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import logging
import time
from typing import Any

import aiohttp

from .const import (
    AWS_REGION,
    IDENTITY_POOL_ID,
    PORTAL_BASE_URL,
    SIGNING_SERVICE,
    USER_POOL_CLIENT_ID,
    USER_POOL_ID,
)

_LOGGER = logging.getLogger(__name__)

_REFRESH_MARGIN = 300
_TIMEOUT = aiohttp.ClientTimeout(total=30)


class SolvisPortalError(Exception):
    """Generic portal error."""


class SolvisAuthError(SolvisPortalError):
    """Login rejected."""


class SolvisMfaRequired(SolvisAuthError):
    """The account requires multi-factor authentication."""


@dataclass
class _AwsCredentials:
    access_key: str
    secret_key: str
    session_token: str
    expires_at: float


class SolvisPortalClient:
    """Thin async client for the SolvisPortal API."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._cognito: Any = None
        self._id_token_expires = 0.0
        self._credentials: _AwsCredentials | None = None
        self._lock = asyncio.Lock()

    # -- authentication -----------------------------------------------------

    def _login_blocking(self) -> tuple[str, float]:
        from botocore.exceptions import ClientError  # noqa: PLC0415
        from pycognito import Cognito  # noqa: PLC0415
        from pycognito.exceptions import (  # noqa: PLC0415
            SMSMFAChallengeException,
            SoftwareTokenMFAChallengeException,
        )

        try:
            if self._cognito is not None and self._cognito.refresh_token:
                try:
                    self._cognito.renew_access_token()
                except ClientError:
                    self._cognito = None
            if self._cognito is None:
                cognito = Cognito(USER_POOL_ID, USER_POOL_CLIENT_ID, username=self._email)
                cognito.authenticate(password=self._password)
                self._cognito = cognito
        except (SoftwareTokenMFAChallengeException, SMSMFAChallengeException) as err:
            raise SolvisMfaRequired("multi-factor authentication is not supported") from err
        except ClientError as err:
            code = err.response.get("Error", {}).get("Code", "")
            if code in ("NotAuthorizedException", "UserNotFoundException"):
                raise SolvisAuthError(code) from err
            raise SolvisPortalError(str(err)) from err

        claims = self._cognito.id_claims or {}
        expires = float(claims.get("exp", time.time() + 3000))
        return self._cognito.id_token, expires

    def _identity_credentials_blocking(self, id_token: str) -> _AwsCredentials:
        import boto3  # noqa: PLC0415
        from botocore import UNSIGNED  # noqa: PLC0415
        import botocore.auth  # noqa: F401, PLC0415  (warm import for _sign)
        import botocore.awsrequest  # noqa: F401, PLC0415
        import botocore.credentials  # noqa: F401, PLC0415
        from botocore.config import Config  # noqa: PLC0415
        from botocore.exceptions import ClientError  # noqa: PLC0415

        client = boto3.client(
            "cognito-identity",
            region_name=AWS_REGION,
            config=Config(signature_version=UNSIGNED),
        )
        logins = {f"cognito-idp.{AWS_REGION}.amazonaws.com/{USER_POOL_ID}": id_token}
        try:
            identity = client.get_id(IdentityPoolId=IDENTITY_POOL_ID, Logins=logins)
            result = client.get_credentials_for_identity(
                IdentityId=identity["IdentityId"], Logins=logins
            )
        except ClientError as err:
            raise SolvisPortalError(f"identity pool: {err}") from err
        creds = result["Credentials"]
        expiration = creds["Expiration"]
        if isinstance(expiration, datetime):
            expires_at = expiration.timestamp()
        else:
            expires_at = time.time() + 3000
        return _AwsCredentials(
            access_key=creds["AccessKeyId"],
            secret_key=creds["SecretKey"],
            session_token=creds["SessionToken"],
            expires_at=expires_at,
        )

    async def _ensure_credentials(self, force: bool = False) -> _AwsCredentials:
        async with self._lock:
            now = time.time()
            if (
                not force
                and self._credentials is not None
                and self._credentials.expires_at - now > _REFRESH_MARGIN
                and self._id_token_expires - now > _REFRESH_MARGIN
            ):
                return self._credentials
            loop = asyncio.get_running_loop()
            if force:
                self._cognito = None
            id_token, self._id_token_expires = await loop.run_in_executor(None, self._login_blocking)
            self._credentials = await loop.run_in_executor(
                None, self._identity_credentials_blocking, id_token
            )
            return self._credentials

    async def async_login(self) -> None:
        """Log in and fetch AWS credentials (raises on failure)."""
        await self._ensure_credentials(force=True)

    # -- requests -----------------------------------------------------------

    def _sign(self, creds: _AwsCredentials, method: str, url: str, body: bytes | None) -> dict[str, str]:
        from botocore.auth import SigV4Auth  # noqa: PLC0415
        from botocore.awsrequest import AWSRequest  # noqa: PLC0415
        from botocore.credentials import Credentials  # noqa: PLC0415

        headers = {"Content-Type": "application/json"} if body is not None else {}
        request = AWSRequest(method=method, url=url, data=body, headers=headers)
        SigV4Auth(
            Credentials(creds.access_key, creds.secret_key, creds.session_token),
            SIGNING_SERVICE,
            AWS_REGION,
        ).add_auth(request)
        return dict(request.headers.items())

    async def _request(self, method: str, path: str, payload: Any = None, _retry: bool = True) -> Any:
        creds = await self._ensure_credentials()
        url = f"{PORTAL_BASE_URL}{path}"
        body = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else None
        headers = self._sign(creds, method, url, body)
        try:
            async with self._session.request(
                method, url, data=body, headers=headers, timeout=_TIMEOUT
            ) as resp:
                if resp.status in (401, 403) and _retry:
                    await self._ensure_credentials(force=True)
                    return await self._request(method, path, payload, _retry=False)
                if resp.status == 204:
                    return None
                text = await resp.text()
                if resp.status >= 400:
                    raise SolvisPortalError(f"{method} {path}: HTTP {resp.status} {text[:300]}")
                return json.loads(text) if text else None
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SolvisPortalError(f"{method} {path}: {err}") from err

    # -- endpoints ----------------------------------------------------------

    async def get_user(self) -> dict[str, Any]:
        """Logged-in user."""
        return await self._request("GET", "/api/user")

    async def get_owned_devices(self) -> list[dict[str, Any]]:
        """Devices of the account."""
        result = await self._request("GET", "/api/user/owned-devices")
        return (result or {}).get("devices", [])

    async def get_io_data(self, device_id: str, start: int, end: int | None = None, limit: int | None = None) -> list[dict[str, Any]]:
        """Minute logging rows."""
        body: dict[str, Any] = {"start": start}
        if end is not None:
            body["end"] = end
        if limit is not None:
            body["limit"] = limit
        rows: list[dict[str, Any]] = []
        for _ in range(10):
            result = await self._request("POST", f"/api/devices/{device_id}/io-data", body) or {}
            rows.extend(result.get("logging", []))
            token = result.get("nextToken")
            if not token:
                break
            body["nextToken"] = token
        return rows

    async def get_sums(
        self,
        device_id: str,
        start: int,
        end: int | None = None,
        timezone: str | None = None,
        max_pages: int = 10,
    ) -> list[dict[str, Any]]:
        """Counter snapshots."""
        body: dict[str, Any] = {"start": start}
        if end is not None:
            body["end"] = end
        if timezone:
            body["timezone"] = timezone
        rows: list[dict[str, Any]] = []
        for _ in range(max_pages):
            result = await self._request("POST", f"/api/devices/{device_id}/sums", body) or {}
            rows.extend(result.get("sums", []))
            token = result.get("nextToken")
            if not token:
                break
            body["nextToken"] = token
        return rows

    async def get_signals(self, device_id: str, start: datetime, end: datetime) -> dict[str, Any]:
        """Device signals (heat source mode, connection state ...)."""
        body = {
            "start": start.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "end": end.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        }
        result = await self._request("POST", f"/api/devices/{device_id}/signals", body) or {}
        return result.get("signals", {})

    async def get_events(self, device_id: str, start: int, limit: int = 50) -> list[dict[str, Any]]:
        """Device events (messages)."""
        body = {"start": start, "limit": limit, "scanForward": False}
        result = await self._request("POST", f"/api/devices/{device_id}/events", body) or {}
        return result.get("events", [])

    async def get_parameters(self, device_id: str) -> dict[str, Any] | None:
        """Raw parameter rows."""
        return await self._request("GET", f"/api/devices/{device_id}/parameters")

    async def get_timeframes(self, device_id: str) -> dict[str, Any] | None:
        """Raw time programs."""
        return await self._request("GET", f"/api/devices/{device_id}/timeframes")

    async def set_parameters(self, device_id: str, values: list[tuple[str, float]]) -> str | None:
        """Change control parameters; returns the change id."""
        body = {"newParameters": [{"id": pid, "value": value} for pid, value in values]}
        result = await self._request("POST", f"/api/devices/{device_id}/parameters", body) or {}
        return result.get("changeId")

    async def set_timeframes(self, device_id: str, changes: list[tuple[int, int]]) -> str | None:
        """Change raw time program entries (index, value)."""
        body = {"newParameters": [[index, value] for index, value in changes]}
        result = await self._request("POST", f"/api/devices/{device_id}/_set-timeframes", body) or {}
        return result.get("changeId")

    async def activate_reheating(self, device_id: str) -> None:
        """Start domestic hot water reheating."""
        await self._request("POST", f"/api/devices/{device_id}/_activate-reheating", {})
