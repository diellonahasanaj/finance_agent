"""
Professional user service logic for registration, authentication, and account management.
Handles password hashing, JWT integration, email verification, and security features.
"""
import secrets
import asyncio
import hashlib
import hmac
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional
from app.schemas.user import UserCreate, UserOut, UserResponse, UserProfileUpdate, ChangePassword
from app.utils.password import hash_password, verify_password
from app.core.config import settings
from bson import ObjectId
from app.services.json_store import read_json, write_json, mutate_json

# File-based storage for temporary use
USERS_FILE = "users.json"
# Serializes reset-token consumption within this process. JSON persistence has no
# transaction or cross-process locking, so this cannot coordinate multiple workers.
_PASSWORD_RESET_CONSUMPTION_LOCK = threading.Lock()
_DATETIME_FIELDS = ("verification_expires", "locked_until", "password_reset_expires", "created_at", "last_login")

def _restore_datetimes(user_data: dict) -> dict:
    """Restore datetime values that were serialized to JSON strings."""
    restored = dict(user_data)
    for field in _DATETIME_FIELDS:
        value = restored.get(field)
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if field == "password_reset_expires":
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    else:
                        parsed = parsed.astimezone(timezone.utc)
                else:
                    parsed = parsed.replace(tzinfo=None)
                restored[field] = parsed
            except (ValueError, OverflowError):
                pass
    return restored

def load_users():
    """Load users from file and restore persisted datetime fields."""
    users = read_json(USERS_FILE, dict)
    if not isinstance(users, dict):
        from app.services.json_store import JSONStorageError
        raise JSONStorageError("User storage has an invalid structure")
    normalized = {}
    for email, data in users.items():
        if not isinstance(email, str) or not isinstance(data, dict):
            from app.services.json_store import JSONStorageError
            raise JSONStorageError("User storage has an invalid record structure")
        key = email.casefold()
        if key in normalized:
            from app.services.json_store import JSONStorageError
            raise JSONStorageError("User storage contains ambiguous email keys")
        normalized[key] = _restore_datetimes(data)
    return normalized


def _find_email_key(users: dict, email: str):
    normalized = email.casefold()
    return next((key for key in users if isinstance(key, str) and key.casefold() == normalized), None)

def save_users(users):
    """Atomically save users. Mutations should use _mutate_users instead."""
    write_json(USERS_FILE, users)


def _mutate_users(mutator):
    """Apply a serialized process-local mutation to the canonical user file."""
    def wrapped(users):
        if not isinstance(users, dict):
            from app.services.json_store import JSONStorageError
            raise JSONStorageError("User storage has an invalid structure")
        changed, result = mutator(users)
        return changed, result
    return mutate_json(USERS_FILE, wrapped, dict)


def _record_token_version(user_data: dict) -> int:
    version = user_data.get("token_version", 0)
    return version if type(version) is int and version >= 0 else 0


def get_user_token_version(user_id: str) -> Optional[int]:
    """Return a user's session revision, defaulting legacy records to version zero."""
    for user_data in load_users().values():
        if str(user_data.get("_id")) == str(user_id):
            version = user_data.get("token_version", 0)
            if type(version) is int and version >= 0:
                return version
            return None
    return None


def _hash_verification_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

async def get_user_by_email(email: str):
    """Get user by email from file storage."""
    user_data = load_users().get(email.casefold())
    if user_data:
        return {
            "id": user_data.get("_id"),
            "name": user_data.get('name'),
            "email": user_data.get('email'),
            "created_at": user_data.get('created_at'),
            "is_active": user_data.get('is_active', True),
            "is_verified": user_data.get('is_verified', False)
        }
    return None

