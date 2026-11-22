import {
  Divider, Drawer, List, ListItemButton, ListItemIcon, ListItemText,
  ListSubheader, Typography, Box, useMediaQuery, useTheme,
} from '@mui/material';
import {
  AccountBalance, AccountBalanceWallet, AddCircleOutline, Analytics,
  Assessment, Chat, CloudUpload, CreditCard, Dashboard, Lightbulb,
  Visibility, Settings, ReceiptLong,
} from '@mui/icons-material';
import { useLocation, useNavigate } from 'react-router-dom';
import { BrandLockup } from '../brand/Brand';

export const DRAWER_WIDTH = 256;

const sections = [
  {
    title: 'OVERVIEW',
    items: [
      { label: 'Dashboard', path: '/dashboard', icon: <Dashboard /> },
      { label: 'Transactions', path: '/transactions', icon: <ReceiptLong /> },
    ],
  },
  {
    title: 'MONEY',
    items: [
      { label: 'Income', path: '/income', icon: <AccountBalanceWallet /> },
      { label: 'Add transaction', path: '/add-transaction', icon: <AddCircleOutline /> },
      { label: 'Budgets', path: '/set-budget', icon: <AccountBalance /> },
      { label: 'Debts', path: '/debt', icon: <CreditCard /> },
      { label: 'Data management', path: '/data-management', icon: <CloudUpload /> },
    ],
  },
  {
    title: 'INSIGHTS',
    items: [
      { label: 'Reports', path: '/reports', icon: <Assessment /> },
      { label: 'Recommendations', path: '/recommendations', icon: <Lightbulb /> },
      { label: 'Analytics', path: '/analytics', icon: <Analytics /> },
      { label: 'Advisor', path: '/advisor', icon: <Chat /> },
    ],
  },
  {
    title: 'ACCOUNT',
    items: [
      { label: 'Transparency', path: '/transparency', icon: <Visibility /> },
      { label: 'Settings', path: '/settings', icon: <Settings /> },
    ],
  },
];

interface SideBarProps {
  mobileOpen?: boolean;
  onDrawerToggle?: () => void;
}

function SideBar({ mobileOpen = false, onDrawerToggle }: SideBarProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));

  return (
    <Drawer
      variant={isMobile ? 'temporary' : 'permanent'}
      open={isMobile ? mobileOpen : true}
      onClose={onDrawerToggle}
      ModalProps={{ keepMounted: true }}
      sx={{
        width: DRAWER_WIDTH,
        flexShrink: 0,
        '& .MuiDrawer-paper': {
          width: DRAWER_WIDTH,
          maxWidth: 'calc(100vw - 40px)',
          boxSizing: 'border-box',
          display: 'flex',
          flexDirection: 'column',
          borderRight: '1px solid #e6ebed',
          backgroundColor: '#ffffff',
          color: 'text.primary',
        },
      }}
    >
      <Box sx={{ px: 2.25, py: 2, minHeight: 76, display: 'flex', alignItems: 'center' }}>
        <BrandLockup markSize={38} subtitle="Plan • track • grow" />
      </Box>
      <Divider />
      <Box component="nav" aria-label="Main navigation" sx={{ flex: 1, overflowY: 'auto', py: 1.25 }}>
        {sections.map((section) => (
          <List
            key={section.title}
            disablePadding
            subheader={
              <ListSubheader disableSticky sx={{ px: 2.5, py: 0.7, bgcolor: 'transparent', color: '#8a98a3', fontSize: 10, fontWeight: 750, letterSpacing: '.1em', lineHeight: 1.4 }}>
                {section.title}
              </ListSubheader>
            }
          >
            {section.items.map((item) => {
              const selected = location.pathname === item.path || (item.path === '/add-transaction' && location.pathname === '/add-expense');
              return (
                <ListItemButton
                  key={item.path}
                  selected={selected}
                  aria-current={selected ? 'page' : undefined}
                  onClick={() => {
                    navigate(item.path);
                    if (isMobile) onDrawerToggle?.();
                  }}
                  sx={{ mx: 1.25, mb: 0.35, minHeight: 42, borderRadius: 1.5, px: 1.25, color: 'text.secondary', '& .MuiListItemIcon-root': { color: 'inherit' }, '&.Mui-selected': { color: 'primary.dark', bgcolor: 'primary.light', '&:hover': { bgcolor: 'primary.light' } } }}
                >
                  <ListItemIcon sx={{ minWidth: 36 }}>{item.icon}</ListItemIcon>
                  <ListItemText primary={item.label} primaryTypographyProps={{ fontSize: 13.5, fontWeight: selected ? 650 : 500 }} />
                </ListItemButton>
              );
            })}
          </List>
        ))}
      </Box>
      <Divider />
      <Box sx={{ px: 2.5, py: 1.75 }}>
        <Typography variant="caption" color="text.secondary">A clear view of your money</Typography>
      </Box>
    </Drawer>
  );
}

export default SideBar;
