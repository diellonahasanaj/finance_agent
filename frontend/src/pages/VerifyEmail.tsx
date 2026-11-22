import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Box, Button, CircularProgress, Typography } from "@mui/material";
import { CheckCircle, Email as EmailIcon } from "@mui/icons-material";
import AuthCard from "../components/auth/AuthCard";
import API from "../services/api";
import { stripTokenFromUrl } from "../utils/resetToken.js";

function VerifyEmail() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const started = useRef(false);
  const [loading, setLoading] = useState(Boolean(token));
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  useLayoutEffect(() => {
    if (!token) return;
    stripTokenFromUrl(window.location.href, window.history);
  }, [token]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    if (!token) {
      setError("This verification link is missing its token. Please register again or contact support.");
      return;
    }
    API.post("/auth/verify-email", { token })
      .then((response) => {
        if (response.data.success) setSuccess(true);
        else setError(response.data.message || "This verification link is invalid or expired.");
      })
      .catch((requestError: any) => {
        setError(requestError.response?.data?.error?.message || requestError.response?.data?.detail || "This verification link is invalid or expired.");
      })
      .finally(() => setLoading(false));
  }, [token]);

  return (
    <AuthCard
      title={loading ? "Verifying Email" : success ? "Email Verified" : "Verification Failed"}
      subtitle={loading ? "Please wait while we verify your address" : success ? "Your account is ready for sign in" : "This verification link could not be used"}
      icon={<EmailIcon />}
    >
      <Box sx={{ width: "100%", maxWidth: 400, textAlign: "center" }}>
        {loading && <CircularProgress />}
        {!loading && success && (
          <Alert severity="success" icon={<CheckCircle />} sx={{ mb: 3 }}>
            <Typography>Email verified successfully. You can now log in.</Typography>
          </Alert>
        )}
        {!loading && error && <Alert severity="error" sx={{ mb: 3 }}>{error}</Alert>}
        {!loading && (
          <Button fullWidth variant="contained" onClick={() => navigate("/login")}>
            Back to Login
          </Button>
        )}
      </Box>
    </AuthCard>
  );
}

export default VerifyEmail;
