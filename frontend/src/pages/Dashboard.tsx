
import { useState, useEffect, useCallback } from "react";
import {
  Box,
  Button,
  Typography,
  Paper,
  TextField,
  Grid,
  Card,
  CardContent,
  Avatar,
  LinearProgress,
  useTheme,
  alpha,
  IconButton,
  Tooltip,
  CircularProgress,
  Alert,
  Chip,
  Divider,
} from "@mui/material";
import {
  AccountBalanceWallet,
  TrendingUp,
  TrendingDown,
  Savings,
  Lightbulb,
  Refresh,
  Add,
  Warning,
  Timeline,
  ArrowForward,
} from "@mui/icons-material";
import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import API from "../services/api";
import {
  formatCurrency,
  formatCurrencyText,
  getLocalMonth,
} from "../utils/currency";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from "recharts";

const CHART_COLORS = [
  "#167653",
  "#3c9975",
  "#80b99e",
  "#aecfbd",
  "#687982",
  "#c9d8d0",
];

interface StatCard {
  title: string;
  value: string;
  change: number;
  icon: React.ReactNode;
  color: string;
}

interface DashboardData {
  total_income: number;
  total_expenses: number;
  net_income: number;
  balance: number;
  total_debts: number;
  budgets: Array<{
    category: string;
    limit: number;
    spent: number;
    remaining: number;
    percentage: number;
  }>;
  alerts: Array<{
    type: string;
    message: string;
    reason: string;
    impact: string;
  }>;
  recommendations: Array<{
    title: string;
    description: string;
    priority: string;
    reasoning: string;
    category: string;
  }>;
  recent_transactions: Array<{
    _id: string;
    amount: number;
    category?: string;
    source?: string;
    type?: "income" | "expense";
    date: string;
    description?: string;
  }>;
  income_count: number;
  expense_count: number;
  budget_count: number;
  debt_count: number;
  savings_rate: number;
  savings_goal_progress: number;
  categoryBreakdown?: Record<string, number>;
}

interface ApiError {
  response?: {
    data?: {
      detail?: string;
    };
  };
}

