"""OAuth 2.1 for the remote MCP server, so Claude Desktop / claude.ai and Le Chat custom connectors can sign in.

Clients register themselves (dynamic client registration), then the user signs in with GitHub when
GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET are set (allowed accounts: GITHUB_ALLOWED_USERS, comma-separated, or members
of GITHUB_ALLOWED_ORG), otherwise by typing MCP_TOKEN on a sign-in page. `Authorization: Bearer <MCP_TOKEN>` keeps
working for clients that send a static token. Tokens live in memory, so clients sign in again after a restart.
"""
import hmac
import html
import os
import secrets
import time
import urllib.parse

import httpx
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.server.auth.settings import (
    AuthSettings,
    ClientRegistrationOptions,
    RevocationOptions,
)
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse

TTL = 30 * 24 * 3600


class Provider:
    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.clients, self.pending, self.codes, self.access, self.refresh = {}, {}, {}, {}, {}
        self.static = os.environ.get("MCP_TOKEN")
        self.gh_id, self.gh_secret = os.environ.get("GITHUB_CLIENT_ID"), os.environ.get("GITHUB_CLIENT_SECRET")
        self.gh_users = {u.strip().lower() for u in os.environ.get("GITHUB_ALLOWED_USERS", "").split(",") if u.strip()}
        self.gh_org = os.environ.get("GITHUB_ALLOWED_ORG")

    async def get_client(self, client_id):
        return self.clients.get(client_id)

    async def register_client(self, client_info):
        self.clients[client_info.client_id] = client_info

    async def authorize(self, client, params: AuthorizationParams):
        key = secrets.token_urlsafe(24)
        self.pending[key] = (client.client_id, params, time.time() + 600)
        if self.gh_id:
            q = urllib.parse.urlencode({"client_id": self.gh_id, "redirect_uri": f"{self.base}/github/callback",
                                        "state": key, "scope": "read:org" if self.gh_org else ""})
            return f"https://github.com/login/oauth/authorize?{q}"
        return f"{self.base}/login?k={key}"

    def _issue_code(self, key, subject):
        client_id, p, exp = self.pending.pop(key)
        if exp < time.time():
            raise ValueError("sign-in expired, start again from the client")
        code = secrets.token_urlsafe(32)
        self.codes[code] = AuthorizationCode(
            code=code, scopes=p.scopes or [], expires_at=time.time() + 300, client_id=client_id,
            code_challenge=p.code_challenge, redirect_uri=p.redirect_uri,
            redirect_uri_provided_explicitly=p.redirect_uri_provided_explicitly, resource=p.resource, subject=subject)
        return construct_redirect_uri(str(p.redirect_uri), code=code, state=p.state)

    async def load_authorization_code(self, client, authorization_code):
        c = self.codes.get(authorization_code)
        return c if c and c.client_id == client.client_id and c.expires_at > time.time() else None

    def _tokens(self, client_id, scopes, resource, subject):
        from mcp.shared.auth import OAuthToken
        at, rt = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.access[at] = AccessToken(token=at, client_id=client_id, scopes=scopes, expires_at=int(time.time()) + TTL,
                                      resource=resource, subject=subject)
        self.refresh[rt] = RefreshToken(token=rt, client_id=client_id, scopes=scopes, resource=resource, subject=subject)
        return OAuthToken(access_token=at, token_type="Bearer", expires_in=TTL, refresh_token=rt,
                          scope=" ".join(scopes) or None)

    async def exchange_authorization_code(self, client, authorization_code):
        self.codes.pop(authorization_code.code, None)
        return self._tokens(client.client_id, authorization_code.scopes, authorization_code.resource,
                            authorization_code.subject)

    async def load_refresh_token(self, client, refresh_token):
        r = self.refresh.get(refresh_token)
        return r if r and r.client_id == client.client_id else None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        self.refresh.pop(refresh_token.token, None)
        return self._tokens(client.client_id, scopes or refresh_token.scopes, refresh_token.resource,
                            refresh_token.subject)

    async def load_access_token(self, token):
        if self.static and hmac.compare_digest(token.encode(), self.static.encode()):
            return AccessToken(token=token, client_id="static", scopes=[], subject="mcp-token")
        a = self.access.get(token)
        return a if a and (a.expires_at or 0) > time.time() else None

    async def revoke_token(self, token):
        self.access.pop(token.token, None)
        self.refresh.pop(token.token, None)

    async def _github_ok(self, gh_token):
        async with httpx.AsyncClient(timeout=15) as h:
            hdr = {"Authorization": f"Bearer {gh_token}", "Accept": "application/vnd.github+json"}
            login = (await h.get("https://api.github.com/user", headers=hdr)).json().get("login", "")
            if login.lower() in self.gh_users:
                return login
            if self.gh_org and (await h.get(f"https://api.github.com/user/memberships/orgs/{self.gh_org}",
                                            headers=hdr)).json().get("state") == "active":
                return login
            if not self.gh_users and not self.gh_org:
                return login
        return None


