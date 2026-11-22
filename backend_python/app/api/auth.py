from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
import ipaddress
from app.schemas.user import UserCreate, UserOut, UserLogin, UserResponse, RegistrationResponse, DevelopmentVerificationResponse, PasswordReset, PasswordResetConfirm, EmailVerification, UserProfileUpdate, ChangePassword
from app.services.user_service import register_user, authenticate_user, get_user_by_email, update_user_profile, change_user_password, user_data_to_out, request_password_reset, reset_password, verify_email, issue_verification_token, is_valid_password_reset_token, get_user_token_version
from app.utils.jwt import create_access_token
from app.utils.auth import get_current_user
from app.core.config import settings
from app.services.auth_rate_limiter import AuthRateLimiter, ResetRateDecision
import logging
import secrets
from app.utils import email as email_service

router = APIRouter()
logger = logging.getLogger(__name__)
auth_rate_limiter = AuthRateLimiter(
    login_ip_limit=settings.LOGIN_RATE_LIMIT_IP_REQUESTS,
    login_account_limit=settings.LOGIN_RATE_LIMIT_ACCOUNT_REQUESTS,
    login_window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    reset_ip_limit=settings.PASSWORD_RESET_RATE_LIMIT_IP_REQUESTS,
    reset_account_limit=settings.PASSWORD_RESET_RATE_LIMIT_ACCOUNT_REQUESTS,
    reset_window_seconds=settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS,
    reset_cooldown_seconds=settings.PASSWORD_RESET_RESEND_COOLDOWN_SECONDS,
    max_tracked_keys=settings.AUTH_RATE_LIMIT_MAX_TRACKED_KEYS,
    trusted_proxy_ips=settings.TRUSTED_PROXY_IPS,
)

RESET_REQUEST_MESSAGE = "If an account exists, the reset request can be processed. Email instructions are sent only when delivery is configured."


def _schedule_reset_request(
    email: str, background_tasks: BackgroundTasks, request: Request
) -> dict:
    client_ip = auth_rate_limiter.client_ip(request)
    decision = auth_rate_limiter.check_password_reset(client_ip, email)
    if decision is ResetRateDecision.IP_LIMITED:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS)},
        )

    if decision is ResetRateDecision.ALLOWED:
        # Defer account lookup and file I/O until after the same generic response is sent.
        background_tasks.add_task(request_password_reset, email)

    return {"success": True, "message": RESET_REQUEST_MESSAGE}

def _is_local_development_request(request: Request) -> bool:
    """Require explicit dev mode, a loopback client, and a loopback Host URL."""
    if not settings.SHOW_DEMO_VERIFICATION_LINK or settings.ENV.strip().casefold() != "development":
        return False
    client = request.client
    if client is None:
        return False
    if request.headers.get("x-forwarded-for"):
        return False
    try:
        client_is_local = ipaddress.ip_address(client.host).is_loopback
        host = request.url.hostname
        host_is_local = bool(host) and (
            host.casefold() == "localhost" or ipaddress.ip_address(host).is_loopback
        )
    except ValueError:
        return False
    return client_is_local and host_is_local


@router.post(
    "/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(user: UserCreate, request: Request):
    """
    Register a new user with professional validation and security features.
    """
    try:
        verification_token = secrets.token_urlsafe(32)
        result = await register_user(user, verification_token=verification_token)
        
        if result.success:
            delivered = await email_service.send_verification_email(user.email, verification_token)
            local_demo = not delivered and _is_local_development_request(request)
            if delivered:
                result.message = "Registration successful. A verification email was sent; verify your email before logging in."
            elif local_demo:
                result.message = (
                    "Account created. Email delivery is unavailable, so you cannot log in until the account is verified. "
                    "Open the local development verification link below."
                )
            elif not email_service.is_configured():
                result.message = (
                    "Account created, but email delivery is unavailable. You cannot log in until the account is verified. "
                    "Configure SMTP to receive a verification link."
                )
            else:
                result.message = (
                    "Account created, but the verification email could not be delivered. You cannot log in until verified. "
                    "Please try again later."
                )
            return RegistrationResponse(
                **result.model_dump(),
                development_verification_url=(
                    email_service.build_verification_link(verification_token) if local_demo else None
                ),
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message
            )
    except HTTPException:
        raise
    except Exception:
        logger.error("Registration failed due to an internal error.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during registration. Please try again."
        )


@router.post(
    "/development/resend-verification",
    response_model=DevelopmentVerificationResponse,
    response_model_exclude_none=True,
)
async def resend_verification_development(data: PasswordReset, request: Request):
    """Regenerate a pending verification link only for explicitly enabled loopback development."""
    if not _is_local_development_request(request):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    decision = auth_rate_limiter.check_verification_resend(
        auth_rate_limiter.client_ip(request), data.email
    )
    if decision is not ResetRateDecision.ALLOWED:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification requests. Please try again later.",
            headers={"Retry-After": str(settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS)},
        )

    token = secrets.token_urlsafe(32)
    issued = issue_verification_token(data.email, token)
    if issued and email_service.is_configured():
        # Standard SMTP delivery is unchanged; the local-only response URL is a convenience.
        await email_service.send_verification_email(data.email, token)

    url = email_service.build_verification_link(token) if issued else None
    return DevelopmentVerificationResponse(
        success=True,
        message=(
            "If the account is eligible, a fresh local verification link is provided. "
            "It expires in 24 hours and replaces any older pending verification link."
        ),
        development_verification_url=url,
    )

