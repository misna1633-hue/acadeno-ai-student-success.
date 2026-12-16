
import logging
import os
import secrets

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from google_auth_oauthlib.flow import Flow

from ..config import settings

router = APIRouter(prefix="/api/email", tags=["Email"])
log = logging.getLogger("email_oauth")

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
STATE_COOKIE = "gmail_oauth_state"
PKCE_COOKIE = "gmail_oauth_verifier"


def create_oauth_flow(state=None):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(500, "Google OAuth credentials are not configured.")

    client_config = {
        "web": {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
        }
    }

    return Flow.from_client_config(
        client_config,
        scopes=SCOPES,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
        state=state,
        autogenerate_code_verifier=True,
    )


@router.get("/authorize")
def authorize(setup_key: str = Query(...)):
    expected_key = os.getenv("GOOGLE_OAUTH_SETUP_KEY", "")

    if not expected_key or not secrets.compare_digest(setup_key, expected_key):
        raise HTTPException(403, "Invalid Gmail setup key.")

    state = secrets.token_urlsafe(32)
    flow = create_oauth_flow(state)

    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    response = RedirectResponse(authorization_url)

    response.set_cookie(
        key=STATE_COOKIE,
        value=state,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=600,
    )

    response.set_cookie(
        key=PKCE_COOKIE,
        value=flow.code_verifier,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=600,
    )

    return response


@router.get("/oauth2callback")
def oauth_callback(
    request: Request,
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None),
):
    if error:
        raise HTTPException(400, "Google authorization was cancelled.")

    saved_state = request.cookies.get(STATE_COOKIE)
    saved_verifier = request.cookies.get(PKCE_COOKIE)

    if not code or not state or not saved_state or not saved_verifier:
        raise HTTPException(400, "Missing OAuth authorization details. Start again.")

    if not secrets.compare_digest(state, saved_state):
        raise HTTPException(400, "Invalid OAuth state. Start again.")

    flow = create_oauth_flow(state)
    flow.code_verifier = saved_verifier

    try:
        flow.fetch_token(code=code)
        credentials = flow.credentials

        if not credentials.refresh_token:
            raise HTTPException(
                400,
                "No refresh token received. Try authorization again."
            )

        log.info("Gmail OAuth authorization completed successfully.")

        response = JSONResponse({
            "message": "Gmail authorization successful.",
            "refresh_token": credentials.refresh_token,
            "instruction": "Copy this token directly into Render as GOOGLE_REFRESH_TOKEN. Never share it."
        })

        response.delete_cookie(STATE_COOKIE)
        response.delete_cookie(PKCE_COOKIE)

        return response

    except HTTPException:
        raise
    except Exception:
        log.exception("Gmail OAuth callback failed.")
        raise HTTPException(
            400,
            "Gmail authorization failed. Check OAuth configuration."
        )
