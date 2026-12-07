"""Send email from your Outlook / Microsoft 365 account using Microsoft Graph.

Why Graph and not SMTP: Microsoft is turning off password (Basic auth) login for
SMTP in Exchange Online, so OAuth sign-in is the supported way to send mail.

One-time setup (about 5 minutes, see README "Connect Outlook"):
    1. Register an app in Azure / Entra ID and copy its Application (client) ID.
    2. Put it in .env as OUTLOOK_CLIENT_ID.
    3. Run:  python outlook_mail.py login
       Open the link shown, enter the code and sign in with your Outlook account.
After that the app and the daily report can send mail without asking again
(the sign-in is saved in .outlook_token.json, which is never committed).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
CACHE_FILE = ROOT / ".outlook_token.json"
SCOPES = ["Mail.Send", "User.Read"]
GRAPH = "https://graph.microsoft.com/v1.0"


class OutlookNotConnected(RuntimeError):
    """Raised when Outlook is not set up or the user has not signed in yet."""


def _settings() -> tuple[str, str]:
    client_id = os.getenv("OUTLOOK_CLIENT_ID", "").strip()
    if not client_id:
        raise OutlookNotConnected(
            "OUTLOOK_CLIENT_ID is not set. See README > Connect Outlook."
        )
    # "common" works for work accounts and personal outlook.com accounts.
    # Use your company's tenant ID if your IT team asks you to.
    tenant = os.getenv("OUTLOOK_TENANT", "common").strip() or "common"
    return client_id, tenant


def _app():
    import msal

    client_id, tenant = _settings()
    cache = msal.SerializableTokenCache()
    if CACHE_FILE.exists():
        cache.deserialize(CACHE_FILE.read_text())
    app = msal.PublicClientApplication(
        client_id,
        authority=f"https://login.microsoftonline.com/{tenant}",
        token_cache=cache,
    )
    return app, cache


def _save(cache) -> None:
    if cache.has_state_changed:
        CACHE_FILE.write_text(cache.serialize())
        try:
            CACHE_FILE.chmod(0o600)
        except OSError:
            pass


def get_token() -> str:
    """Token from the saved sign-in (refreshes automatically)."""
    app, cache = _app()
    accounts = app.get_accounts()
    if not accounts:
        raise OutlookNotConnected("Not signed in. Run: python outlook_mail.py login")
    result = app.acquire_token_silent(SCOPES, account=accounts[0])
    _save(cache)
    if not result or "access_token" not in result:
        raise OutlookNotConnected("Sign-in expired. Run: python outlook_mail.py login")
    return result["access_token"]


def login() -> str:
    """Device-code sign-in: shows a link and a code, works on any computer."""
    app, cache = _app()
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise OutlookNotConnected(f"Could not start sign-in: {flow.get('error_description', flow)}")
    print(flow["message"], flush=True)
    result = app.acquire_token_by_device_flow(flow)
    _save(cache)
    if "access_token" not in result:
        raise OutlookNotConnected(f"Sign-in failed: {result.get('error_description', result)}")
    return signed_in_as()


def logout() -> None:
    CACHE_FILE.unlink(missing_ok=True)


def is_connected() -> bool:
    try:
        get_token()
        return True
    except Exception:
        return False


def _graph(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        GRAPH + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {get_token()}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="ignore")
        raise RuntimeError(f"Outlook returned {e.code}: {detail[:300]}") from None


def signed_in_as() -> str:
    me = _graph("GET", "/me")
    return me.get("mail") or me.get("userPrincipalName", "")


def _recipients(addresses) -> list[dict]:
    if isinstance(addresses, str):
        addresses = [a.strip() for a in addresses.replace(";", ",").split(",")]
    return [{"emailAddress": {"address": a}} for a in addresses if a]


def send_mail(to, subject: str, body: str, cc=None, html: bool = False,
              save_to_sent: bool = True) -> None:
    """Send an email from the signed-in Outlook account.

    to / cc: one address, a comma-separated string, or a list.
    """
    message = {
        "subject": subject,
        "body": {"contentType": "HTML" if html else "Text", "content": body},
        "toRecipients": _recipients(to),
    }
    if cc:
        message["ccRecipients"] = _recipients(cc)
    if not message["toRecipients"]:
        raise ValueError("No recipient email address given.")
    _graph("POST", "/me/sendMail", {"message": message, "saveToSentItems": save_to_sent})


# --------------------------------------------------------------------------- #
# Command line: login / logout / status / test
# --------------------------------------------------------------------------- #
def main() -> None:
    p = argparse.ArgumentParser(description="Connect this project to Outlook")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="Sign in with your Outlook account (one time)")
    sub.add_parser("logout", help="Remove the saved sign-in")
    sub.add_parser("status", help="Show which account is connected")
    t = sub.add_parser("test", help="Send a test email")
    t.add_argument("to")
    args = p.parse_args()

    try:
        if args.cmd == "login":
            print(f"Connected as {login()}")
        elif args.cmd == "logout":
            logout()
            print("Signed out.")
        elif args.cmd == "status":
            print(f"Connected as {signed_in_as()}")
        elif args.cmd == "test":
            send_mail(args.to, "Lead Tracker test email",
                      "Outlook is connected. Daily reports and follow-ups can now be emailed.")
            print(f"Test email sent to {args.to}")
    except (OutlookNotConnected, RuntimeError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:  # network problems, proxy, etc.
        print(f"Could not reach Microsoft: {type(e).__name__}. "
              "Check your internet connection and try again.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