@router.post("/login", response_model=UserResponse)
async def login(user: UserLogin, request: Request):
    """
    Authenticate user with professional security features including rate limiting.
    """
    try:
        client_ip = auth_rate_limiter.client_ip(request)
        if not auth_rate_limiter.allow_login(client_ip, user.email):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later.",
                headers={"Retry-After": str(settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS)},
            )

        result = await authenticate_user(user.email, user.password, user.remember_me)
        
        if result.success:
            # Create JWT token
            token_version = get_user_token_version(result.user.id)
            if token_version is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Unable to establish a valid session.",
                )
            token_data = {
                "sub": result.user.id,
                "token_version": token_version,
            }
            
            # Set token expiration based on remember_me
            expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES
            if user.remember_me:
                expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 7  # 7 days for remember me
            
            access_token = create_access_token(token_data, expires_in)
            
            return UserResponse(
                success=True,
                message=result.message,
                user=result.user,
                access_token=access_token,
                token_type="bearer",
                expires_in=expires_in * 60  # Convert to seconds
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
    except HTTPException:
        raise
    except Exception:
        logger.error("Login failed due to an internal error.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during login. Please try again."
        )

@router.post("/login-form", response_model=UserResponse)
async def login_form(
    request: Request, form_data: OAuth2PasswordRequestForm = Depends()
):
    """
    Alternative login endpoint using OAuth2PasswordRequestForm for compatibility.
    """
    user_login = UserLogin(email=form_data.username, password=form_data.password)
    return await login(user_login, request)

@router.post("/verify-email", response_model=UserResponse)
async def verify_email_endpoint(verification_data: EmailVerification):
    """
    Verify user email using verification token.
    """
    try:
        result = await verify_email(verification_data.token)
        
        if result.success:
            logger.info(f"Email verified successfully for user ID: {result.user.id}")
            return result
        else:
            logger.warning(f"Email verification failed: {result.message}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.message
            )
    except HTTPException:
        raise
    except Exception:
        logger.error("Email verification failed due to an internal error.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during email verification. Please try again."
        )

@router.post("/request-password-reset", response_model=UserResponse)
async def request_password_reset_endpoint(
    reset_data: PasswordReset, background_tasks: BackgroundTasks, request: Request
):
    """Request a password reset without revealing whether the account exists."""
    return _schedule_reset_request(reset_data.email, background_tasks, request)

@router.post("/reset-password", response_model=UserResponse)
async def reset_password_endpoint(reset_data: PasswordResetConfirm):
    """Reset a password using a valid, unexpired reset token."""
    try:
        result = await reset_password(reset_data.token, reset_data.new_password)
        if not result.success:
            raise HTTPException(status_code=400, detail=result.message)
        return result
    except HTTPException:
        raise
    except Exception:
        logger.error("Password reset failed.")
        raise HTTPException(status_code=500, detail="Unable to reset password.")

@router.get("/me", response_model=UserOut)
async def get_current_user_profile(current_user = Depends(get_current_user)):
    """
    Get current user profile.
    """
    return user_data_to_out(current_user)


@router.put("/profile", response_model=UserResponse)
async def update_profile(profile: UserProfileUpdate, current_user=Depends(get_current_user)):
    """Update user profile and financial preferences."""
    result = await update_user_profile(current_user["email"], profile)
    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)
    return result


@router.post("/change-password", response_model=UserResponse)
async def change_password(data: ChangePassword, current_user=Depends(get_current_user)):
    """Change the current user's password."""
    result = await change_user_password(current_user["email"], data.current_password, data.new_password)
    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)
    return result


@router.post("/forgot-password")
async def forgot_password(
    reset_data: PasswordReset, background_tasks: BackgroundTasks, request: Request
):
    """Request a password reset without revealing account existence or token data."""
    return _schedule_reset_request(reset_data.email, background_tasks, request)

@router.post("/validate-reset-token")
async def validate_reset_token(request: dict):
    """Validate a password reset token without revealing account information."""
    token = request.get("token")
    if not token:
        raise HTTPException(status_code=400, detail="Token is required")
    return {"valid": is_valid_password_reset_token(token)}

@router.post("/logout")
async def logout():
    """
    Logout endpoint. In a stateless JWT system, actual logout happens on the client side
    by removing the token. This endpoint can be used for logging or to invalidate tokens
    if using a token blacklist system.
    """
    logger.info("User logged out")
    return {"message": "Successfully logged out"}
