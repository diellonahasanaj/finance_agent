
import { useState, useEffect, useCallback } from "react";
import {
  Box,
  Typography,
  Card,
  CardContent,
  TextField,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  Alert,
  CircularProgress,
  Pagination,
  Tooltip,
} from "@mui/material";
import { Edit, Delete, Search, Add, Refresh, TrendingDown, TrendingUp } from "@mui/icons-material";
import { useNavigate } from "react-router-dom";
import API from "../services/api";
import { isValidTransactionAmount, isValidTransactionDate } from "../utils/transactions";

interface Transaction {
  _id: string;
  type: "income" | "expense";
  amount: number;
  date: string;
  category?: string;
  source?: string;
  description?: string;
  label?: string;
}

interface TransactionsResponse {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

interface ApiError {
  response?: {
    data?: {
      detail?: unknown;
      error?: {
        message?: unknown;
      };
    };
  };
}

const getErrorMessage = (error: unknown, fallback: string): string => {
  if (typeof error === "object" && error !== null && "response" in error) {
    const apiError = error as ApiError;
    const responseData = apiError.response?.data;

    if (typeof responseData?.error?.message === "string") {
      return responseData.error.message;
    }

    if (typeof responseData?.detail === "string") {
      return responseData.detail;
    }
  }

  return fallback;
};

const EXPENSE_CATEGORIES = [
  "Food", "Transportation", "Housing", "Utilities",
  "Entertainment", "Health", "Education", "Shopping", "Other",
];

const INCOME_SOURCES = ["Salary", "Freelance", "Investment", "Bonus", "Other"];

function Transactions() {
  const navigate = useNavigate();

  const [data, setData] = useState<TransactionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [month, setMonth] = useState("");
  const [page, setPage] = useState(1);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selected, setSelected] = useState<Transaction | null>(null);

  const [editForm, setEditForm] = useState({
    amount: "",
    date: "",
    category: "",
    source: "",
    description: "",
  });

  const [saving, setSaving] = useState(false);

  const currency = localStorage.getItem("currency") || "USD";

