import { createTheme } from '@mui/material/styles';

const theme = createTheme({
  breakpoints: { values: { xs: 0, sm: 600, md: 900, lg: 1100, xl: 1536 } },
  palette: {
    mode: 'light',
    primary: { main: '#167653', light: '#e8f4ee', dark: '#105b3f', contrastText: '#ffffff' },
    secondary: { main: '#516274', light: '#eef2f5', dark: '#344557' },
    success: { main: '#168258', light: '#e8f4ee', dark: '#106443' },
    warning: { main: '#a86610', light: '#fff5e5', dark: '#81500c' },
    error: { main: '#b54747', light: '#fff0f0', dark: '#923737' },
    info: { main: '#356b8c', light: '#edf5f9', dark: '#28536e' },
    background: { default: '#f5f7f8', paper: '#ffffff' },
    text: { primary: '#172b3a', secondary: '#647482' },
    divider: '#e5eaed',
  },
  typography: {
    fontFamily: 'Inter, "Segoe UI", Roboto, Arial, sans-serif',
    h1: { fontSize: '2.25rem', fontWeight: 700, lineHeight: 1.2, letterSpacing: '-0.04em' },
    h2: { fontSize: '1.85rem', fontWeight: 700, lineHeight: 1.25, letterSpacing: '-0.03em' },
    h3: { fontSize: '1.6rem', fontWeight: 700, lineHeight: 1.3, letterSpacing: '-0.025em' },
    h4: { fontSize: '1.45rem', fontWeight: 700, lineHeight: 1.3, letterSpacing: '-0.02em' },
    h5: { fontSize: '1.15rem', fontWeight: 650, lineHeight: 1.4 },
    h6: { fontSize: '1rem', fontWeight: 650, lineHeight: 1.4 },
    body1: { fontSize: '0.96rem', lineHeight: 1.55 },
    body2: { fontSize: '0.875rem', lineHeight: 1.5 },
    button: { fontSize: '0.875rem', fontWeight: 650, textTransform: 'none' },
    caption: { fontSize: '0.75rem', lineHeight: 1.45 },
  },
  shape: { borderRadius: 12 },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: { backgroundColor: '#f5f7f8', color: '#172b3a' },
        '*:focus-visible': { outline: '3px solid rgba(22,118,83,.35)', outlineOffset: 2 },
      },
    },
    MuiButton: {
      styleOverrides: {
        root: { minHeight: 42, borderRadius: 9, paddingInline: 16, boxShadow: 'none' },
        contained: { backgroundImage: 'none', boxShadow: 'none', '&:hover': { boxShadow: '0 3px 10px rgba(22,118,83,.16)' } },
        outlined: { borderColor: '#d7e0e3' },
      },
    },
    MuiIconButton: { styleOverrides: { root: { borderRadius: 9 } } },
    MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' }, elevation1: { boxShadow: '0 2px 10px rgba(24,45,57,.045)' } } },
    MuiCard: {
      styleOverrides: {
        root: { borderRadius: 13, border: '1px solid #e5eaed', boxShadow: '0 2px 10px rgba(24,45,57,.04)' },
      },
    },
    MuiCardContent: { styleOverrides: { root: { '&:last-child': { paddingBottom: 20 } } } },
    MuiTextField: { styleOverrides: { root: { '& .MuiOutlinedInput-root': { borderRadius: 9, backgroundColor: '#ffffff' } } } },
    MuiFormControl: { styleOverrides: { root: { '& .MuiOutlinedInput-root': { borderRadius: 9, backgroundColor: '#ffffff' } } } },
    MuiAppBar: { styleOverrides: { root: { backgroundColor: 'rgba(255,255,255,.94)', color: '#172b3a', backgroundImage: 'none' } } },
    MuiTableHead: { styleOverrides: { root: { backgroundColor: '#f7f9fa' } } },
    MuiTableCell: { styleOverrides: { head: { color: '#647482', fontWeight: 650, whiteSpace: 'nowrap' }, root: { borderColor: '#edf0f2' } } },
    MuiDialog: { styleOverrides: { paper: { borderRadius: 14 } } },
    MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
  },
});

export default theme;
