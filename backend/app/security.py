
import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow

from ..config import settings
from ..security import admin_only

router = APIRouter(prefix="/api/email", tags=["Email"])
log = logging.getLogger("email_oauth")

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
STATE_COOKIE = "gmail_oauth_state"


def create_oauth_flow(state=None):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Google OAuth credentials are not configured.",
        )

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
    )


@router.get("/authorize")
def authorize(user=Depends(admin_only)):
    state = secrets.token_urlsafe(32)
    flow = create_oauth_flow(state=state)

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
    return response


@router.get("/oauth2callback")
def oauth_callback(
    request: Request,
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None),
):
    saved_state = request.cookies.get(STATE_COOKIE)

    response = RedirectResponse("/")
    response.delete_cookie(STATE_COOKIE)

    if error:
        raise HTTPException(400, "Google authorization was cancelled or denied.")

    if not code or not state or not saved_state:
        raise HTTPException(400, "Missing OAuth authorization details.")

    if not secrets.compare_digest(state, saved_state):
        raise HTTPException(400, "Invalid OAuth state. Please start again.")

    flow = create_oauth_flow(state=state)

    try:
        flow.fetch_token(code=code)
        credentials = flow.credentials

        if not credentials.refresh_token:
            raise HTTPException(
                400,
                "No refresh token received. Try authorization again with consent.",
            )

        log.info("Gmail OAuth authorization completed successfully.")

        response = RedirectResponse("/")
        response.delete_cookie(STATE_COOKIE)
        response.headers["X-Gmail-OAuth-Status"] = "success"
        return response

    except HTTPException:
        raise
    except Exception:
        log.exception("Gmail OAuth authorization failed.")
        raise HTTPException(500, "Gmail authorization failed.")
