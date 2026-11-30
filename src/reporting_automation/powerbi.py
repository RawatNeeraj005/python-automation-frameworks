"""Power BI dataset (semantic model) refresh trigger - STUB, makes no network calls.

The production flow this stub documents:

1. Register an Entra ID (Azure AD) app / service principal, allow service
   principals in the Power BI tenant settings, and add the principal as a
   Member of the workspace.
2. Acquire a token for scope ``https://analysis.windows.net/powerbi/api/.default``
   with the client-credentials flow (for example ``msal.ConfidentialClientApplication``).
   Client id, tenant id and secret come from environment variables populated
   from a secret store - never from code or config files.
3. POST ``https://api.powerbi.com/v1.0/myorg/groups/{workspaceId}/datasets/{datasetId}/refreshes``
   with body ``{"notifyOption": "NoNotification"}``. A 202 Accepted response
   means the refresh was queued.
4. Poll ``GET .../refreshes?$top=1`` until ``status`` is ``Completed`` or
   ``Failed`` before sending the email that points at the report.

Environment variables read: PBI_TENANT_ID, PBI_CLIENT_ID, PBI_CLIENT_SECRET,
PBI_WORKSPACE_ID, PBI_DATASET_ID.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

API_ROOT = "https://api.powerbi.com/v1.0/myorg"
SCOPE = "https://analysis.windows.net/powerbi/api/.default"


@dataclass
class RefreshRequest:
    method: str
    url: str
    body: dict
    headers: dict


class PowerBIRefreshClient:
    def __init__(self, workspace_id: str | None = None, dataset_id: str | None = None,
                 env: dict[str, str] | None = None):
        env = dict(os.environ if env is None else env)
        self.workspace_id = workspace_id or env.get("PBI_WORKSPACE_ID", "<workspace-id>")
        self.dataset_id = dataset_id or env.get("PBI_DATASET_ID", "<dataset-id>")
        self.has_credentials = all(env.get(k) for k in ("PBI_TENANT_ID", "PBI_CLIENT_ID", "PBI_CLIENT_SECRET"))

    def build_refresh_request(self) -> RefreshRequest:
        return RefreshRequest(
            method="POST",
            url=f"{API_ROOT}/groups/{self.workspace_id}/datasets/{self.dataset_id}/refreshes",
            body={"notifyOption": "NoNotification"},
            headers={"Authorization": "Bearer <token acquired at runtime>", "Content-Type": "application/json"},
        )

    def trigger_refresh(self, dry_run: bool = True) -> RefreshRequest:
        """Return the request that would be sent. Real calls are intentionally not implemented."""
        req = self.build_refresh_request()
        if not dry_run:
            raise NotImplementedError(
                "Live Power BI calls are not implemented in this portfolio stub. "
                "See the module docstring for the token + POST /refreshes flow.")
        return req