async def register_user(user: UserCreate, verification_token: Optional[str] = None) -> UserResponse:
    """
    Register a new user with professional validation and security features.
    Hashes the password and stores an unverified user with a hashed verification token.
    Returns detailed response with success status and user information.
    """
    # Hash password with secure method
    hashed = await hash_password(user.password)
    
    # Generate verification token
    verification_token = verification_token or secrets.token_urlsafe(32)
    
    # Create user document
    user_dict = {
        "_id": str(ObjectId()),
        "token_version": 0,
        "name": user.name,
        "email": user.email.lower(),
        "hashed_password": hashed,
        "is_active": True,
        "is_verified": False,
        "verification_token": _hash_verification_token(verification_token),
        "verification_expires": datetime.utcnow() + timedelta(hours=24),
        "login_attempts": 0,
        "locked_until": None,
        "password_reset_token": None,
        "password_reset_expires": None,
        "created_at": datetime.utcnow(),
        "last_login": None,
        "monthly_income": None,
        "savings_goal": None,
        "currency": "USD",
    }
    
    # Check for duplicates and insert under the same shared file lock.
    def insert_user(users):
        key = user.email.casefold()
        if _find_email_key(users, key) is not None:
            return False, False
        users[key] = user_dict
        return True, True

    inserted = _mutate_users(insert_user)
    if not inserted:
        return UserResponse(success=False, message="An account with this email already exists. Please try logging in or use a different email.", user=None)
    
    # Create user response
    user_out = user_data_to_out(user_dict)
    
    return UserResponse(
        success=True,
        message="Registration successful. Verify your email before logging in.",
        user=user_out,
    )

async def authenticate_user(email: str, password: str, remember_me: bool = False) -> UserResponse:
    """
    Authenticate user with professional security features.
    Includes rate limiting, account locking, and secure password verification.
    """
    users = load_users()
    
    # Find user by email
    user_data = users.get(email.lower())
    if not user_data:
        # Match the expensive password check done for a registered account.
        await hash_password(password)
        return UserResponse(
            success=False,
            message="Invalid email or password.",
            user=None
        )
    
    if not user_data.get("is_active", True):
        await hash_password(password)
        return UserResponse(success=False, message="Invalid email or password.", user=None)

    # Check if account is locked
    if user_data.get("locked_until") and datetime.utcnow() < user_data["locked_until"]:
        await hash_password(password)
        return UserResponse(
            success=False,
            message="Account is temporarily locked due to multiple failed login attempts. Please try again later.",
            user=None
        )
    
    # Check if account is verified
    if not user_data.get("is_verified", False):
        await hash_password(password)
        return UserResponse(
            success=False,
            message="Please verify your email address before logging in. Check your inbox for the verification email.",
            user=None
        )
    
    # Verify password
    if not await verify_password(password, user_data["hashed_password"]):
        # Increment login attempts
        def record_failure(current):
            key = _find_email_key(current, email)
            current_user = current.get(key) if key is not None else None
            if not current_user or current_user.get("hashed_password") != user_data.get("hashed_password"):
                return False, None
            current_user["login_attempts"] = current_user.get("login_attempts", 0) + 1
            if current_user["login_attempts"] >= 5:
                current_user["locked_until"] = datetime.utcnow() + timedelta(minutes=30)
            return True, None
        _mutate_users(record_failure)
        
        return UserResponse(
            success=False,
            message="Invalid email or password.",
            user=None
        )
    
    # Recheck current credentials and account state in the atomic mutation.
    def record_success(current):
        key = _find_email_key(current, email)
        current_user = current.get(key) if key is not None else None
        if (not current_user or current_user.get("hashed_password") != user_data.get("hashed_password")
                or not current_user.get("is_active", True) or not current_user.get("is_verified", False)):
            return False, None
        current_user["login_attempts"] = 0
        current_user["locked_until"] = None
        current_user["last_login"] = datetime.utcnow()
        current_user["token_version"] = _record_token_version(current_user)
        return True, _restore_datetimes(current_user)
    user_data = _mutate_users(record_success)
    if user_data is None:
        return UserResponse(success=False, message="Invalid email or password.", user=None)
    
    return UserResponse(
        success=True,
        message="Login successful!",
        user=user_data_to_out(user_data),
        access_token="dummy_token",
        token_type="bearer",
        expires_in=86400,
    )


