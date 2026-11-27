
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Typography,
} from "@mui/material";
import { CheckCircle, Email as EmailIcon } from "@mui/icons-material";
import AuthCard from "../components/auth/AuthCard";
import API from "../services/api";
import { stripTokenFromUrl } from "../utils/resetToken.js";

interface VerificationResponse {
  success?: boolean;
  message?: string;
}

interface ApiError {
  response?: {
    data?: {
      error?: {
        message?: unknown;
      };
      detail?: unknown;
    };
  };
}

const getErrorMessage = (error: unknown): string => {
  if (typeof error === "object" && error !== null && "response" in error) {
    const apiError = error as ApiError;

    const message = apiError.response?.data?.error?.message;
    const detail = apiError.response?.data?.detail;

    if (typeof message === "string") return message;
    if (typeof detail === "string") return detail;
  }

  return "This verification link is invalid or expired.";
};

function VerifyEmail() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");

  const started = useRef(false);

  const [loading, setLoading] = useState(Boolean(token));
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  const missingTokenMessage =
    "This verification link is missing its token. Please register again or contact support.";

  useLayoutEffect(() => {
    if (!token) return;

    stripTokenFromUrl(window.location.href, window.history);
  }, [token]);

  useEffect(() => {
    if (!token || started.current) return;

    started.current = true;
    let cancelled = false;

    const verifyEmail = async () => {
      try {
        const response = await API.post<VerificationResponse>(
          "/auth/verify-email",
          { token }
        );

        if (cancelled) return;

        if (response.data.success) {
          setSuccess(true);
        } else {
          setError(
            response.data.message ||
              "This verification link is invalid or expired."
          );
        }
      } catch (requestError: unknown) {
        if (!cancelled) {
          setError(getErrorMessage(requestError));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void verifyEmail();

    return () => {
      cancelled = true;
    };
  }, [token]);

  const displayedError = !token ? missingTokenMessage : error;

  return (
    <AuthCard
      title={
        loading
          ? "Verifying Email"
          : success
            ? "Email Verified"
            : "Verification Failed"
      }
      subtitle={
        loading
          ? "Please wait while we verify your address"
          : success
            ? "Your account is ready for sign in"
            : "This verification link could not be used"
      }
      icon={<EmailIcon />}
    >
      <Box sx={{ width: "100%", maxWidth: 400, textAlign: "center" }}>
        {loading && <CircularProgress />}

        {!loading && success && (
          <Alert severity="success" icon={<CheckCircle />} sx={{ mb: 3 }}>
            <Typography>
              Email verified successfully. You can now log in.
            </Typography>
          </Alert>
        )}

        {!loading && !success && displayedError && (
          <Alert severity="error" sx={{ mb: 3 }}>
            {displayedError}
          </Alert>
        )}

        {!loading && (
          <Button
            fullWidth
            variant="contained"
            onClick={() => navigate("/login")}
          >
            Back to Login
          </Button>
        )}
      </Box>
    </AuthCard>
  );
}

export default VerifyEmail;
