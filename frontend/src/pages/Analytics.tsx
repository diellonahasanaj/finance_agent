
import { useState, useEffect, useCallback } from "react";
import {
  Box,
  Typography,
  Paper,
  Grid,
  Card,
  CardContent,
  CircularProgress,
  Alert,
  useTheme,
  alpha,
  IconButton,
  Tooltip,
} from "@mui/material";
import {
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as ChartTooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Refresh, TrendingUp, TrendingDown } from "@mui/icons-material";
import API from "../services/api";
import { formatCurrency } from "../utils/currency";

interface CategoryData {
  category: string;
  amount: number;
}

interface TrendData {
  month: string;
  income: number;
  expenses: number;
  savings: number;
}

interface AnalyticsData {
  categoryBreakdown: CategoryData[];
  monthlyTrends: TrendData[];
  budgetStatus: {
    total_budget: number;
    total_spent: number;
    percentage: number;
  };
  savingsRate: number;
  period?: string;
  period_start?: string;
}

interface ApiError {
  response?: {
    data?: {
      detail?: string;
    };
  };
}

const COLORS = [
  "#167653", "#3c9975", "#80b99e", "#aecfbd",
  "#687982", "#91a19a", "#c9d8d0", "#496254",
];

function AnalyticsPage() {
  const theme = useTheme();
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchAnalyticsData = useCallback(async () => {
    try {
      setLoading(true);
      const response = await API.get<AnalyticsData>(
        "/finance/analytics",
        { params: { months: 6 } }
      );
      setData(response.data);
      setError("");
    } catch (err: unknown) {
      const apiError = err as ApiError;
      setError(
        apiError.response?.data?.detail || "Failed to load analytics"
      );
    } finally {
      setLoading(false);
    }
  }, []);

 useEffect(() => {
  const loadAnalytics = async () => {
    await fetchAnalyticsData();
  };

  void loadAnalytics();
}, [fetchAnalyticsData]);

  const trendPeriod = data?.period_start && data?.period
    ? `${data.period_start} to ${data.period}`
    : "the selected six-month period";

  return (
    <Box sx={{ p: { xs: 1.5, sm: 2.5, lg: 3 }, width: "100%", maxWidth: 1360, mx: "auto", minWidth: 0 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: { xs: "flex-start", sm: "center" }, mb: { xs: 2.5, sm: 3.5 }, flexWrap: "wrap", gap: 1.5, minWidth: 0 }}>
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography variant="h3" component="h1" sx={{ fontWeight: 700, mb: 0.75, fontSize: { xs: "1.55rem", sm: "2rem", lg: "2.2rem" }, overflowWrap: "anywhere" }}>
            Financial Analytics
          </Typography>
          <Typography variant="body1" color="text.secondary">
            Real spending patterns and trends from your transaction data
          </Typography>
        </Box>
        <Tooltip title="Refresh Analytics">
          <span>
            <IconButton aria-label="Refresh analytics" onClick={fetchAnalyticsData} disabled={loading}>
              <Refresh />
            </IconButton>
          </span>
        </Tooltip>
      </Box>

      {loading && (
        <Box sx={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "60vh" }}>
          <CircularProgress size={60} />
        </Box>
      )}

      {error && !loading && <Alert severity="error" sx={{ mb: 3 }}>{error}</Alert>}

      {!loading && data && (
        <>
          <Grid container spacing={{ xs: 1.5, sm: 2.5 }} sx={{ mb: { xs: 2.5, sm: 3.5 }, minWidth: 0 }}>
            <Grid item xs={12} sm={6}>
              <Paper sx={{ p: { xs: 1.75, sm: 2 }, minWidth: 0, borderRadius: 1.5, background: alpha(theme.palette.success.main, 0.06) }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                  <TrendingUp sx={{ color: theme.palette.success.main }} />
                  <Box>
                    <Typography variant="body2" color="text.secondary">Savings Rate ({trendPeriod})</Typography>
                    <Typography variant="h6" sx={{ fontWeight: 700, color: theme.palette.success.main }}>
                      {data.savingsRate.toFixed(1)}%
                    </Typography>
                  </Box>
                </Box>
              </Paper>
            </Grid>
            <Grid item xs={12} sm={6}>
              <Paper sx={{ p: { xs: 1.75, sm: 2 }, minWidth: 0, borderRadius: 1.5, background: alpha(theme.palette.warning.main, 0.06) }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                  <TrendingDown sx={{ color: theme.palette.warning.main }} />
                  <Box>
                    <Typography variant="body2" color="text.secondary">Current month budget usage ({data.period || "current month"})</Typography>
                    <Typography variant="h6" sx={{ fontWeight: 700, color: theme.palette.warning.main }}>
                      {data.budgetStatus.percentage.toFixed(1)}%
                    </Typography>
                  </Box>
                </Box>
              </Paper>
            </Grid>
          </Grid>

          <Grid container spacing={{ xs: 1.5, sm: 2.5 }} sx={{ mb: { xs: 2.5, sm: 3.5 }, minWidth: 0 }}>
            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 1.75, sm: 2.5 } }}>
                  <Typography variant="h6" sx={{ fontWeight: 650, mb: 2, overflowWrap: "anywhere" }}>Spending by Category ({trendPeriod})</Typography>
                  {data.categoryBreakdown.length > 0 ? (
                    <ResponsiveContainer width="100%" height={300}>
                      <PieChart>
                        <Pie
                          data={data.categoryBreakdown}
                          cx="50%"
                          cy="50%"
                          labelLine={false}
                          label={({ category, percent }) => `${category}: ${((percent ?? 0) * 100).toFixed(0)}%`}
                          outerRadius={80}
                          dataKey="amount"
                        >
                          {data.categoryBreakdown.map((_, index) => (
                            <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                          ))}
                        </Pie>
                        <ChartTooltip formatter={(value) => formatCurrency(Number(value))} />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <Typography color="text.secondary">No spending data available</Typography>
                  )}
                </CardContent>
              </Card>
            </Grid>

            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 1.75, sm: 2.5 } }}>
                  <Typography variant="h6" sx={{ fontWeight: 650, mb: 2, overflowWrap: "anywhere" }}>Category Breakdown ({trendPeriod})</Typography>
                  <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
                    {data.categoryBreakdown.map((category, index) => {
                      const total = data.categoryBreakdown.reduce((sum, c) => sum + c.amount, 0);
                      const percentage = total > 0 ? ((category.amount / total) * 100).toFixed(1) : "0";
                      return (
                        <Box key={category.category}>
                          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 0.5, mb: 0.5 }}>
                            <Typography variant="body2" sx={{ minWidth: 0, overflowWrap: "anywhere" }}>{category.category}</Typography>
                            <Typography variant="body2" sx={{ fontWeight: 600, minWidth: 0, overflowWrap: "anywhere" }}>
                              {formatCurrency(category.amount)} ({percentage}%)
                            </Typography>
                          </Box>
                          <Box sx={{ height: 6, borderRadius: 3, backgroundColor: alpha(theme.palette.divider, 0.2) }}>
                            <Box
                              sx={{
                                height: "100%",
                                width: `${percentage}%`,
                                backgroundColor: COLORS[index % COLORS.length],
                                borderRadius: 3,
                              }}
                            />
                          </Box>
                        </Box>
                      );
                    })}
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          </Grid>

          <Card sx={{ minWidth: 0 }}>
            <CardContent sx={{ p: { xs: 1.75, sm: 2.5 }, minWidth: 0 }}>
              <Typography variant="h6" sx={{ fontWeight: 650, mb: 2, overflowWrap: "anywhere" }}>Monthly Trends ({trendPeriod})</Typography>
              {data.monthlyTrends.length > 0 ? (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={data.monthlyTrends}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" />
                    <YAxis tickFormatter={(value) => formatCurrency(Number(value))} />
                    <ChartTooltip formatter={(value) => formatCurrency(Number(value))} />
                    <Legend />
                    <Line type="monotone" dataKey="income" stroke="#167653" strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} name="Income" />
                    <Line type="monotone" dataKey="expenses" stroke="#687982" strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} name="Expenses" />
                    <Line type="monotone" dataKey="savings" stroke="#aecfbd" strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} name="Savings" />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <Typography color="text.secondary">
                  Add transactions with dates to see monthly trends.
                </Typography>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </Box>
  );
}

export default AnalyticsPage;
