import { Box, Typography } from '@mui/material';

interface BrandMarkProps {
  size?: number;
}

export function BrandMark({ size = 40 }: BrandMarkProps) {
  return (
    <Box
      component="svg"
      viewBox="0 0 48 48"
      role="img"
      aria-label="Personal Finance Advisor logo"
      sx={{ width: size, height: size, display: 'block', flexShrink: 0 }}
    >
      <rect x="1" y="1" width="46" height="46" rx="14" fill="#167653" />
      <circle cx="24" cy="24" r="14" fill="none" stroke="#ffffff" strokeWidth="1.8" opacity="0.92" />
      <path
        d="M15.5 29.5 21 24l4 3.5 8-9"
        fill="none"
        stroke="#ffffff"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M28.5 18.5H33v4.5" fill="none" stroke="#ffffff" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="15.5" cy="29.5" r="1.6" fill="#c8f0dc" />
    </Box>
  );
}

interface BrandLockupProps {
  markSize?: number;
  subtitle?: string;
}

export function BrandLockup({ markSize = 42, subtitle = 'Personal finance management' }: BrandLockupProps) {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, minWidth: 0 }}>
      <BrandMark size={markSize} />
      <Box sx={{ minWidth: 0 }}>
        <Typography sx={{ fontSize: 14, fontWeight: 750, lineHeight: 1.2, color: 'text.primary', overflowWrap: 'anywhere' }}>
          Personal Finance Advisor
        </Typography>
        {subtitle && <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.2 }}>{subtitle}</Typography>}
      </Box>
    </Box>
  );
}
