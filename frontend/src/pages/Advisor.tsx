import React from 'react';
import {
  Box,
  Container,
  Grid,
  Typography,
  Paper,
  Card,
  CardContent,
  Stack,
  Alert,
  Divider,
  useTheme,
} from '@mui/material';
import {
  Lightbulb as LightbulbIcon,
  TrendingUp as TrendingUpIcon,
  AttachMoney as AttachMoneyIcon,
  Info as InfoIcon,
} from '@mui/icons-material';
import AdvisorChat from '../components/dashboard/AdvisorChat';

const Advisor: React.FC = () => {
  const theme = useTheme();

  const tips = [
    {
      title: 'Smart Budgeting',
      description: 'Ask how your recorded spending compares with budgets set for this month.',
      icon: AttachMoneyIcon,
    },
    {
      title: 'Expense Optimization',
      description: 'Review this month’s largest recorded expense category and areas to examine.',
      icon: TrendingUpIcon,
    },
    {
      title: 'Financial Insights',
      description: 'Get rule-based summaries of this month’s recorded income, expenses, budgets, and health score.',
      icon: LightbulbIcon,
    },
  ];

  return (
    <Container maxWidth="lg" sx={{ py: { xs: 2, sm: 3, md: 4 }, px: { xs: 1.5, sm: 3 }, maxWidth: { xs: '100%', sm: 'lg' } }}>
      {/* Header */}
      <Box sx={{ mb: 4 }}>
        <Typography variant="h4" sx={{ fontWeight: 600, mb: 1, fontSize: { xs: '1.75rem', sm: '2.125rem' } }}>
          Financial Advisor
        </Typography>
        <Typography variant="body1" color="text.secondary">
          Get personalized financial guidance from rule-based analysis of your recorded spending and budgets.
        </Typography>
      </Box>

      {/* Disclaimer */}
      <Alert severity="info" sx={{ mb: 3 }} icon={<InfoIcon />}>
        <Typography variant="body2">
          <strong>Important Disclaimer:</strong> This system provides educational financial guidance and does not replace professional financial advice.
          All recommendations are based on rule-based analysis of your financial data.
          Consult a qualified financial advisor before making major financial decisions.
        </Typography>
      </Alert>

      <Grid container spacing={{ xs: 1.5, sm: 2.5 }} sx={{ minWidth: 0 }}>
        {/* Chat Section */}
        <Grid item xs={12} lg={8} sx={{ minWidth: 0 }}>
          <AdvisorChat />
        </Grid>

        {/* Tips Section */}
        <Grid item xs={12} lg={4} sx={{ minWidth: 0 }}>
          <Stack spacing={2}>
            <Paper elevation={0} sx={{ p: 2, backgroundColor: 'background.default' }}>
              <Typography variant="h6" sx={{ fontWeight: 600, mb: 2 }}>
                Tips for Better Questions
              </Typography>
              <Stack spacing={1.5} divider={<Divider />}>
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 0.5 }}>
                    Be Specific
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    "How much do I spend on food?" works better than "Tell me about spending"
                  </Typography>
                </Box>
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 0.5 }}>
                    Ask for Advice
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Ask for recommendations: "Should I reduce food spending?" or "How can I save more?"
                  </Typography>
                </Box>
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 0.5 }}>
                    Compare Patterns
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Ask comparisons: "What's my income vs expenses?" or "Compare my top categories"
                  </Typography>
                </Box>
              </Stack>
            </Paper>

            {/* Feature Cards */}
            <Stack spacing={1.5}>
              {tips.map((tip, idx) => {
                const Icon = tip.icon;
                return (
                  <Card key={idx} elevation={1}>
                    <CardContent sx={{ pb: 2, '&:last-child': { pb: 2 } }}>
                      <Stack direction="row" spacing={1.5}>
                        <Icon
                          sx={{
                            color: theme.palette.primary.main,
                            fontSize: 28,
                            flexShrink: 0,
                            mt: 0.5,
                          }}
                        />
                        <Box flex={1}>
                          <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                            {tip.title}
                          </Typography>
                          <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: 'block' }}>
                            {tip.description}
                          </Typography>
                        </Box>
                      </Stack>
                    </CardContent>
                  </Card>
                );
              })}
            </Stack>

            {/* Example Questions */}
            <Paper elevation={0} sx={{ p: 2, backgroundColor: 'background.default' }}>
              <Typography variant="h6" sx={{ fontWeight: 600, mb: 1.5 }}>
                Example Questions
              </Typography>
              <Stack spacing={1}>
                {[
                  'How much did I spend this month?',
                  'What is my total income this month?',
                  'Which category has the highest expenses?',
                  'Am I over my budget?',
                  'How much did I save this month?',
                  'What is my Financial Health Score?',
                ].map((q, idx) => (
                  <Typography
                    key={idx}
                    variant="body2"
                    sx={{
                      p: 1,
                      backgroundColor: theme.palette.mode === 'dark' ? '#333' : '#f5f5f5',
                      borderRadius: 1,
                    }}
                  >
                    • {q}
                  </Typography>
                ))}
              </Stack>
            </Paper>
          </Stack>
        </Grid>
      </Grid>
    </Container>
  );
};

export default Advisor;