def user_data_to_out(user_data: dict) -> UserOut:
    """Convert stored user dict to UserOut schema."""
    return UserOut(
        id=user_data["_id"],
        name=user_data["name"],
        email=user_data["email"],
        is_active=user_data.get("is_active", True),
        is_verified=user_data.get("is_verified", False),
        created_at=user_data.get("created_at"),
        last_login=user_data.get("last_login"),
        monthly_income=user_data.get("monthly_income"),
        savings_goal=user_data.get("savings_goal"),
        currency=user_data.get("currency", "USD"),
    )


async def update_user_profile(email: str, profile: UserProfileUpdate) -> UserResponse:
    """Update user profile and financial preferences."""
    def update(users):
        key = _find_email_key(users, email)
        user_data = users.get(key) if key is not None else None
        if not user_data:
            return False, None
        if profile.name is not None:
            user_data["name"] = profile.name.strip()
        if profile.monthly_income is not None:
            user_data["monthly_income"] = profile.monthly_income
        if profile.savings_goal is not None:
            user_data["savings_goal"] = profile.savings_goal
        if profile.currency is not None:
            user_data["currency"] = profile.currency.upper()
        return True, _restore_datetimes(user_data)
    user_data = _mutate_users(update)
    if not user_data:
        return UserResponse(success=False, message="User not found.", user=None)

    return UserResponse(
        success=True,
        message="Profile updated successfully.",
        user=user_data_to_out(user_data),
    )


async def change_user_password(email: str, current_password: str, new_password: str) -> UserResponse:
    """Change user password after verifying current password."""
    users = load_users()
    user_data = users.get(email.lower())
    if not user_data:
        return UserResponse(success=False, message="User not found.", user=None)

    if not await verify_password(current_password, user_data["hashed_password"]):
        return UserResponse(success=False, message="Current password is incorrect.", user=None)

    old_hash = user_data["hashed_password"]
    new_hash = await hash_password(new_password)
    def change(users):
        key = _find_email_key(users, email)
        current = users.get(key) if key is not None else None
        if not current or current.get("hashed_password") != old_hash:
            return False, None
        current["hashed_password"] = new_hash
        current["token_version"] = _record_token_version(current) + 1
        return True, _restore_datetimes(current)
    user_data = _mutate_users(change)
    if user_data is None:
        return UserResponse(success=False, message="Unable to change password. Please retry.", user=None)

    return UserResponse(success=True, message="Password changed successfully.", user=user_data_to_out(user_data))


def _hash_password_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse_reset_expiration(value) -> Optional[datetime]:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, OverflowError):
            return None
    if not isinstance(value, datetime):
        return None
    try:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _find_user_for_reset_token(users: dict, token: str):
    if not isinstance(token, str) or not token:
        return None

    submitted_hash = _hash_password_reset_token(token)
    now = datetime.now(timezone.utc)
    for email, user_data in users.items():
        stored_hash = user_data.get("password_reset_token")
        if not isinstance(stored_hash, str) or not hmac.compare_digest(stored_hash, submitted_hash):
            continue

        expires_at = _parse_reset_expiration(user_data.get("password_reset_expires"))
        if expires_at is None or now >= expires_at:
            return None
        return email, user_data
    return None


def is_valid_password_reset_token(token: str) -> bool:
    return _find_user_for_reset_token(load_users(), token) is not None


async def request_password_reset(email: str) -> UserResponse:
    """Attempt reset delivery; preserve generic responses and never claim delivery on failure."""
    users = load_users()
    user_data = users.get(email.lower())
    generic_message = "If an account exists, the reset request can be processed. Email instructions are sent only when delivery is configured."
    if not user_data:
        return UserResponse(success=True, message=generic_message, user=None)

    reset_token = secrets.token_urlsafe(32)
    reset_hash = _hash_password_reset_token(reset_token)
    expires = datetime.now(timezone.utc) + timedelta(hours=1)
    expected_password_hash = user_data.get("hashed_password")
    def store_token(current):
        key = _find_email_key(current, email)
        account = current.get(key) if key is not None else None
        if not account or not account.get("is_active", True) or not account.get("is_verified", False):
            return False, False
        if account.get("hashed_password") != expected_password_hash:
            return False, False
        account["password_reset_token"] = reset_hash
        account["password_reset_expires"] = expires
        return True, True
    stored = _mutate_users(store_token)
    if not stored:
        return UserResponse(success=True, message=generic_message, user=None)

    from app.utils.email import send_password_reset_email
    delivered = False
    try:
        delivered = await send_password_reset_email(email, reset_token)
    except Exception:
        delivered = False
    if not delivered:
        def clear_failed_delivery(current):
            key = _find_email_key(current, email)
            account = current.get(key) if key is not None else None
            if account and account.get("password_reset_token") == reset_hash:
                account["password_reset_token"] = None
                account["password_reset_expires"] = None
                return True, None
            return False, None
        _mutate_users(clear_failed_delivery)

    return UserResponse(
        success=True,
        message=generic_message,
        user=None,
    )


