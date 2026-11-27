
import { useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import {
  Box,
  Typography,
  TextField,
  Button,
  Grid,
  Card,
  CardContent,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Alert,
  useTheme,
} from "@mui/material";
import { ArrowBack, Save } from "@mui/icons-material";
import { useLocation, useNavigate } from "react-router-dom";
import API from "../services/api";
import {
  createTransactionRequest,
  isValidTransactionAmount,
  isValidTransactionDate,
  transactionTypeFromRoute,
} from "../utils/transactions";

interface TransactionFormData {
  amount: string;
  category: string;
  description: string;
  source: string;
  date: string;
}

interface ApiError {
  response?: {
    data?: {
      error?: {
        message?: string;
      };
      detail?: string;
    };
  };
}

function AddTransaction() {
  const theme = useTheme();
  const navigate = useNavigate();
  const location = useLocation();

  const [type, setType] = useState<"income" | "expense">(() =>
    transactionTypeFromRoute(location.state)
  );

  const [formData, setFormData] = useState<TransactionFormData>({
    amount: "",
    category: "",
    description: "",
    source: "",
    date: new Date().toISOString().split("T")[0],
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const expenseCategories = [
    "Food",
    "Transportation",
    "Housing",
    "Utilities",
    "Entertainment",
    "Health",
    "Education",
    "Shopping",
    "Other",
  ];

  const incomeSources = [
    "Salary",
    "Freelance",
    "Investment",
    "Bonus",
    "Other",
  ];

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();

    if (!isValidTransactionAmount(formData.amount)) {
      setError("Enter an amount greater than zero.");
      return;
    }

    if (!isValidTransactionDate(formData.date)) {
      setError("Enter a valid date.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const { endpoint, payload } = createTransactionRequest(type, formData);
      await API.post(endpoint, payload);
      setSuccess(true);
      setTimeout(() => navigate("/transactions"), 1200);
    } catch (err: unknown) {
      const apiError = err as ApiError;
      setError(
        apiError.response?.data?.error?.message ||
        apiError.response?.data?.detail ||
        "Failed to add transaction"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleChange =
    (field: keyof TransactionFormData) =>
    (
      e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement> | {
        target: { value: unknown };
      }
    ) => {
      setFormData((prev) => ({
        ...prev,
        [field]: String(e.target.value),
      }));
    };

  return (
    <Box sx={{ p: { xs: 2, sm: 3 }, maxWidth: { xs: "100%", sm: 600, md: 800 }, mx: "auto" }}>
      <Box sx={{ mb: 4, display: "flex", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
        <Button
          startIcon={<ArrowBack />}
          onClick={() => navigate("/dashboard")}
          sx={{ mb: 2 }}
        >
          Back to Dashboard
        </Button>
      </Box>

      <Card sx={{ borderRadius: 3 }}>
        <CardContent sx={{ p: { xs: 3, sm: 4 } }}>
          <Typography
            variant="h4"
            sx={{
              fontWeight: 600,
              mb: 4,
              fontSize: { xs: "1.75rem", sm: "2.125rem" },
            }}
          >
            Add {type === "income" ? "Income" : "Expense"}
          </Typography>

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}

          {success && (
            <Alert severity="success" sx={{ mb: 2 }}>
              Transaction added successfully!
            </Alert>
          )}

          <Box component="form" onSubmit={handleSubmit}>
            <Grid container spacing={{ xs: 2, sm: 3 }} sx={{ minWidth: 0 }}>
              <Grid item xs={12}>
                <FormControl fullWidth>
                  <InputLabel>Transaction Type</InputLabel>
                  <Select
                    value={type}
                    label="Transaction Type"
                    onChange={(e) =>
                      setType(e.target.value as "income" | "expense")
                    }
                  >
                    <MenuItem value="expense">Expense</MenuItem>
                    <MenuItem value="income">Income</MenuItem>
                  </Select>
                </FormControl>
              </Grid>

              <Grid item xs={12} sm={6}>
                <TextField
                  fullWidth
                  label="Amount"
                  type="number"
                  inputProps={{ step: "0.01", min: 0.01 }}
                  required
                  value={formData.amount}
                  onChange={handleChange("amount")}
                />
              </Grid>

              <Grid item xs={12} sm={6}>
                <TextField
                  fullWidth
                  label="Date"
                  type="date"
                  required
                  value={formData.date}
                  onChange={handleChange("date")}
                  InputLabelProps={{ shrink: true }}
                />
              </Grid>

              {type === "expense" ? (
                <>
                  <Grid item xs={12} sm={6}>
                    <FormControl fullWidth>
                      <InputLabel>Category</InputLabel>
                      <Select
                        value={formData.category}
                        label="Category"
                        onChange={handleChange("category")}
                      >
                        {expenseCategories.map((c) => (
                          <MenuItem key={c} value={c}>
                            {c}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Grid>

                  <Grid item xs={12} sm={6}>
                    <TextField
                      fullWidth
                      label="Description"
                      value={formData.description}
                      onChange={handleChange("description")}
                      placeholder="e.g., Grocery shopping"
                    />
                  </Grid>
                </>
              ) : (
                <Grid item xs={12}>
                  <FormControl fullWidth>
                    <InputLabel>Source</InputLabel>
                    <Select
                      value={formData.source}
                      label="Source"
                      onChange={handleChange("source")}
                    >
                      {incomeSources.map((s) => (
                        <MenuItem key={s} value={s}>
                          {s}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
              )}

              <Grid item xs={12}>
                <Button
                  type="submit"
                  variant="contained"
                  size="large"
                  disabled={loading}
                  startIcon={<Save />}
                  sx={{
                    py: 1.5,
                    backgroundColor: theme.palette.primary.main,
                    "&:hover": {
                      backgroundColor: theme.palette.primary.dark,
                    },
                  }}
                >
                  {loading
                    ? "Saving..."
                    : `Add ${type === "income" ? "Income" : "Expense"}`}
                </Button>
              </Grid>
            </Grid>
          </Box>
        </CardContent>
      </Card>
    </Box>
  );
}

export default AddTransaction;
