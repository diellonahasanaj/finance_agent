
import { useState, useEffect, useCallback, type FormEvent, type ChangeEvent } from "react";
import type { SelectChangeEvent } from "@mui/material";
import {
  Box,
  Typography,
  TextField,
  Button,
  Grid,
  Card,
  CardContent,
  useTheme,
  CircularProgress,
  LinearProgress,
  Alert,
  MenuItem,
  FormControl,
  InputLabel,
  Select,
} from "@mui/material";
import {
  ArrowBack,
  Save,
  TrendingUp,
  Edit,
  Delete,
  Close,
} from "@mui/icons-material";
import { useNavigate } from "react-router-dom";
import API from "../services/api";
import { formatCurrency, getLocalMonth } from "../utils/currency";
import { getApiErrorMessage } from "../utils/apiErrors.js";

interface Budget {
  _id: string;
  category: string;
  limit: number;
  month: string;
  created_at: string;
}

interface Expense {
  amount: number;
  category: string;
  date: string;
}

interface BudgetFormData {
  category: string;
  limit: string;
  month: string;
}

function SetBudget() {
  const theme = useTheme();
  const navigate = useNavigate();

  const [formData, setFormData] = useState<BudgetFormData>({
    category: "",
    limit: "",
    month: getLocalMonth(),
  });

  const [existingBudgets, setExistingBudgets] = useState<Budget[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [editingBudget, setEditingBudget] = useState<Budget | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fetchBudgets = useCallback(async () => {
    try {
      const [budgetsResponse, expensesResponse] = await Promise.all([
        API.get<Budget[]>("/finance/budget"),
        API.get<Expense[]>("/finance/expense"),
      ]);

      setExistingBudgets(budgetsResponse.data);
      setExpenses(expensesResponse.data);
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Failed to load budget data"));
    }
  }, []);

useEffect(() => {
  let cancelled = false;

  const loadBudgets = async () => {
    try {
      const [budgetsResponse, expensesResponse] = await Promise.all([
        API.get<Budget[]>("/finance/budget"),
        API.get<Expense[]>("/finance/expense"),
      ]);

      if (cancelled) return;

      setExistingBudgets(budgetsResponse.data);
      setExpenses(expensesResponse.data);
    } catch (err: unknown) {
      if (!cancelled) {
        setError(getApiErrorMessage(err, "Failed to load budget data"));
      }
    }
  };

  void loadBudgets();

  return () => {
    cancelled = true;
  };
}, []);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setSuccess("");

    const limit = Number(formData.limit);

    if (!formData.category.trim()) {
      setError("Choose a budget category.");
      return;
    }

    if (!Number.isFinite(limit) || limit <= 0) {
      setError("Budget limit must be a number greater than zero.");
      return;
    }

    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(formData.month)) {
      setError("Choose a valid month.");
      return;
    }

    setLoading(true);

    try {
      const data = {
        category: formData.category.trim(),
        limit,
        month: formData.month,
      };

      await API.post("/finance/budget", data);

      setSuccess(
        editingBudget
          ? "Budget updated successfully."
          : "Budget set successfully!"
      );

      setEditingBudget(null);

      setFormData({
        category: "",
        limit: "",
        month: getLocalMonth(),
      });

      await fetchBudgets();

      if (!editingBudget) {
        setTimeout(() => navigate("/dashboard"), 1500);
      }
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Failed to save budget"));
    } finally {
      setLoading(false);
    }
  };

  const handleEdit = (budget: Budget) => {
    setEditingBudget(budget);

    setFormData({
      category: budget.category,
      limit: String(budget.limit),
      month: budget.month,
    });

    setError("");
    setSuccess("");
  };

  const handleCancelEdit = () => {
    setEditingBudget(null);

    setFormData({
      category: "",
      limit: "",
      month: getLocalMonth(),
    });
  };

  const handleDelete = async (budget: Budget) => {
    if (
      !window.confirm(
        `Delete the ${budget.category} budget for ${budget.month}?`
      )
    ) {
      return;
    }

    try {
      setError("");

      await API.delete(`/finance/budget/${budget._id}`);

      setSuccess("Budget deleted successfully.");

      if (editingBudget?._id === budget._id) {
        handleCancelEdit();
      }

      await fetchBudgets();
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Failed to delete budget"));
    }
  };

  const handleCategoryChange = (event: SelectChangeEvent<string>) => {
    setFormData((previous) => ({
      ...previous,
      category: event.target.value,
    }));
  };

  const handleTextChange =
    (field: "limit" | "month") =>
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      setFormData((previous) => ({
        ...previous,
        [field]: event.target.value,
      }));
    };

  const categories = [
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

  return (
    <Box
      sx={{
        p: { xs: 2, sm: 3 },
        maxWidth: { xs: "100%", md: 1000 },
        mx: "auto",
      }}
    >
      <Box
        sx={{
          mb: 4,
          display: "flex",
          alignItems: "center",
          gap: 2,
        }}
      >
        <Button
          startIcon={<ArrowBack />}
          onClick={() => navigate("/dashboard")}
          sx={{ mb: 2 }}
        >
          Back to Dashboard
        </Button>
      </Box>

      <Grid container spacing={{ xs: 1.5, sm: 2.5 }} sx={{ minWidth: 0 }}>
        {/* Set New Budget Form */}
        <Grid item xs={12} lg={5}>
          <Card sx={{ borderRadius: 3, height: "100%" }}>
            <CardContent sx={{ p: { xs: 3, sm: 4 } }}>
              <Typography
                variant="h4"
                sx={{
                  fontWeight: 600,
                  mb: 4,
                  fontSize: { xs: "1.75rem", sm: "2.125rem" },
                }}
              >
                {editingBudget ? "Edit Budget" : "Set Budget"}
              </Typography>

              {error && (
                <Alert severity="error" sx={{ mb: 3 }}>
                  {error}
                </Alert>
              )}

              {success && (
                <Alert severity="success" sx={{ mb: 3 }}>
                  {success}
                  {!editingBudget ? " Redirecting to dashboard..." : ""}
                </Alert>
              )}

              <Box component="form" onSubmit={handleSubmit}>
                <Grid
                  container
                  spacing={{ xs: 1.5, sm: 2.5 }}
                  sx={{ minWidth: 0 }}
                >
                  <Grid item xs={12}>
                    <FormControl fullWidth>
                      <InputLabel>Category</InputLabel>
                      <Select
                        value={formData.category}
                        label="Category"
                        onChange={handleCategoryChange}
                        required
                        disabled={Boolean(editingBudget)}
                      >
                        {categories.map((category) => (
                          <MenuItem key={category} value={category}>
                            {category}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Grid>

                  <Grid item xs={12}>
                    <TextField
                      fullWidth
                      label="Budget Limit"
                      type="number"
                      inputProps={{ step: "0.01", min: 0.01 }}
                      required
                      value={formData.limit}
                      onChange={handleTextChange("limit")}
                      placeholder="0.00"
                    />
                  </Grid>

                  <Grid item xs={12}>
                    <TextField
                      fullWidth
                      label="Month"
                      type="month"
                      required
                      value={formData.month}
                      onChange={handleTextChange("month")}
                      InputLabelProps={{ shrink: true }}
                      disabled={Boolean(editingBudget)}
                    />
                  </Grid>

                  <Grid item xs={12}>
                    <Button
                      type="submit"
                      variant="contained"
                      size="large"
                      disabled={loading}
                      startIcon={
                        loading ? <CircularProgress size={20} /> : <Save />
                      }
                      sx={{
                        py: 1.5,
                        backgroundColor: theme.palette.primary.main,
                        "&:hover": {
                          backgroundColor: theme.palette.primary.dark,
                        },
                      }}
                    >
                      {loading
                        ? "Saving Budget..."
                        : editingBudget
                          ? "Save Changes"
                          : "Set Budget"}
                    </Button>
                  </Grid>

                  {editingBudget && (
                    <Grid item xs={12}>
                      <Button
                        startIcon={<Close />}
                        onClick={handleCancelEdit}
                      >
                        Cancel Editing
                      </Button>
                    </Grid>
                  )}
                </Grid>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        {/* Existing Budgets */}
        <Grid item xs={12} lg={7}>
          <Card sx={{ borderRadius: 3, height: "100%" }}>
            <CardContent sx={{ p: { xs: 3, sm: 4 } }}>
              <Box sx={{ display: "flex", alignItems: "center", mb: 3 }}>
                <TrendingUp
                  sx={{ mr: 1, color: theme.palette.primary.main }}
                />
                <Typography variant="h5" sx={{ fontWeight: 600 }}>
                  Budgets by Month
                </Typography>
              </Box>

              {existingBudgets.length === 0 ? (
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ textAlign: "center", py: 4 }}
                >
                  No budgets set yet. Create your first budget!
                </Typography>
              ) : (
                <Box
                  sx={{
                    display: "grid",
                    gridTemplateColumns: {
                      xs: "1fr",
                      sm: "repeat(2, 1fr)",
                    },
                    gap: 2,
                  }}
                >
                  {existingBudgets.map((budget) => {
                    const spent = expenses.reduce(
                      (sum, expense) =>
                        expense.category === budget.category &&
                        expense.date?.slice(0, 7) === budget.month
                          ? sum +
                            (Number.isFinite(Number(expense.amount))
                              ? Number(expense.amount)
                              : 0)
                          : sum,
                      0
                    );

                    const percentage =
                      budget.limit > 0 ? (spent / budget.limit) * 100 : 0;

                    return (
                      <Box
                        key={budget._id}
                        sx={{
                          p: 2,
                          borderRadius: 2,
                          backgroundColor: theme.palette.background.default,
                          border: `1px solid ${theme.palette.divider}`,
                        }}
                      >
                        <Typography
                          variant="subtitle1"
                          sx={{ fontWeight: 600 }}
                        >
                          {budget.category}
                        </Typography>

                        <Typography variant="h6" color="primary.main">
                          {formatCurrency(budget.limit)}
                        </Typography>

                        <Typography variant="caption" color="text.secondary">
                          {budget.month}
                        </Typography>

                        <Typography variant="body2" sx={{ mt: 1 }}>
                          Spent {formatCurrency(spent)} · Remaining{" "}
                          {formatCurrency(budget.limit - spent)} (
                          {percentage.toFixed(1)}% used)
                        </Typography>

                        <LinearProgress
                          variant="determinate"
                          value={Math.min(percentage, 100)}
                          color={
                            percentage > 100
                              ? "error"
                              : percentage >= 80
                                ? "warning"
                                : "primary"
                          }
                          sx={{ mt: 1, height: 6, borderRadius: 3 }}
                        />

                        <Box
                          sx={{
                            display: "flex",
                            justifyContent: "flex-end",
                            mt: 1,
                          }}
                        >
                          <Button
                            size="small"
                            startIcon={<Edit />}
                            onClick={() => handleEdit(budget)}
                          >
                            Edit
                          </Button>

                          <Button
                            size="small"
                            color="error"
                            startIcon={<Delete />}
                            onClick={() => handleDelete(budget)}
                          >
                            Delete
                          </Button>
                        </Box>
                      </Box>
                    );
                  })}
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}

export default SetBudget;
