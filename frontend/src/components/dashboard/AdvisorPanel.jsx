import { useEffect, useState } from "react";
import API from "../../services/api";
import { formatCurrencyText } from "../../utils/currency";
import { Lightbulb as LightbulbIcon } from '@mui/icons-material';
import { Card, CardContent, Typography, Box, CircularProgress, Alert, Stack } from '@mui/material';

function AdvisorPanel() {
  const [advice, setAdvice] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [recommendations, setRecommendations] = useState([]);
  const [period, setPeriod] = useState("");

  useEffect(() => {
    fetchAdvice();
  }, []);

  const fetchAdvice = async () => {
    setLoading(true);
    setError("");
    try {
      // Get financial recommendations from the planning endpoint
      const response = await API.get("/planning/recommendations");
      
      if (response.data && response.data.recommendations) {
        setPeriod(response.data.period || "");
        setRecommendations(response.data.recommendations.slice(0, 3)); // Show top 3
        
        if (response.data.recommendations.length > 0) {
          const topRec = response.data.recommendations[0];
          setAdvice(topRec.description || topRec.title);
        } else {
          setAdvice("Keep tracking your expenses to receive personalized recommendations.");
        }
      } else {
        setAdvice("Add financial data to receive personalized recommendations.");
      }
    } catch (error) {
      console.error("Error fetching advice:", error);
      setError("Unable to load recommendations at this time.");
      setAdvice("Check back later for financial insights.");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <Card sx={{ mt: 2 }}>
        <CardContent sx={{ display: 'flex', justifyContent: 'center', minHeight: 120 }}>
          <CircularProgress size={30} />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card sx={{ mt: 2, borderColor: 'divider' }}>
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
          <LightbulbIcon sx={{ color: 'primary.main', fontSize: 25 }} />
          <Typography variant="h6" sx={{ color: 'text.primary', fontWeight: 650 }}>
            Financial Guidance
          </Typography>
        </Box>
        
        {error && (
          <Alert severity="warning" sx={{ mb: 1 }}>
            {error}
          </Alert>
        )}

        <Typography variant="body2" sx={{ color: 'text.primary', mb: 2 }}>
          {formatCurrencyText(advice)}
        </Typography>
        {period && <Typography variant="caption" color="text.secondary">Based on records for {period}</Typography>}

        {recommendations.length > 0 && (
          <Stack spacing={1} sx={{ mt: 2 }}>
            <Typography variant="caption" color="text.secondary">
              Other Recommendations:
            </Typography>
            {recommendations.slice(1).map((rec, idx) => (
              <Typography
                key={idx}
                variant="body2"
                sx={{
                  color: 'text.secondary',
                  fontSize: '0.875rem',
                  display: 'flex',
                  alignItems: 'flex-start',
                }}
              >
                <span style={{ marginRight: 8 }}>•</span>
                {rec.title}
              </Typography>
            ))}
          </Stack>
        )}

        <Typography variant="caption" sx={{ mt: 2, display: 'block', color: '#fff', opacity: 0.7 }}>
          Visit the Financial Advisor page for personalized guidance.
        </Typography>
      </CardContent>
    </Card>
  );
}

export default AdvisorPanel;

