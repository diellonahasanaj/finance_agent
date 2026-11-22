"""Bounded, process-local auth rate limits.

When a scope reaches its key capacity, existing keys remain tracked and new keys
are denied until expired entries are cleaned up. Active keys are never evicted.
"""
from collections import OrderedDict, deque
from enum import Enum
import hashlib
import ipaddress
import threading
import time
from typing import Deque, Dict, Iterable, Optional, Tuple


class ResetRateDecision(Enum):
    ALLOWED = "allowed"
    IP_LIMITED = "ip_limited"
    ACCOUNT_LIMITED = "account_limited"


class AuthRateLimiter:
    """Thread-safe sliding-window limiter with bounded buckets per dimension."""

    def __init__(
        self,
        *,
        login_ip_limit: int,
        login_account_limit: int,
        login_window_seconds: int,
        reset_ip_limit: int,
        reset_account_limit: int,
        reset_window_seconds: int,
        reset_cooldown_seconds: int,
        max_tracked_keys: int = 10000,
        trusted_proxy_ips: Optional[Iterable[str]] = None,
        clock=time.monotonic,
    ):
        self._limits = {
            "login_ip": (max(1, login_ip_limit), max(1, login_window_seconds)),
            "login_account": (max(1, login_account_limit), max(1, login_window_seconds)),
            "reset_ip": (max(1, reset_ip_limit), max(1, reset_window_seconds)),
            "reset_account": (max(1, reset_account_limit), max(1, reset_window_seconds)),
            "reset_cooldown": (1, max(1, reset_cooldown_seconds)),
            "verification_ip": (max(1, reset_ip_limit), max(1, reset_window_seconds)),
            "verification_account": (max(1, reset_account_limit), max(1, reset_window_seconds)),
            "verification_cooldown": (1, max(1, reset_cooldown_seconds)),
        }
        self._max_tracked_keys = max(1, max_tracked_keys)
        self._clock = clock
        self._lock = threading.RLock()
        self._buckets: Dict[str, OrderedDict[str, Deque[float]]] = {
            scope: OrderedDict() for scope in self._limits
        }
        self._operations = 0
        self._trusted_networks = tuple(
            ipaddress.ip_network(value, strict=False)
            for value in (trusted_proxy_ips or ())
        )

    @staticmethod
    def _email_key(email: str) -> str:
        normalized = str(email).strip().casefold()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def client_ip(self, request) -> str:
        """Use X-Forwarded-For only when the connected peer is explicitly trusted."""
        client = getattr(request, "client", None)
        peer = getattr(client, "host", None)
        if not peer:
            return "unknown-client"

        try:
            peer_ip = ipaddress.ip_address(peer)
        except ValueError:
            return str(peer)

        if not self._is_trusted_proxy(peer_ip):
            return peer_ip.compressed

        forwarded = getattr(request, "headers", {}).get("x-forwarded-for")
        if not forwarded:
            return peer_ip.compressed

        try:
            chain = [ipaddress.ip_address(part.strip()) for part in forwarded.split(",")]
        except ValueError:
            return peer_ip.compressed

        current = peer_ip
        for forwarded_ip in reversed(chain):
            if not self._is_trusted_proxy(current):
                break
            if self._is_trusted_proxy(forwarded_ip):
                current = forwarded_ip
                continue
            return forwarded_ip.compressed
        return current.compressed

    def _is_trusted_proxy(self, address) -> bool:
        return any(address in network for network in self._trusted_networks)

    def _prune_scope(self, scope: str, now: float) -> None:
        buckets = self._buckets[scope]
        window = self._limits[scope][1]
        for key, events in list(buckets.items()):
            while events and now - events[0] >= window:
                events.popleft()
            if not events:
                del buckets[key]

    def _before_operation(self, now: float) -> None:
        self._operations += 1
        if self._operations % 64 == 0:
            for scope in self._buckets:
                self._prune_scope(scope, now)

    def _active_events(self, scope: str, key: str, now: float) -> Deque[float]:
        buckets = self._buckets[scope]
        events = buckets.get(key)
        if events is None:
            return deque()

        window = self._limits[scope][1]
        while events and now - events[0] >= window:
            events.popleft()
        if not events:
            del buckets[key]
            return deque()
        buckets.move_to_end(key)
        return events

    def _append_event(self, scope: str, key: str, now: float) -> None:
        buckets = self._buckets[scope]
        events = self._active_events(scope, key, now)
        if key not in buckets:
            if len(buckets) >= self._max_tracked_keys:
                raise RuntimeError("Rate-limit key capacity was not reserved before insertion.")
            events = deque()
            buckets[key] = events
        events.append(now)
        buckets.move_to_end(key)

    def _at_limit(self, scope: str, key: str, now: float) -> bool:
        events = self._active_events(scope, key, now)
        return len(events) >= self._limits[scope][0]

    def _can_track_key(self, scope: str, key: str, now: float) -> bool:
        """Return whether this scope can retain a new key without evicting state."""
        buckets = self._buckets[scope]
        if key in buckets:
            return True
        if len(buckets) >= self._max_tracked_keys:
            # Free expired keys immediately on pressure; never discard active keys.
            self._prune_scope(scope, now)
        return len(buckets) < self._max_tracked_keys

    def allow_login(self, ip_address: str, email: str) -> bool:
        now = self._clock()
        ip_key = str(ip_address)
        account_key = self._email_key(email)
        with self._lock:
            self._before_operation(now)
            if self._at_limit("login_ip", ip_key, now) or self._at_limit(
                "login_account", account_key, now
            ):
                return False
            if not self._can_track_key("login_ip", ip_key, now) or not self._can_track_key(
                "login_account", account_key, now
            ):
                return False
            self._append_event("login_ip", ip_key, now)
            self._append_event("login_account", account_key, now)
            return True

    def check_password_reset(self, ip_address: str, email: str) -> ResetRateDecision:
        now = self._clock()
        ip_key = str(ip_address)
        account_key = self._email_key(email)
        with self._lock:
            self._before_operation(now)
            if self._at_limit("reset_ip", ip_key, now):
                return ResetRateDecision.IP_LIMITED
            if not self._can_track_key("reset_ip", ip_key, now):
                return ResetRateDecision.IP_LIMITED

            self._append_event("reset_ip", ip_key, now)
            if self._at_limit("reset_account", account_key, now) or self._active_events(
                "reset_cooldown", account_key, now
            ):
                return ResetRateDecision.ACCOUNT_LIMITED

            if not self._can_track_key("reset_account", account_key, now) or not self._can_track_key(
                "reset_cooldown", account_key, now
            ):
                return ResetRateDecision.ACCOUNT_LIMITED

            self._append_event("reset_account", account_key, now)
            self._append_event("reset_cooldown", account_key, now)
            return ResetRateDecision.ALLOWED

    def check_verification_resend(self, ip_address: str, email: str) -> ResetRateDecision:
        """Rate limit development verification-link regeneration separately."""
        now = self._clock()
        ip_key = str(ip_address)
        account_key = self._email_key(email)
        with self._lock:
            self._before_operation(now)
            if self._at_limit("verification_ip", ip_key, now):
                return ResetRateDecision.IP_LIMITED
            if not self._can_track_key("verification_ip", ip_key, now):
                return ResetRateDecision.IP_LIMITED

            self._append_event("verification_ip", ip_key, now)
            if self._at_limit("verification_account", account_key, now) or self._active_events(
                "verification_cooldown", account_key, now
            ):
                return ResetRateDecision.ACCOUNT_LIMITED

            if not self._can_track_key("verification_account", account_key, now) or not self._can_track_key(
                "verification_cooldown", account_key, now
            ):
                return ResetRateDecision.ACCOUNT_LIMITED

            self._append_event("verification_account", account_key, now)
            self._append_event("verification_cooldown", account_key, now)
            return ResetRateDecision.ALLOWED
