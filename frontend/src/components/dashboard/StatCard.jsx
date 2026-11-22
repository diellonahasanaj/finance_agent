import { useEffect, useState } from "react";
import API from "../../services/api";
import { monthlySummaryErrorMessage, toMonthlySummaryView } from "../../utils/monthlySummary.js";

function StatCard({ month }) {
	const [summary, setSummary] = useState(null);
	const [loading, setLoading] = useState(true);
	const [error, setError] = useState("");

	useEffect(() => {
		let active = true;
		const fetchSummary = async () => {
			setLoading(true);
			setError("");
			setSummary(null);
			try {
				const response = await API.get("/analysis/monthly-summary", { params: { month } });
				if (active) setSummary(toMonthlySummaryView(response.data));
			} catch (requestError) {
				if (active) setError(monthlySummaryErrorMessage(requestError));
			} finally {
				if (active) setLoading(false);
			}
		};

		fetchSummary();
		return () => {
			active = false;
		};
	}, [month]);

	const formatCurrency = (value) =>
		value === null
			? "Unavailable"
			: new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);

	if (loading) return <div>Loading...</div>;
	if (error) return <div role="alert">Failed to load summary for {month}: {error}</div>;
	if (!summary) return <div role="alert">Monthly summary is unavailable.</div>;

	return (
		<div style={{ background: "#f3f4f6", padding: 20, borderRadius: 12, margin: 10 }}>
			<h4>Summary for {month}</h4>
			{!summary.hasActivity && <p>No income or expenses recorded for this month.</p>}
			<div>Monthly income: {formatCurrency(summary.totalIncome)}</div>
			<div>Monthly expenses: {formatCurrency(summary.totalExpenses)}</div>
			<div>Savings rate: {summary.savingsRate === null ? "Unavailable" : `${summary.savingsRate.toFixed(1)}%`}</div>
			<div>Budget alerts: {summary.budgetAlertCount === null ? "Unavailable" : summary.budgetAlertCount}</div>
		</div>
	);
}

export default StatCard;