function Dashboard() {
  const theme = useTheme();
  const navigate = useNavigate();

  const [month, setMonth] = useState(() => getLocalMonth());
  const [dashboardData, setDashboardData] =
    useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Fetch dashboard data when the selected month changes.
  useEffect(() => {
    const controller = new AbortController();

    const loadDashboard = async () => {
      try {
        const response = await API.get<DashboardData>(
          "/finance/dashboard",
          {
            params: { month },
            signal: controller.signal,
          }
        );

        setDashboardData(response.data);
        setError("");
      } catch (err: unknown) {
        if (controller.signal.aborted) return;

        const apiError = err as ApiError;

        setError(
          apiError.response?.data?.detail ||
            "Failed to load dashboard data"
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    };

    void loadDashboard();

    return () => {
      controller.abort();
    };
  }, [month]);

  // Manual refresh function.
  const fetchDashboardData = useCallback(async () => {
    try {
      setLoading(true);

      const response = await API.get<DashboardData>(
        "/finance/dashboard",
        {
          params: { month },
        }
      );

      setDashboardData(response.data);
      setError("");
    } catch (err: unknown) {
      const apiError = err as ApiError;

      setError(
        apiError.response?.data?.detail ||
          "Failed to load dashboard data"
      );
    } finally {
      setLoading(false);
    }
  }, [month]);

  const stats: StatCard[] = dashboardData
    ? [
        {
          title: "Net Income",
          value: formatCurrency(dashboardData.net_income),
          change: dashboardData.savings_rate,
          icon: <AccountBalanceWallet />,
          color:
            dashboardData.net_income >= 0
              ? theme.palette.success.main
              : theme.palette.error.main,
        },
        {
          title: "Total Income",
          value: formatCurrency(dashboardData.total_income),
          change: dashboardData.savings_rate,
          icon: <TrendingUp />,
          color: theme.palette.success.main,
        },
        {
          title: "Total Expenses",
          value: formatCurrency(dashboardData.total_expenses),
          change: -dashboardData.savings_rate,
          icon: <TrendingDown />,
          color: theme.palette.error.main,
        },
        {
          title: "Total Debts",
          value: formatCurrency(dashboardData.total_debts),
          change: 0,
          icon: <Savings />,
          color: theme.palette.warning.main,
        },
      ]
    : [];

  const categoryChartData = Object.entries(
    dashboardData?.categoryBreakdown || {}
  )
    .filter(
      ([, amount]) =>
        Number.isFinite(Number(amount)) && Number(amount) > 0
    )
    .map(([category, amount]) => ({
      category,
      amount: Number(amount),
    }));

  return (
    <Box
      sx={{
        p: { xs: 1.5, sm: 2.5, lg: 3 },
        width: "100%",
        maxWidth: 1480,
        mx: "auto",
        minWidth: 0,
        minHeight: "100vh",
      }}
    >
      {loading ? (
        <Box
          sx={{
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            minHeight: "60vh",
          }}
        >
          <CircularProgress size={60} />
        </Box>
      ) : error ? (
        <Box
          sx={{
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            minHeight: "60vh",
          }}
        >
          <Typography variant="h6" color="error">
            {error}
          </Typography>
        </Box>
      ) : (
        <>
          <Box
            sx={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: { xs: "stretch", sm: "center" },
              flexDirection: { xs: "column", sm: "row" },
              mb: { xs: 2.5, sm: 3.5 },
              flexWrap: "wrap",
              gap: 2,
              minWidth: 0,
            }}
          >
            <Box sx={{ minWidth: 0, flex: 1 }}>
              <Typography
                variant="h3"
                component="h1"
                sx={{
                  fontWeight: 700,
                  mb: 0.75,
                  fontSize: {
                    xs: "1.55rem",
                    sm: "2rem",
                    lg: "2.2rem",
                  },
                  overflowWrap: "anywhere",
                }}
              >
                Financial Dashboard
              </Typography>

              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ maxWidth: 620 }}
              >
                Track your financial health and receive intelligent
                guidance
              </Typography>
            </Box>

            <Box
              sx={{
                display: "flex",
                gap: 1,
                alignItems: "center",
                width: { xs: "100%", sm: "auto" },
                minWidth: 0,
              }}
            >
              <Paper
                sx={{
                  p: 0.75,
                  display: "flex",
                  alignItems: "center",
                  gap: 0.75,
                  flex: { xs: 1, sm: "initial" },
                  minWidth: 0,
                  boxShadow: "none",
                  border: "1px solid",
                  borderColor: "divider",
                }}
              >
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ ml: 1 }}
                >
                  Month:
                </Typography>

                <TextField
                  type="month"
                  value={month}
                  onChange={(e) => setMonth(e.target.value)}
                  size="small"
                  sx={{
                    width: { xs: 140, sm: 150 },
                    minWidth: 0,
                  }}
                />
              </Paper>

              <Tooltip title="Refresh Data">
                <IconButton onClick={() => void fetchDashboardData()}>
                  <Refresh />
                </IconButton>
              </Tooltip>
            </Box>
          </Box>

          {dashboardData?.alerts &&
            dashboardData.alerts.length > 0 && (
              <Box
                sx={{
                  mb: 3,
                  display: "flex",
                  flexDirection: "column",
                  gap: 1,
                }}
              >
                {dashboardData.alerts.map((alert, index) => (
                  <Alert
                    key={`${alert.type}-${index}`}
                    severity={
                      alert.type === "error"
                        ? "error"
                        : alert.type === "warning"
                          ? "warning"
                          : "info"
                    }
                    icon={<Warning />}
                  >
                    <strong>{alert.message}</strong> —{" "}
                    {formatCurrencyText(alert.reason)}.{" "}
                    {formatCurrencyText(alert.impact)}
                  </Alert>
                ))}
              </Box>
            )}

          <Grid
            container
            spacing={{ xs: 1.5, sm: 2.5 }}
            sx={{
              mb: { xs: 2.5, sm: 3.5 },
              minWidth: 0,
            }}
          >
            {stats.map((stat, index) => (
              <Grid item key={stat.title} xs={12} sm={6} lg={3}>
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.1 }}
                >
                  <Card sx={{ height: "100%", minWidth: 0 }}>
                    <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                      <Box
                        sx={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 1,
                          flexWrap: "wrap",
                          mb: 1.5,
                          minWidth: 0,
                        }}
                      >
                        <Avatar
                          sx={{
                            backgroundColor: alpha(stat.color, 0.1),
                            color: stat.color,
                            width: 44,
                            height: 44,
                            flexShrink: 0,
                          }}
                        >
                          {stat.icon}
                        </Avatar>

                        {stat.title === "Net Income" && (
                          <Typography
                            variant="caption"
                            color={
                              stat.change >= 0
                                ? "success.main"
                                : "error.main"
                            }
                            sx={{
                              fontWeight: 600,
                              minWidth: 0,
                              textAlign: {
                                xs: "left",
                                sm: "right",
                              },
                              overflowWrap: "anywhere",
                            }}
                          >
                            {stat.change.toFixed(1)}% savings rate
                          </Typography>
                        )}
                      </Box>

                      <Typography
                        variant="h6"
                        sx={{
                          fontWeight: 700,
                          mb: 0.5,
                          overflowWrap: "anywhere",
                          fontSize: {
                            xs: "1rem",
                            sm: "1.1rem",
                          },
                        }}
                      >
                        {stat.value}
                      </Typography>

                      <Typography
                        variant="body2"
                        color="text.secondary"
                      >
                        {stat.title}
                      </Typography>
                    </CardContent>
                  </Card>
                </motion.div>
              </Grid>
            ))}
          </Grid>

          <Grid
            container
            spacing={{ xs: 1.5, sm: 2.5 }}
            sx={{
              mb: { xs: 2.5, sm: 3.5 },
              minWidth: 0,
            }}
          >
            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                  <Box sx={{ mb: 1.5 }}>
                    <Typography variant="h6" sx={{ fontWeight: 700 }}>
                      Income vs. expenses
                    </Typography>

                    <Typography
                      variant="caption"
                      color="text.secondary"
                    >
                      Recorded totals for {month}
                    </Typography>
                  </Box>

                  {dashboardData &&
                  (dashboardData.total_income > 0 ||
                    dashboardData.total_expenses > 0) ? (
                    <Box
                      role="img"
                      aria-label={`Income and expense totals for ${month}`}
                      sx={{
                        width: "100%",
                        height: { xs: 230, sm: 260 },
                        minWidth: 0,
                      }}
                    >
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={[
                            {
                              label: "Income",
                              amount: dashboardData.total_income,
                            },
                            {
                              label: "Expenses",
                              amount: dashboardData.total_expenses,
                            },
                          ]}
                          margin={{
                            top: 8,
                            right: 8,
                            left: -12,
                            bottom: 0,
                          }}
                        >
                          <CartesianGrid
                            vertical={false}
                            stroke="#e8eeeb"
                            strokeDasharray="3 3"
                          />

                          <XAxis
                            dataKey="label"
                            tickLine={false}
                            axisLine={false}
                            tick={{
                              fill: "#687982",
                              fontSize: 12,
                            }}
                          />

                          <YAxis
                            width={66}
                            tickFormatter={(value) =>
                              formatCurrency(Number(value))
                            }
                            tickLine={false}
                            axisLine={false}
                            tick={{
                              fill: "#687982",
                              fontSize: 10,
                            }}
                          />

                          <ChartTooltip
                            formatter={(value) => [
                              formatCurrency(Number(value)),
                              "Recorded amount",
                            ]}
                            contentStyle={{
                              borderRadius: 10,
                              borderColor: "#e2e9e5",
                              boxShadow:
                                "0 4px 14px rgba(23,43,58,.08)",
                            }}
                          />

                          <Bar
                            dataKey="amount"
                            radius={[6, 6, 0, 0]}
                            maxBarSize={64}
                          >
                            <Cell fill="#167653" />
                            <Cell fill="#87949c" />
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </Box>
                  ) : (
                    <Box
                      sx={{
                        minHeight: { xs: 190, sm: 220 },
                        display: "grid",
                        placeItems: "center",
                        textAlign: "center",
                        px: 2,
                      }}
                    >
                      <Box>
                        <Timeline
                          sx={{
                            color: "text.disabled",
                            fontSize: 32,
                            mb: 0.5,
                          }}
                        />

                        <Typography
                          variant="body2"
                          color="text.secondary"
                        >
                          No income or expense records for {month} yet.
                        </Typography>
                      </Box>
                    </Box>
                  )}
                </CardContent>
              </Card>
            </Grid>

            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                  <Box sx={{ mb: 1.5 }}>
                    <Typography variant="h6" sx={{ fontWeight: 700 }}>
                      Expense categories
                    </Typography>

                    <Typography
                      variant="caption"
                      color="text.secondary"
                    >
                      Recorded spending for {month}
                    </Typography>
                  </Box>

                  {categoryChartData.length > 0 ? (
                    <>
                      <Box
                        sx={{
                          position: "relative",
                          width: "100%",
                          height: { xs: 210, sm: 230 },
                          minWidth: 0,
                        }}
                      >
                        <ResponsiveContainer
                          width="100%"
                          height="100%"
                        >
                          <PieChart>
                            <Pie
                              data={categoryChartData}
                              dataKey="amount"
                              nameKey="category"
                              innerRadius="57%"
                              outerRadius="82%"
                              paddingAngle={2}
                              stroke="none"
                            >
                              {categoryChartData.map(
                                (item, index) => (
                                  <Cell
                                    key={item.category}
                                    fill={
                                      CHART_COLORS[
                                        index % CHART_COLORS.length
                                      ]
                                    }
                                  />
                                )
                              )}
                            </Pie>

                            <ChartTooltip
                              formatter={(value, _name, item) => [
                                formatCurrency(Number(value)),
                                item.payload.category,
                              ]}
                              contentStyle={{
                                borderRadius: 10,
                                borderColor: "#e2e9e5",
                                boxShadow:
                                  "0 4px 14px rgba(23,43,58,.08)",
                              }}
                            />
                          </PieChart>
                        </ResponsiveContainer>

                        <Box
                          sx={{
                            position: "absolute",
                            inset: 0,
                            display: "grid",
                            placeContent: "center",
                            textAlign: "center",
                            pointerEvents: "none",
                          }}
                        >
                          <Typography
                            variant="caption"
                            color="text.secondary"
                          >
                            Total expenses
                          </Typography>

                          <Typography
                            variant="subtitle1"
                            sx={{ fontWeight: 750 }}
                          >
                            {formatCurrency(
                              dashboardData?.total_expenses || 0
                            )}
                          </Typography>
                        </Box>
                      </Box>

                      <Divider sx={{ my: 1.5 }} />

                      <Box
                        sx={{
                          display: "grid",
                          gridTemplateColumns: {
                            xs: "1fr",
                            sm: "1fr 1fr",
                          },
                          gap: 1,
                        }}
                      >
                        {categoryChartData.map((item, index) => (
                          <Box
                            key={item.category}
                            sx={{
                              display: "flex",
                              alignItems: "center",
                              gap: 0.9,
                              minWidth: 0,
                            }}
                          >
                            <Box
                              aria-hidden="true"
                              sx={{
                                width: 9,
                                height: 9,
                                borderRadius: "50%",
                                flexShrink: 0,
                                bgcolor:
                                  CHART_COLORS[
                                    index % CHART_COLORS.length
                                  ],
                              }}
                            />

                            <Typography
                              variant="caption"
                              sx={{
                                flex: 1,
                                minWidth: 0,
                                overflowWrap: "anywhere",
                              }}
                            >
                              {item.category}
                            </Typography>

                            <Typography
                              variant="caption"
                              sx={{
                                fontWeight: 650,
                                flexShrink: 0,
                              }}
                            >
                              {formatCurrency(item.amount)}
                            </Typography>
                          </Box>
                        ))}
                      </Box>
                    </>
                  ) : (
                    <Box
                      sx={{
                        minHeight: { xs: 190, sm: 220 },
                        display: "grid",
                        placeItems: "center",
                        textAlign: "center",
                        px: 2,
                      }}
                    >
                      <Box>
                        <AccountBalanceWallet
                          sx={{
                            color: "text.disabled",
                            fontSize: 32,
                            mb: 0.5,
                          }}
                        />

                        <Typography
                          variant="body2"
                          color="text.secondary"
                        >
                          No expenses recorded for {month}.
                        </Typography>
                      </Box>
                    </Box>
                  )}
                </CardContent>
              </Card>
            </Grid>

            <Grid item xs={12} sx={{ minWidth: 0 }}>
              <Paper
                sx={{
                  p: { xs: 1.75, sm: 2 },
                  display: "flex",
                  alignItems: {
                    xs: "flex-start",
                    sm: "center",
                  },
                  flexDirection: {
                    xs: "column",
                    sm: "row",
                  },
                  gap: 1.5,
                  border: "1px solid",
                  borderColor: "divider",
                  boxShadow: "none",
                }}
              >
                <Timeline
                  sx={{
                    color: "primary.main",
                    mt: { xs: 0.25, sm: 0 },
                    flexShrink: 0,
                  }}
                />

                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography
                    variant="subtitle2"
                    sx={{ fontWeight: 700 }}
                  >
                    Monthly trend
                  </Typography>

                  <Typography
                    variant="body2"
                    color="text.secondary"
                  >
                    This dashboard is filtered to {month}. Multi-month
                    income and expense trends are shown in Analytics.
                  </Typography>
                </Box>

                <Button
                  onClick={() => navigate("/analytics")}
                  endIcon={<ArrowForward />}
                  sx={{ flexShrink: 0 }}
                >
                  View analytics
                </Button>
              </Paper>
            </Grid>
          </Grid>

          {dashboardData?.budgets &&
            dashboardData.budgets.length > 0 && (
              <Card
                sx={{
                  mb: { xs: 2.5, sm: 3.5 },
                  minWidth: 0,
                }}
              >
                <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                  <Typography
                    variant="h6"
                    sx={{ fontWeight: 600, mb: 2 }}
                  >
                    Budget Status
                  </Typography>

                  <Grid container spacing={2}>
                    {dashboardData.budgets.map((budget) => (
                      <Grid
                        item
                        xs={12}
                        sm={6}
                        lg={4}
                        key={budget.category}
                        sx={{ minWidth: 0 }}
                      >
                        <Box
                          sx={{
                            mb: 1,
                            display: "flex",
                            justifyContent: "space-between",
                            gap: 1,
                            flexWrap: "wrap",
                          }}
                        >
                          <Typography variant="body2">
                            {budget.category}
                          </Typography>

                          <Typography
                            variant="body2"
                            sx={{ fontWeight: 600 }}
                          >
                            {formatCurrency(budget.spent)} /{" "}
                            {formatCurrency(budget.limit)} ·{" "}
                            {budget.percentage.toFixed(0)}% used
                          </Typography>
                        </Box>

                        <LinearProgress
                          variant="determinate"
                          value={Math.min(budget.percentage, 100)}
                          color={
                            budget.percentage > 100
                              ? "error"
                              : budget.percentage >= 80
                                ? "warning"
                                : "primary"
                          }
                          sx={{
                            height: 8,
                            borderRadius: 4,
                          }}
                        />
                      </Grid>
                    ))}
                  </Grid>
                </CardContent>
              </Card>
            )}

          <Grid
            container
            spacing={{ xs: 1.5, sm: 2.5 }}
            sx={{ minWidth: 0 }}
          >
            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                  <Box
                    sx={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      mb: 3,
                    }}
                  >
                    <Typography
                      variant="h6"
                      sx={{ fontWeight: 600 }}
                    >
                      Recent Transactions
                    </Typography>

                    <IconButton
                      size="small"
                      onClick={() => navigate("/add-transaction")}
                    >
                      <Add />
                    </IconButton>
                  </Box>

                  <Box
                    sx={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 2,
                    }}
                  >
                    {dashboardData?.recent_transactions?.map(
                      (transaction) => (
                        <Box
                          key={transaction._id}
                          sx={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: 1,
                            p: 2,
                            borderRadius: 2,
                            backgroundColor: alpha(
                              theme.palette.background.default,
                              0.5
                            ),
                          }}
                        >
                          <Box sx={{ minWidth: 0, flex: 1 }}>
                            <Typography
                              variant="body2"
                              sx={{
                                fontWeight: 600,
                                overflowWrap: "anywhere",
                              }}
                            >
                              {transaction.description ||
                                transaction.category ||
                                transaction.source ||
                                "Transaction"}
                            </Typography>

                            <Typography
                              variant="caption"
                              color="text.secondary"
                            >
                              {transaction.category ||
                                transaction.source ||
                                "General"}{" "}
                              • {transaction.date}
                            </Typography>
                          </Box>

                          <Typography
                            variant="body2"
                            sx={{
                              fontWeight: 600,
                              flexShrink: 0,
                              textAlign: "right",
                              overflowWrap: "anywhere",
                              color: (
                                transaction.type
                                  ? transaction.type === "income"
                                  : Boolean(transaction.source)
                              )
                                ? theme.palette.success.main
                                : theme.palette.error.main,
                            }}
                          >
                            {(
                              transaction.type
                                ? transaction.type === "income"
                                : Boolean(transaction.source)
                            )
                              ? "+"
                              : "-"}
                            {formatCurrency(transaction.amount)}
                          </Typography>
                        </Box>
                      )
                    )}

                    {!dashboardData?.recent_transactions?.length && (
                      <Typography
                        variant="body2"
                        color="text.secondary"
                      >
                        No transactions yet. Start by adding your income
                        and expenses.
                      </Typography>
                    )}
                  </Box>
                </CardContent>
              </Card>
            </Grid>

            <Grid item xs={12} lg={6} sx={{ minWidth: 0 }}>
              <Card sx={{ height: "100%", minWidth: 0 }}>
                <CardContent sx={{ p: { xs: 2, sm: 2.5 } }}>
                  <Box
                    sx={{
                      display: "flex",
                      alignItems: "center",
                      mb: 3,
                    }}
                  >
                    <Avatar
                      sx={{
                        backgroundColor: alpha(
                          theme.palette.secondary.main,
                          0.1
                        ),
                        color: theme.palette.secondary.main,
                        mr: 2,
                      }}
                    >
                      <Lightbulb />
                    </Avatar>

                    <Typography
                      variant="h6"
                      sx={{ fontWeight: 600 }}
                    >
                      Recommendations
                    </Typography>
                  </Box>

                  <Box
                    sx={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 2,
                    }}
                  >
                    {dashboardData?.recommendations
                      ?.slice(0, 3)
                      .map((rec, index) => (
                        <Paper
                          key={`${rec.title}-${index}`}
                          sx={{ p: 2, borderRadius: 2 }}
                          elevation={0}
                        >
                          <Box
                            sx={{
                              display: "flex",
                              alignItems: "center",
                              gap: 1,
                              mb: 1,
                              flexWrap: "wrap",
                              minWidth: 0,
                            }}
                          >
                            <Typography
                              variant="body2"
                              sx={{
                                fontWeight: 600,
                                flex: 1,
                                minWidth: 0,
                                overflowWrap: "anywhere",
                              }}
                            >
                              {rec.title}
                            </Typography>

                            <Chip
                              label={rec.priority}
                              size="small"
                              color={
                                rec.priority === "high"
                                  ? "error"
                                  : "warning"
                              }
                            />
                          </Box>

                          <Typography
                            variant="body2"
                            color="text.secondary"
                          >
                            {formatCurrencyText(rec.reasoning)}
                          </Typography>
                        </Paper>
                      ))}

                    {!dashboardData?.recommendations?.length && (
                      <Typography
                        variant="body2"
                        color="text.secondary"
                      >
                        Add income, expenses, and budgets to receive
                        personalized recommendations.
                      </Typography>
                    )}
                  </Box>

                  <Box
                    sx={{
                      mt: 3,
                      p: 2,
                      borderRadius: 2,
                      backgroundColor: alpha(
                        theme.palette.success.main,
                        0.05
                      ),
                    }}
                  >
                    <Typography
                      variant="body2"
                      color="text.secondary"
                      sx={{ mb: 1 }}
                    >
                      Savings Goal Progress (20% target)
                    </Typography>

                    <LinearProgress
                      variant="determinate"
                      value={
                        dashboardData?.savings_goal_progress || 0
                      }
                      sx={{
                        height: 8,
                        borderRadius: 4,
                      }}
                    />

                    <Typography
                      variant="caption"
                      color="text.secondary"
                      sx={{
                        mt: 1,
                        display: "block",
                      }}
                    >
                      {(
                        dashboardData?.savings_goal_progress || 0
                      ).toFixed(0)}
                      % of monthly savings goal achieved
                    </Typography>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          </Grid>
        </>
      )}
    </Box>
  );
}

export default Dashboard;
