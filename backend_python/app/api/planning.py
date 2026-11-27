"""
Financial Planning and Alerts API Endpoints
"""
from fastapi import APIRouter, Depends, Query, HTTPException
from app.utils.auth import get_current_user
from app.services.financial_planning_service import (
    debt_repayment_planner,
    savings_goal_planner,
    financial_health_analyzer
)
from app.services.alerts_service import alerts_manager
from app.services.expense_analysis import canonical_expense_analyzer
from app.services.finance_service import (
    format_currency_text,
    get_user_incomes,
    get_user_expenses,
    get_user_budgets,
    get_user_debts,
)
from typing import Optional
from datetime import datetime
import math

router = APIRouter()


def _validate_finite_number(value, label: str):
    if isinstance(value, bool):
        raise HTTPException(status_code=422, detail=f"{label} must be a finite number")
    try:
        valid = math.isfinite(float(value))
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid:
        raise HTTPException(status_code=422, detail=f"{label} must be a finite number")

# ==================== DEBT REPAYMENT PLANNING ====================

@router.post("/planning/debt-repayment")
async def calculate_debt_repayment(
    request: dict,
    user=Depends(get_current_user)
):
    """
    Calculate optimal debt repayment strategy.
    
    Request body:
    {
        "monthly_payment": 1000,
        "strategy": "avalanche" | "snowball" | "interest_minimization" | "timeline",
        "target_months": 24 (optional, for timeline strategy)
    }
    """
    try:
        monthly_payment = request.get('monthly_payment', 0)
        strategy = request.get('strategy', 'avalanche')
        target_months = request.get('target_months')
        _validate_finite_number(monthly_payment, "monthly_payment")
        
        # Get user's debts
        debts = await get_user_debts(user)
        
        if not debts:
            return {
                'status': 'success',
                'message': 'No debts found',
                'debts': []
            }
        
        # Calculate payoff plan
        plan = debt_repayment_planner.calculate_payoff_plan(
            debts,
            monthly_payment,
            strategy,
            target_months
        )

        if plan.get('error') or plan.get('status') in {'warning', 'impossible'}:
            message = plan.get('message') or plan.get('error') or 'Debt repayment plan cannot be calculated with the supplied values.'
            raise HTTPException(
                status_code=422,
                detail={'code': 'invalid_debt_plan', 'message': message},
            )
        
        return {
            'status': 'success',
            'data': plan,
            'disclaimer': 'This is educational guidance. Consult a financial advisor for debt management.'
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Unable to calculate debt repayment plan") from None


@router.get("/planning/debt-repayment/strategies")
async def get_debt_strategies(user=Depends(get_current_user)):
    """Get available debt repayment strategies with explanations."""
    from app.services.financial_planning_service import DebtRepaymentPlanner
    
    strategies = {}
    for name, description in DebtRepaymentPlanner.STRATEGIES.items():
        strategies[name] = description
    
    return {
        'strategies': strategies,
        'recommended': 'avalanche',
        'note': 'Avalanche saves most interest. Snowball provides psychological wins.'
    }


# ==================== SAVINGS GOALS PLANNING ====================

@router.post("/planning/savings-goal")
async def calculate_savings_goal(
    request: dict,
    user=Depends(get_current_user)
):
    """
    Calculate savings plan for a financial goal.
    
    Request body:
    {
        "goal_amount": 10000,
        "current_savings": 2000,
        "monthly_contribution": 500,
        "target_months": 16 (optional)
    }
    """
    try:
        goal_amount = request.get('goal_amount', 0)
        current_savings = request.get('current_savings', 0)
        monthly_contribution = request.get('monthly_contribution', 0)
        target_months = request.get('target_months')
        _validate_finite_number(goal_amount, "goal_amount")
        _validate_finite_number(current_savings, "current_savings")
        _validate_finite_number(monthly_contribution, "monthly_contribution")
        
        plan = savings_goal_planner.calculate_goal_plan(
            goal_amount,
            current_savings,
            monthly_contribution,
            target_months
        )

        if plan.get('status') in {'error', 'impossible'}:
            raise HTTPException(
                status_code=422,
                detail={
                    'code': 'invalid_savings_goal',
                    'message': plan.get('message') or 'Savings goal cannot be reached with the supplied values.',
                },
            )
        
        return {
            'status': 'success',
            'data': plan
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Unable to calculate savings goal") from None


@router.post("/planning/compound-savings")
async def calculate_compound_savings(
    request: dict,
    user=Depends(get_current_user)
):
    """
    Calculate compound savings with interest.
    
    Request body:
    {
        "monthly_contribution": 500,
        "months": 60,
        "annual_interest_rate": 2.5
    }
    """
    try:
        monthly_contribution = request.get('monthly_contribution', 0)
        months = request.get('months', 12)
        annual_rate = request.get('annual_interest_rate', 0)
        _validate_finite_number(monthly_contribution, "monthly_contribution")
        _validate_finite_number(annual_rate, "annual_interest_rate")
        if isinstance(months, bool) or not isinstance(months, int) or not 1 <= months <= 600:
            raise HTTPException(status_code=422, detail="months must be an integer from 1 to 600")
        if monthly_contribution <= 0:
            raise ValueError("Monthly contribution must be positive")
        
        calculation = savings_goal_planner.calculate_compound_savings(
            monthly_contribution,
            months,
            annual_rate
        )
        
        return {
            'status': 'success',
            'data': calculation
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Unable to calculate compound savings") from None


# ==================== FINANCIAL HEALTH ANALYSIS ====================

@router.get("/planning/financial-health")
async def analyze_financial_health(user=Depends(get_current_user)):
    """Get comprehensive financial health analysis and score."""
    try:
        # Fetch all financial data
        incomes = await get_user_incomes(user)
        expenses = await get_user_expenses(user)
        debts = await get_user_debts(user)
        period = datetime.now().strftime('%Y-%m')
        incomes = [inc for inc in incomes if str(inc.get('date', ''))[:7] == period]
        expenses = [exp for exp in expenses if str(exp.get('date', ''))[:7] == period]
        total_income = sum(inc.get('amount', 0) for inc in incomes)
        total_expenses = sum(exp.get('amount', 0) for exp in expenses)
        total_debt = sum(debt.get('amount', 0) for debt in debts if not debt.get('is_paid_off', False))
        monthly_debt_payments = sum(
            debt.get('monthly_payment', 0) or debt.get('minimum_payment', 0) or 0
            for debt in debts if not debt.get('is_paid_off', False)
        )
        
        financial_data = {
            'totalIncome': total_income,
            'totalExpenses': total_expenses,
            'totalDebt': total_debt,
            'monthlyDebtPayments': monthly_debt_payments,
            'savings': None,  # No current-cash-balance field exists in the data model.
            'period': period,
        }
        
        analysis = financial_health_analyzer.analyze_financial_health(financial_data)
        canonical = await canonical_expense_analyzer.analyze_monthly_expenses(user, period)
        canonical_score = canonical["financial_health_score"]
        # Keep the richer planning response, but expose the same monthly score
        # as the canonical finance health endpoints.
        analysis["score"] = canonical_score["total_score"]
        analysis["status"] = canonical_score["health_status"]
        analysis["score_components"] = canonical_score["components"]
        analysis["grade"] = canonical_score["grade"]
        analysis["period"] = period
        analysis["message"] = f"Canonical financial health score for {period}."
        analysis["score_basis"] = "canonical_monthly_financial_health"
        analysis["score_is_partial"] = False
        analysis["unavailable_metrics"] = []
        analysis.setdefault("metrics", {})
        analysis.setdefault("recommendations", [])
        
        return {
            'status': 'success',
            'data': analysis,
            'disclaimer': 'This analysis is based on entered financial data. Consult professionals for major decisions.'
        }
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to analyze financial health") from None


@router.get("/planning/financial-health/benchmarks")
async def get_health_benchmarks(user=Depends(get_current_user)):
    """Get financial health benchmarks."""
    from app.services.financial_planning_service import FinancialHealthAnalyzer
    
    analyzer = FinancialHealthAnalyzer()
    benchmarks = analyzer.HEALTH_BENCHMARKS
    
    return {
        'benchmarks': {
            'savings_rate': f"{benchmarks['savings_rate']*100:.0f}% of income",
            'debt_to_income': f"{benchmarks['debt_to_income']*100:.0f}% of income",
            'emergency_fund': f"{benchmarks['emergency_fund_months']} months of expenses",
            'housing_ratio': f"{benchmarks['housing_ratio']*100:.0f}% of income",
            'debt_free_target': f"{benchmarks['debt_free_years']} years"
        },
        'description': 'Application-defined illustrative financial planning thresholds; these are not authoritative or professional benchmarks.'
    }


# ==================== ALERTS & NOTIFICATIONS ====================

@router.get("/alerts")
async def get_alerts(user=Depends(get_current_user)):
    """Get all active financial alerts."""
    try:
        # Fetch financial data
        incomes = await get_user_incomes(user)
        expenses = await get_user_expenses(user)
        budgets = await get_user_budgets(user)
        period = datetime.now().strftime('%Y-%m')
        incomes = [item for item in incomes if str(item.get('date', ''))[:7] == period]
        expenses = [item for item in expenses if str(item.get('date', ''))[:7] == period]
        budgets = [item for item in budgets if item.get('month') == period]
        
        total_income = sum(inc.get('amount', 0) for inc in incomes)
        total_expenses = sum(exp.get('amount', 0) for exp in expenses)
        
        # Build category breakdown
        category_breakdown = {}
        for expense in expenses:
            category = expense.get('category', 'Other')
            amount = expense.get('amount', 0)
            category_breakdown[category] = category_breakdown.get(category, 0) + amount
        
        financial_data = {
            'totalIncome': total_income,
            'totalExpenses': total_expenses,
            'categoryBreakdown': category_breakdown
        }
        
        budget_data = {
            'budgets': budgets
        }
        
        # Generate alerts
        alerts = alerts_manager.generate_alerts(
            str(user.get('_id') or user.get('email')),
            financial_data,
            budget_data
        )
        
        # Prioritize and summarize
        # Format response copies so process-local history keeps its original
        # dollar-denominated messages and numeric alert data stays unchanged.
        prioritized = [
            {
                **alert,
                "title": format_currency_text(alert.get("title", ""), user.get("currency")),
                "message": format_currency_text(alert.get("message", ""), user.get("currency")),
            }
            for alert in alerts_manager.prioritize_alerts(alerts)
        ]
        summary = alerts_manager.get_alert_summary(prioritized)
        
        return {
            'status': 'success',
            'alerts': summary
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to generate alerts") from None


@router.post("/alerts/dismiss/{alert_id}")
async def dismiss_alert(
    alert_id: str,
    user=Depends(get_current_user)
):
    """Dismiss a specific alert."""
    try:
        owner_id = str(user.get('_id') or user.get('email'))
        if not alerts_manager.dismiss_alert(alert_id, owner_id):
            raise HTTPException(status_code=404, detail="Alert not found")
        return {
            'status': 'success',
            'message': f'Alert {alert_id} dismissed'
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to dismiss alert") from None


@router.get("/alerts/summary")
async def get_alerts_summary(user=Depends(get_current_user)):
    """Get alert summary without fetching all alerts."""
    try:
        active_alerts = alerts_manager.get_active_alerts(str(user.get('_id') or user.get('email')))
        
        summary = {
            'total': len(active_alerts),
            'critical': len([a for a in active_alerts if a['severity'] == 'critical']),
            'warning': len([a for a in active_alerts if a['severity'] == 'warning']),
            'info': len([a for a in active_alerts if a['severity'] == 'info']),
            'last_updated': datetime.now().isoformat()
        }
        
        return {
            'status': 'success',
            'summary': summary
        }
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to retrieve alert summary") from None


# ==================== FINANCIAL RECOMMENDATIONS ====================

@router.get("/planning/recommendations")
async def get_planning_recommendations(user=Depends(get_current_user)):
    """Get monthly rule-based financial recommendations."""
    try:
        # Get financial health first
        incomes = await get_user_incomes(user)
        expenses = await get_user_expenses(user)
        budgets = await get_user_budgets(user)
        debts = await get_user_debts(user)
        
        period = datetime.now().strftime('%Y-%m')
        incomes = [inc for inc in incomes if str(inc.get('date', ''))[:7] == period]
        expenses = [exp for exp in expenses if str(exp.get('date', ''))[:7] == period]
        total_income = sum(inc.get('amount', 0) for inc in incomes)
        total_expenses = sum(exp.get('amount', 0) for exp in expenses)
        total_debt = sum(debt.get('amount', 0) for debt in debts if not debt.get('is_paid_off', False))
        
        financial_data = {
            'totalIncome': total_income,
            'totalExpenses': total_expenses,
            'totalDebt': total_debt,
            'monthlyDebtPayments': sum(
                debt.get('monthly_payment', 0) or debt.get('minimum_payment', 0) or 0
                for debt in debts if not debt.get('is_paid_off', False)
            ),
            'savings': None,
            'period': period,
        }
        
        health = financial_health_analyzer.analyze_financial_health(financial_data)
        canonical_analysis = await canonical_expense_analyzer.analyze_monthly_expenses(user, period)
        canonical_score = canonical_analysis["financial_health_score"]
        recommendations = health.get('recommendations', [])
        
        return {
            'status': 'success',
            'recommendations': recommendations,
            'period': period,
            'health_score': canonical_score["total_score"],
            'health_status': canonical_score["health_status"],
            'health_score_components': canonical_score["components"],
            'health_score_period': period,
            'health_score_basis': 'canonical_monthly_financial_health',
            'health_score_is_partial': False,
            'unavailable_health_metrics': [],
            'disclaimer': 'This system provides educational financial guidance and does not replace professional financial advice.'
        }
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to generate financial recommendations") from None


# ==================== TRANSPARENCY & DISCLAIMER ====================

@router.get("/transparency")
async def get_transparency_info(user=Depends(get_current_user)):
    """Get system transparency information and disclaimers."""
    return {
        'system': 'Rule-Based Personal Finance Advisor Agent',
        'disclaimer': (
            'This system provides educational financial guidance and does not replace professional financial advice. '
            'All recommendations are generated through rule-based analysis of your financial data. '
            'Consult a qualified financial advisor or professional before making major financial decisions, '
            'especially regarding debt, investments, or long-term planning.'
        ),
        'data_handling': {
            'privacy': 'Financial records are stored locally in JSON files and protected by the application’s authentication and access controls. They are not encrypted at rest by this application.',
            'retention': 'Data is retained for analysis and historical tracking.',
            'sharing': 'Your data is never shared with third parties without consent.'
        },
        'limitations': {
            'no_investment_advice': 'We do not provide investment or trading recommendations.',
            'no_guarantees': 'We cannot guarantee financial outcomes or predictions.',
            'educational_only': 'This system is for educational purposes only.',
            'not_licensed': 'This system is not a licensed financial advisor or service.'
        },
        'confidence_scores': {
            '0.9-1.0': 'High confidence',
            '0.7-0.9': 'Medium confidence',
            '0.5-0.7': 'Lower confidence',
            '<0.5': 'Low confidence - verify before acting'
        }
    }