PAGE = """<!doctype html><meta name=viewport content="width=device-width"><title>Windsurance MCP sign-in</title>
<style>body{{background:#000;color:#f5f5f0;font:16px Inter,system-ui,sans-serif;display:grid;place-items:center;
height:100vh;margin:0}}form{{background:#0c0c0c;border:1px solid #232323;padding:32px;width:320px;border-top:4px solid #ff8205}}
input,button{{width:100%;box-sizing:border-box;padding:10px;margin-top:12px;font:inherit;border-radius:4px}}
input{{background:#080808;color:#f5f5f0;border:1px solid #3a3a3a}}button{{background:#f5f5f0;color:#000;border:0;font-weight:600}}
p{{color:#a3a3a0;font-size:14px}}.e{{color:#ff4d3d}}</style>
<form method=post action=/login><b>Windsurance MCP</b><p>Enter the team access code to connect this chat client.</p>
<input type=hidden name=k value="{k}"><input name=code type=password autofocus placeholder="Access code">
<button>Connect</button><p class=e>{err}</p></form>"""


def install(mcp, base_url):
    """Turn on OAuth for `mcp` before `streamable_http_app()` is built."""
    from mcp.server.auth.provider import ProviderTokenVerifier
    prov = Provider(base_url)
    mcp.settings.auth = AuthSettings(
        issuer_url=base_url, resource_server_url=f"{base_url.rstrip('/')}{mcp.settings.streamable_http_path}",
        client_registration_options=ClientRegistrationOptions(enabled=True),
        revocation_options=RevocationOptions(enabled=True))
    mcp._auth_server_provider = prov
    mcp._token_verifier = ProviderTokenVerifier(prov)

    @mcp.custom_route("/login", methods=["GET", "POST"])
    async def login(request: Request):
        if request.method == "GET":
            return HTMLResponse(PAGE.format(k=html.escape(request.query_params.get("k", "")), err=""))
        f = await request.form()
        k, code = str(f.get("k", "")), str(f.get("code", ""))
        if k not in prov.pending:
            return HTMLResponse(PAGE.format(k="", err="Sign-in expired. Start again from your chat client."), 400)
        if not prov.static or not hmac.compare_digest(code.encode(), prov.static.encode()):
            return HTMLResponse(PAGE.format(k=html.escape(k), err="Wrong access code."), 401)
        return RedirectResponse(prov._issue_code(k, "access-code"), 302)

    @mcp.custom_route("/github/callback", methods=["GET"])
    async def github_callback(request: Request):
        k, code = request.query_params.get("state", ""), request.query_params.get("code", "")
        if k not in prov.pending or not code:
            return HTMLResponse("Sign-in expired. Start again from your chat client.", 400)
        async with httpx.AsyncClient(timeout=15) as h:
            r = await h.post("https://github.com/login/oauth/access_token", headers={"Accept": "application/json"},
                             data={"client_id": prov.gh_id, "client_secret": prov.gh_secret, "code": code,
                                   "redirect_uri": f"{prov.base}/github/callback"})
        gh = r.json().get("access_token")
        login = gh and await prov._github_ok(gh)
        if not login:
            prov.pending.pop(k, None)
            return HTMLResponse("This GitHub account is not allowed on the Windsurance MCP server.", 403)
        return RedirectResponse(prov._issue_code(k, f"github:{login}"), 302)

    return prov