async def reset_password(token: str, new_password: str) -> UserResponse:
    """
    Reset user password using reset token.
    Validates the token and updates the password if valid.
    """
    # Fail invalid tokens without doing password hashing, then hash outside the
    # lock. Re-read and revalidate under the lock to prevent same-process replay.
    match = _find_user_for_reset_token(load_users(), token)
    if match is None:
        return UserResponse(
            success=False,
            message="Invalid or expired reset token.",
            user=None
        )

    hashed_password = await hash_password(new_password)

    with _PASSWORD_RESET_CONSUMPTION_LOCK:
        def consume(users):
            match = _find_user_for_reset_token(users, token)
            if match is None:
                return False, None
            user_email, user_data = match
            user_data["hashed_password"] = hashed_password
            user_data["password_reset_token"] = None
            user_data["password_reset_expires"] = None
            user_data["login_attempts"] = 0
            user_data["locked_until"] = None
            user_data["token_version"] = _record_token_version(user_data) + 1
            return True, _restore_datetimes(user_data)
        user_data = _mutate_users(consume)
        if user_data is None:
            return UserResponse(success=False, message="Invalid or expired reset token.", user=None)
    
    return UserResponse(
        success=True,
        message="Password has been reset successfully. You can now log in with your new password.",
        user=user_data_to_out(user_data)
    )


async def verify_email(token: str) -> UserResponse:
    """
    Verify user email using verification token.
    """
    result = {"error": "Invalid or expired verification token."}
    now = datetime.now(timezone.utc)
    submitted_hash = _hash_verification_token(token) if isinstance(token, str) else ""
    def verify(users):
        for account in users.values():
            stored_token = account.get("verification_token")
            is_hashed_match = (
                isinstance(stored_token, str)
                and len(stored_token) == 64
                and hmac.compare_digest(stored_token, submitted_hash)
            )
            # Accept existing raw tokens during rollout; all newly registered
            # accounts store only a digest.
            is_legacy_match = isinstance(token, str) and isinstance(stored_token, str) and len(stored_token) != 64 and hmac.compare_digest(stored_token, token)
            if not (is_hashed_match or is_legacy_match):
                continue
            expires = _parse_reset_expiration(account.get("verification_expires"))
            if expires is None or now >= expires:
                result["error"] = "Verification token has expired. Please request a new verification email."
                return False, None
            account["is_verified"] = True
            account["verification_token"] = None
            account["verification_expires"] = None
            result["user"] = _restore_datetimes(account)
            return True, None
        return False, None
    _mutate_users(verify)
    user_data = result.get("user")
    if user_data is None:
        return UserResponse(success=False, message=result["error"], user=None)
    
    return UserResponse(
        success=True,
        message="Email verified successfully! You can now log in.",
        user=user_data_to_out(user_data)
    )


def issue_verification_token(email: str, token: str) -> bool:
    """Replace only the pending verification digest and expiry for an unverified user."""
    if not isinstance(token, str) or not token:
        return False

    token_digest = _hash_verification_token(token)
    expires = datetime.now(timezone.utc) + timedelta(hours=24)

    def issue(users):
        key = _find_email_key(users, email.strip())
        account = users.get(key) if key is not None else None
        if not account or not account.get("is_active", True) or account.get("is_verified", False):
            return False, False
        account["verification_token"] = token_digest
        account["verification_expires"] = expires
        return True, True

    return _mutate_users(issue)