  const formatCurrency = (amount: number) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
    }).format(amount);

  const fetchTransactions = useCallback(async () => {
    try {
      const params: Record<string, string | number> = {
        page,
        page_size: 10,
      };

      if (search) params.search = search;
      if (typeFilter) params.type = typeFilter;
      if (month) params.month = month;

      const response = await API.get<TransactionsResponse>(
        "/finance/transactions",
        { params }
      );

      setData(response.data);
      setError("");
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Failed to load transactions"));
    } finally {
      setLoading(false);
    }
  }, [page, search, typeFilter, month]);

  useEffect(() => {
    let cancelled = false;

    const loadTransactions = async () => {
      try {
        const params: Record<string, string | number> = {
          page,
          page_size: 10,
        };

        if (search) params.search = search;
        if (typeFilter) params.type = typeFilter;
        if (month) params.month = month;

        const response = await API.get<TransactionsResponse>(
          "/finance/transactions",
          { params }
        );

        if (cancelled) return;

        setData(response.data);
        setError("");
      } catch (err: unknown) {
        if (!cancelled) {
          setError(getErrorMessage(err, "Failed to load transactions"));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void loadTransactions();

    return () => {
      cancelled = true;
    };
  }, [page, search, typeFilter, month]);

  const openEdit = (tx: Transaction) => {
    setSelected(tx);

    setEditForm({
      amount: String(tx.amount),
      date: tx.date?.slice(0, 10) || "",
      category: tx.category || "Other",
      source: tx.source || "",
      description: tx.description || "",
    });

    setEditOpen(true);
  };

  const handleSaveEdit = async () => {
    if (!selected) return;

    const amount = Number(editForm.amount);

    if (!isValidTransactionAmount(editForm.amount)) {
      setError("Enter an amount greater than zero.");
      return;
    }

    if (!isValidTransactionDate(editForm.date)) {
      setError("Enter a valid date.");
      return;
    }

    setSaving(true);

    try {
      const payload = {
        amount,
        date: editForm.date,
        ...(selected.type === "expense"
          ? {
              category: editForm.category,
              description: editForm.description,
            }
          : {
              source: editForm.source || null,
            }),
      };

      const endpoint =
        selected.type === "income"
          ? `/finance/income/${selected._id}`
          : `/finance/expense/${selected._id}`;

      await API.put(endpoint, payload);

      setSuccess("Transaction updated successfully");
      setError("");
      setEditOpen(false);

      await fetchTransactions();
    } catch (err: unknown) {
      setError(
        getErrorMessage(err, "Failed to update transaction")
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selected) return;

    setSaving(true);

    try {
      const endpoint =
        selected.type === "income"
          ? `/finance/income/${selected._id}`
          : `/finance/expense/${selected._id}`;

      await API.delete(endpoint);

      setSuccess("Transaction deleted successfully");
      setError("");
      setDeleteOpen(false);

      await fetchTransactions();
    } catch (err: unknown) {
      setError(
        getErrorMessage(err, "Failed to delete transaction")
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Box sx={{ p: { xs: 1.5, sm: 2.5, lg: 3 }, width: "100%", maxWidth: 1360, mx: "auto", minWidth: 0 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: { xs: "flex-start", sm: "center" }, mb: 2.5, flexWrap: "wrap", gap: 1.5 }}>
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography variant="h4" sx={{ fontWeight: 700, fontSize: { xs: "1.45rem", sm: "1.9rem" } }}>
            Transactions
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Manage your income and expense records
          </Typography>
        </Box>

        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", flexShrink: 0 }}>
          <Tooltip title="Refresh">
            <span>
              <IconButton aria-label="Refresh transactions" onClick={fetchTransactions} disabled={loading}>
                <Refresh />
              </IconButton>
            </span>
          </Tooltip>

          <Button
            variant="contained"
            startIcon={<Add />}
            onClick={() => navigate("/add-transaction")}
          >
            Add Transaction
          </Button>
        </Box>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError("")}>
          {error}
        </Alert>
      )}

      {success && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setSuccess("")}>
          {success}
        </Alert>
      )}

      <Card sx={{ mb: 2.5 }}>
        <CardContent sx={{ p: { xs: 1.5, sm: 2 } }}>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr) minmax(0, 1fr)", sm: "minmax(180px, 1.8fr) minmax(120px, 1fr) minmax(160px, 1fr) auto" }, gap: 1.25, alignItems: "center" }}>
            <TextField
              size="small"
              placeholder="Search..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              InputProps={{
                startAdornment: <Search sx={{ mr: 1, color: "text.secondary" }} />,
              }}
              fullWidth
              sx={{ gridColumn: { xs: "1 / -1", sm: "auto" }, minWidth: 0 }}
            />

            <FormControl size="small" fullWidth sx={{ minWidth: 0 }}>
              <InputLabel>Type</InputLabel>
              <Select
                value={typeFilter}
                label="Type"
                onChange={(e) => {
                  setTypeFilter(e.target.value);
                  setPage(1);
                }}
              >
                <MenuItem value="">All</MenuItem>
                <MenuItem value="income">Income</MenuItem>
                <MenuItem value="expense">Expense</MenuItem>
              </Select>
            </FormControl>

            <TextField
              size="small"
              type="month"
              label="Month"
              value={month}
              onChange={(e) => {
                setMonth(e.target.value);
                setPage(1);
              }}
              InputLabelProps={{ shrink: true }}
              fullWidth
              sx={{ minWidth: 0 }}
            />

            {(search || typeFilter || month) && (
              <Button
                size="small"
                onClick={() => {
                  setSearch("");
                  setTypeFilter("");
                  setMonth("");
                  setPage(1);
                }}
                sx={{ gridColumn: { xs: "1 / -1", sm: "auto" } }}
              >
                Clear
              </Button>
            )}
          </Box>
        </CardContent>
      </Card>

      <Card>
        <CardContent sx={{ p: 0 }}>
          {loading ? (
            <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
              <CircularProgress />
            </Box>
          ) : !data?.items.length ? (
            <Box sx={{ textAlign: "center", py: 8, px: 3 }}>
              <Typography variant="h6" color="text.secondary" gutterBottom>
                No transactions found
              </Typography>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                {search || typeFilter || month
                  ? "Try adjusting your filters."
                  : "Start by adding your first income or expense."}
              </Typography>

              <Button
                variant="contained"
                startIcon={<Add />}
                onClick={() => navigate("/add-transaction")}
              >
                Add Transaction
              </Button>
            </Box>
          ) : (
            <>
              <Box sx={{ display: { xs: "grid", md: "none" }, gridTemplateColumns: "minmax(0, 1fr)", gap: 1.25, p: { xs: 1.25, sm: 2 } }}>
                {data.items.map((tx) => (
                  <Card key={tx._id} variant="outlined" sx={{ borderRadius: 1.5, boxShadow: "none", minWidth: 0 }}>
                    <CardContent sx={{ p: 1.75, "&:last-child": { pb: 1.75 } }}>
                      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1, mb: 1 }}>
                        <Typography variant="caption" color="text.secondary">
                          {tx.date?.slice(0, 10) || "Date unavailable"}
                        </Typography>

                        <Chip
                          icon={tx.type === "income" ? <TrendingUp /> : <TrendingDown />}
                          label={tx.type === "income" ? "Income" : "Expense"}
                          size="small"
                          color={tx.type === "income" ? "success" : "error"}
                          variant="outlined"
                        />
                      </Box>

                      <Typography variant="subtitle2" sx={{ fontWeight: 700, overflowWrap: "anywhere" }}>
                        {tx.description || tx.label || tx.category || tx.source || "Transaction"}
                      </Typography>

                      {(tx.category || tx.source) && (
                        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.25, overflowWrap: "anywhere" }}>
                          {tx.category || tx.source}
                        </Typography>
                      )}

                      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1, mt: 1.5, pt: 1.25, borderTop: "1px solid", borderColor: "divider" }}>
                        <Typography variant="h6" sx={{ color: tx.type === "income" ? "success.dark" : "text.primary", overflowWrap: "anywhere" }}>
                          {tx.type === "income" ? "+" : "−"}{formatCurrency(tx.amount)}
                        </Typography>

                        <Box sx={{ display: "flex", flexShrink: 0 }}>
                          <Tooltip title="Edit">
                            <IconButton aria-label={`Edit ${tx.type}`} size="small" onClick={() => openEdit(tx)}>
                              <Edit fontSize="small" />
                            </IconButton>
                          </Tooltip>

                          <Tooltip title="Delete">
                            <IconButton
                              aria-label={`Delete ${tx.type}`}
                              size="small"
                              color="error"
                              onClick={() => {
                                setSelected(tx);
                                setDeleteOpen(true);
                              }}
                            >
                              <Delete fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        </Box>
                      </Box>
                    </CardContent>
                  </Card>
                ))}
              </Box>

              <TableContainer sx={{ display: { xs: "none", md: "block" }, width: "100%", overflowX: "auto" }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell sx={{ minWidth: 100 }}>Date</TableCell>
                      <TableCell sx={{ minWidth: 100 }}>Type</TableCell>
                      <TableCell sx={{ minWidth: 150 }}>Description</TableCell>
                      <TableCell sx={{ minWidth: 120 }}>Category / Source</TableCell>
                      <TableCell align="right" sx={{ minWidth: 120 }}>Amount</TableCell>
                      <TableCell align="center" sx={{ minWidth: 100 }}>Actions</TableCell>
                    </TableRow>
                  </TableHead>

                  <TableBody>
                    {data.items.map((tx) => (
                      <TableRow key={tx._id} hover>
                        <TableCell sx={{ fontSize: { xs: "0.75rem", sm: "0.875rem" } }}>
                          {tx.date?.slice(0, 10)}
                        </TableCell>

                        <TableCell>
                          <Chip
                            label={tx.type}
                            size="small"
                            color={tx.type === "income" ? "success" : "error"}
                            variant="outlined"
                          />
                        </TableCell>

                        <TableCell sx={{ fontSize: { xs: "0.75rem", sm: "0.875rem" }, maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {tx.description || tx.label || "—"}
                        </TableCell>

                        <TableCell sx={{ fontSize: { xs: "0.75rem", sm: "0.875rem" } }}>
                          {tx.category || tx.source || "—"}
                        </TableCell>

                        <TableCell align="right" sx={{ fontWeight: 600, color: tx.type === "income" ? "success.main" : "error.main", fontSize: { xs: "0.75rem", sm: "0.875rem" } }}>
                          {tx.type === "income" ? "+" : "-"}{formatCurrency(tx.amount)}
                        </TableCell>

                        <TableCell align="center">
                          <Tooltip title="Edit">
                            <IconButton size="small" onClick={() => openEdit(tx)}>
                              <Edit fontSize="small" />
                            </IconButton>
                          </Tooltip>

                          <Tooltip title="Delete">
                            <IconButton
                              size="small"
                              color="error"
                              onClick={() => {
                                setSelected(tx);
                                setDeleteOpen(true);
                              }}
                            >
                              <Delete fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>

              {data.total_pages > 1 && (
                <Box sx={{ display: "flex", justifyContent: "center", py: 2 }}>
                  <Pagination
                    count={data.total_pages}
                    page={page}
                    onChange={(_, p) => setPage(p)}
                    color="primary"
                    size={window.innerWidth < 600 ? "small" : "medium"}
                  />
                </Box>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={editOpen} onClose={() => setEditOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Edit Transaction</DialogTitle>

        <DialogContent>
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 2 }}>
            <TextField
              label="Amount"
              type="number"
              inputProps={{ step: "0.01", min: 0.01 }}
              value={editForm.amount}
              onChange={(e) => setEditForm({ ...editForm, amount: e.target.value })}
              fullWidth
            />

            <TextField
              label="Date"
              type="date"
              value={editForm.date}
              onChange={(e) => setEditForm({ ...editForm, date: e.target.value })}
              fullWidth
              InputLabelProps={{ shrink: true }}
            />

            {selected?.type === "expense" ? (
              <>
                <FormControl fullWidth>
                  <InputLabel>Category</InputLabel>
                  <Select
                    value={editForm.category}
                    label="Category"
                    onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                  >
                    {EXPENSE_CATEGORIES.map((c) => (
                      <MenuItem key={c} value={c}>{c}</MenuItem>
                    ))}
                  </Select>
                </FormControl>

                <TextField
                  label="Description"
                  value={editForm.description}
                  onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                  fullWidth
                />
              </>
            ) : (
              <FormControl fullWidth>
                <InputLabel>Source</InputLabel>
                <Select
                  value={editForm.source}
                  label="Source"
                  onChange={(e) => setEditForm({ ...editForm, source: e.target.value })}
                >
                  <MenuItem value="">No source</MenuItem>
                  {INCOME_SOURCES.map((s) => (
                    <MenuItem key={s} value={s}>{s}</MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
          </Box>
        </DialogContent>

        <DialogActions>
          <Button onClick={() => setEditOpen(false)}>Cancel</Button>
          <Button variant="contained" onClick={handleSaveEdit} disabled={saving}>
            {saving ? "Saving..." : "Save"}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={deleteOpen} onClose={() => setDeleteOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Delete Transaction</DialogTitle>

        <DialogContent>
          <Typography>
            Are you sure you want to delete this {selected?.type}? This action cannot be undone.
          </Typography>
        </DialogContent>

        <DialogActions>
          <Button onClick={() => setDeleteOpen(false)}>Cancel</Button>
          <Button color="error" variant="contained" onClick={handleDelete} disabled={saving}>
            {saving ? "Deleting..." : "Delete"}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

export default Transactions;
