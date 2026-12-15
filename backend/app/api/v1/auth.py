import uuid

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import AuthSvc, Client, CurrentUser, Db, State, UserSvc, csrf_guard
from app.core.errors import AppError
from app.core.tokens import hash_token
from app.repositories.users import AuthRepository
from app.schemas.account import CancelDeletionRequest, ChangePasswordRequest
from app.schemas.auth import (
    AccessTokenResponse,
    EmailRequest,
    GoogleCallbackRequest,
    GoogleStartRequest,
    GoogleStartResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TokenRequest,
)
from app.schemas.users import MeOut
from app.services.account_service import AccountService
from app.services.auth_service import IssuedTokens
from app.services.google_oauth import GoogleOAuthService

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, state: State, issued: IssuedTokens) -> None:
    s = state.settings
    response.set_cookie(
        key=s.refresh_cookie_name,
        value=issued.refresh_token,
        expires=issued.refresh_expires_at,
        max_age=s.refresh_token_days * 86400,
        path=REFRESH_COOKIE_PATH,
        domain=s.cookie_domain,
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response, state: State) -> None:
    s = state.settings
    response.delete_cookie(
        key=s.refresh_cookie_name,
        path=REFRESH_COOKIE_PATH,
        domain=s.cookie_domain,
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _tokens(response: Response, state: State, issued: IssuedTokens) -> AccessTokenResponse:
    _set_refresh_cookie(response, state, issued)
    return AccessTokenResponse(access_token=issued.access_token, expires_at=issued.access_expires_at)


@router.post("/register", status_code=status.HTTP_202_ACCEPTED, response_model=MessageResponse)
async def register(body: RegisterRequest, svc: AuthSvc, client: Client) -> MessageResponse:
    await svc.register(body, client)
    # Same response whether or not the email was already registered.
    return MessageResponse(
        message="If this address can be registered, we have sent you an email to continue."
    )


@router.post("/login", response_model=AccessTokenResponse)
async def login(
    body: LoginRequest, response: Response, svc: AuthSvc, client: Client, state: State
) -> AccessTokenResponse:
    return _tokens(response, state, await svc.login(body, client))


@router.post("/refresh", response_model=AccessTokenResponse, dependencies=[Depends(csrf_guard)])
async def refresh(
    request: Request, response: Response, svc: AuthSvc, client: Client, state: State
) -> AccessTokenResponse:
    raw = request.cookies.get(state.settings.refresh_cookie_name)
    try:
        issued = await svc.refresh(raw, client)
    except AppError as exc:
        if exc.code in ("invalid_refresh", "session_revoked"):
            # The error handler builds its own response, so carry the cookie removal on the exception.
            cleared = Response()
            _clear_refresh_cookie(cleared, state)
            exc.headers["Set-Cookie"] = cleared.headers["set-cookie"]
        raise
    return _tokens(response, state, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(csrf_guard)])
async def logout(
    request: Request, response: Response, svc: AuthSvc, client: Client, state: State
) -> Response:
    await svc.logout(request.cookies.get(state.settings.refresh_cookie_name), client)
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(out, state)
    return out


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user: CurrentUser, svc: AuthSvc, client: Client, state: State) -> Response:
    await svc.logout_all(user, client)
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(out, state)
    return out


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(body: TokenRequest, svc: AuthSvc) -> MessageResponse:
    await svc.verify_email(body.token)
    return MessageResponse(message="Your email address is confirmed.")


@router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED, response_model=MessageResponse)
async def resend_verification(user: CurrentUser, svc: AuthSvc, client: Client) -> MessageResponse:
    sent = await svc.resend_verification(user, client)
    return MessageResponse(
        message="We sent you a new link." if sent else "Your email address is already confirmed."
    )


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED, response_model=MessageResponse)
async def forgot_password(body: EmailRequest, svc: AuthSvc, client: Client) -> MessageResponse:
    await svc.forgot_password(body.email, client)
    return MessageResponse(message="If an account exists for this address, we have sent a reset link.")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(body: ResetPasswordRequest, svc: AuthSvc, client: Client) -> MessageResponse:
    await svc.reset_password(body.token, body.new_password, client)
    return MessageResponse(message="Your password has been changed. Please log in.")


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, users: UserSvc) -> MeOut:
    return await users.me(user)


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    request: Request, user: CurrentUser, svc: AuthSvc, db: Db, state: State
) -> list[SessionOut]:
    current_id: uuid.UUID | None = None
    raw = request.cookies.get(state.settings.refresh_cookie_name)
    if raw:
        row = await AuthRepository(db).get_session_by_hash(hash_token(raw))
        if row is not None and row.user_id == user.id:
            current_id = row.id
    rows = await svc.list_sessions(user)
    return [
        SessionOut(
            id=r.id,
            user_agent=r.user_agent,
            ip=r.ip,
            created_at=r.created_at,
            last_used_at=r.last_used_at,
            current=(r.id == current_id),
        )
        for r in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(session_id: uuid.UUID, user: CurrentUser, svc: AuthSvc, client: Client) -> Response:
    await svc.revoke_session(user, session_id, client)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Google ----------------------------------------------------------------------------------------
def _google(svc: AuthSvc, db: Db, state: State) -> GoogleOAuthService:
    return GoogleOAuthService(
        db, state.settings, state.kv, svc, state.http, verify_id_token=state.google_id_token_verifier
    )


@router.post("/google/start", response_model=GoogleStartResponse)
async def google_start(body: GoogleStartRequest, svc: AuthSvc, db: Db, state: State) -> GoogleStartResponse:
    url = await _google(svc, db, state).start(accept_terms=body.accept_terms, confirm_age=body.confirm_age)
    return GoogleStartResponse(authorization_url=url)


@router.post("/google/callback", response_model=AccessTokenResponse)
async def google_callback(
    body: GoogleCallbackRequest, response: Response, svc: AuthSvc, db: Db, client: Client, state: State
) -> AccessTokenResponse:
    issued = await _google(svc, db, state).callback(body.code, body.state, client)
    return _tokens(response, state, issued)


@router.post("/cancel-deletion", response_model=MessageResponse)
async def cancel_deletion(
    body: CancelDeletionRequest, db: Db, state: State, client: Client
) -> MessageResponse:
    """Public on purpose: a user whose deletion is pending cannot log in. The emailed token is the proof."""
    await AccountService(db, state.settings, state.email, state.limiter).cancel_deletion(body.token, client)
    return MessageResponse(message="Your account has been restored. You can log in again.")


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest, request: Request, user: CurrentUser, db: Db, state: State, client: Client
) -> MessageResponse:
    """Lives under /auth on purpose: the refresh cookie is only sent to /api/v1/auth, and the server
    needs it to know which login session to keep when it ends the others."""
    refresh = request.cookies.get(state.settings.refresh_cookie_name)
    accounts = AccountService(db, state.settings, state.email, state.limiter)
    ended = await accounts.change_password(user, body.current_password, body.new_password, refresh, client)
    suffix = f" {ended} other device(s) were logged out." if ended else ""
    return MessageResponse(message="Your password has been changed." + suffix)
