// src/App.tsx
import { Routes, Route, Navigate, useLocation, useNavigate } from "react-router-dom";
import { AppBar, Avatar, Box, CssBaseline, IconButton, Toolbar, ThemeProvider, Tooltip, Typography, useMediaQuery, useTheme as useMuiTheme } from "@mui/material";
import { Menu as MenuIcon, Settings as SettingsIcon } from "@mui/icons-material";
import { useState } from "react";

import Dashboard from "./pages/Dashboard";
import AddExpense from "./pages/AddExpense";
import AddTransaction from "./pages/AddTransaction";
import SetBudget from "./pages/SetBudget";
import Reports from "./pages/Reports";
import Recommendations from "./pages/Recommendations";
import Analytics from "./pages/Analytics";
import Advisor from "./pages/Advisor";
import Transparency from "./pages/Transparency";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import VerifyEmail from "./pages/VerifyEmail";
import Settings from "./pages/Settings";
import Transactions from "./pages/Transactions";
import Income from "./pages/Income";
import Debt from "./pages/Debt";
import DataManagement from "./pages/DataManagement";

import SideBar from "./components/layout/SideBar";
import { BrandMark } from "./components/brand/Brand";
import appTheme from "./theme/theme";

// Define type for a user
interface User {
  _id: string;
  name: string;
  email: string;
}

function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(() => {
    const token = localStorage.getItem("token");
    if (!token) return null;
    try {
      const stored = localStorage.getItem("user");
      if (!stored) return null;
      const parsed = JSON.parse(stored) as User;
      if (!parsed?._id || !parsed?.email || !parsed?.name) throw new Error("Invalid stored user");
      return parsed;
    } catch {
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      return null;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const theme = useMuiTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const pageName = ({
    '/dashboard': 'Dashboard', '/transactions': 'Transactions', '/income': 'Income',
    '/debt': 'Debts', '/add-transaction': 'Add transaction', '/add-expense': 'Add expense',
    '/set-budget': 'Budgets', '/data-management': 'Data management', '/reports': 'Reports',
    '/recommendations': 'Recommendations', '/analytics': 'Analytics', '/advisor': 'Advisor',
    '/transparency': 'Transparency', '/settings': 'Settings',
  } as Record<string, string>)[location.pathname] || 'Finance overview';

  const handleDrawerToggle = () => {
    setMobileOpen(!mobileOpen);
  };

  return (
    <ThemeProvider theme={appTheme}>
      <CssBaseline />
      <Box sx={{ display: 'flex', minHeight: '100vh', width: '100%', overflowX: 'clip' }}>
        {user && (
          <SideBar
            mobileOpen={mobileOpen}
            onDrawerToggle={handleDrawerToggle}
          />
        )}

        <Box component="main" sx={{ flex: 1, minWidth: 0, width: 0, bgcolor: 'background.default', minHeight: '100vh' }}>
          {user && (
            <AppBar position="sticky" elevation={0} sx={{ zIndex: (muiTheme) => muiTheme.zIndex.drawer - 1, borderBottom: '1px solid', borderColor: 'divider' }}>
              <Toolbar sx={{ minHeight: { xs: 60, md: 70 }, px: { xs: 1.5, sm: 3, lg: 4 }, gap: 1.5 }}>
                {isMobile && (
                  <IconButton aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'} onClick={handleDrawerToggle} edge="start" sx={{ width: 44, height: 44 }}>
                    <MenuIcon />
                  </IconButton>
                )}
                <Box sx={{ display: { xs: 'none', sm: 'block' } }}><BrandMark size={32} /></Box>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography variant="caption" color="text.secondary" sx={{ display: { xs: 'none', sm: 'block' }, letterSpacing: '.04em' }}>PERSONAL FINANCE ADVISOR / WORKSPACE</Typography>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.3 }} noWrap>{pageName}</Typography>
                </Box>
                <Tooltip title="Settings">
                  <IconButton aria-label="Open settings" onClick={() => navigate('/settings')} sx={{ width: 44, height: 44, display: { xs: 'none', sm: 'inline-flex' } }}>
                    <SettingsIcon />
                  </IconButton>
                </Tooltip>
                <Avatar sx={{ width: 36, height: 36, bgcolor: 'primary.light', color: 'primary.dark', fontSize: 13, fontWeight: 700 }}>
                  {(user.name || user.email).trim().slice(0, 1).toUpperCase()}
                </Avatar>
              </Toolbar>
            </AppBar>
          )}
          <Box sx={{ width: '100%', maxWidth: 1520, mx: 'auto', minWidth: 0 }}>
          <Routes>
            <Route path="/" element={<Navigate to={user ? "/dashboard" : "/login"} />} />
            <Route path="/login" element={<Login onLogin={(user) => setUser(user)} />} />
            <Route path="/register" element={<Register onRegister={() => {}} />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            <Route path="/dashboard" element={user ? <Dashboard /> : <Navigate to="/login" />} />
            <Route path="/add-expense" element={user ? <AddExpense /> : <Navigate to="/login" />} />
            <Route path="/add-transaction" element={user ? <AddTransaction /> : <Navigate to="/login" />} />
            <Route path="/transactions" element={user ? <Transactions /> : <Navigate to="/login" />} />
            <Route path="/income" element={user ? <Income /> : <Navigate to="/login" />} />
            <Route path="/debt" element={user ? <Debt /> : <Navigate to="/login" />} />
            <Route path="/data-management" element={user ? <DataManagement /> : <Navigate to="/login" />} />
            <Route path="/set-budget" element={user ? <SetBudget /> : <Navigate to="/login" />} />
            <Route path="/reports" element={user ? <Reports /> : <Navigate to="/login" />} />
            <Route path="/advisor" element={user ? <Advisor /> : <Navigate to="/login" />} />
            <Route path="/recommendations" element={user ? <Recommendations /> : <Navigate to="/login" />} />
            <Route path="/analytics" element={user ? <Analytics /> : <Navigate to="/login" />} />
            <Route path="/transparency" element={user ? <Transparency /> : <Navigate to="/login" />} />
            <Route path="/settings" element={user ? <Settings onLogout={() => setUser(null)} /> : <Navigate to="/login" />} />
            <Route path="*" element={<Navigate to={user ? "/dashboard" : "/login"} />} />
          </Routes>
          </Box>
        </Box>
      </Box>
    </ThemeProvider>
  );
}

export default App;
