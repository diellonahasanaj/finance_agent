import React from 'react';
import { Box, Paper, Typography } from '@mui/material';
import { BrandLockup } from '../brand/Brand';

interface AuthCardProps {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  icon?: React.ReactNode;
}

const AuthCard: React.FC<AuthCardProps> = ({ children, title, subtitle }) => (
  <Box
    component="main"
    sx={{
      display: 'grid',
      placeItems: 'center',
      minHeight: '100vh',
      width: '100%',
      px: { xs: 1.5, sm: 3 },
      py: { xs: 2, sm: 4 },
      background: 'linear-gradient(135deg, #f6f8f7 0%, #eef3f0 100%)',
    }}
  >
    <Paper
      elevation={0}
      sx={{
        width: '100%',
        maxWidth: 460,
        minWidth: 0,
        p: { xs: 2.5, sm: 4 },
        border: '1px solid',
        borderColor: 'divider',
        borderRadius: 2,
        boxShadow: '0 14px 40px rgba(23,43,58,.08)',
      }}
    >
      <Box sx={{ mb: 3 }}><BrandLockup markSize={42} subtitle="A clearer view of your finances" /></Box>
      <Typography variant="h4" component="h1" sx={{ mb: 0.75, fontSize: { xs: '1.55rem', sm: '1.8rem' } }}>
        {title}
      </Typography>
      {subtitle && <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>{subtitle}</Typography>}
      {children}
    </Paper>
  </Box>
);

export default AuthCard;
