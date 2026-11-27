"""
Comprehensive financial planning service.
Handles debt repayment planning, savings goals, and financial planning recommendations.
"""
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import math
import calendar


def _add_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


class DebtRepaymentPlanner:
    """Plans debt repayment strategies."""
    
    STRATEGIES = {
        'avalanche': 'Pay off highest interest rate first (mathematical advantage)',
        'snowball': 'Pay off smallest balance first (psychological wins)',
        'interest_minimization': 'Focus on minimizing total interest paid',
        'timeline': 'Pay off by specific target date'
    }
    
    def calculate_payoff_plan(
        self,
        debts: List[Dict],
        monthly_surplus: float,
        strategy: str = 'avalanche',
        target_months: Optional[int] = None
    ) -> Dict:
        """
        Calculate debt payoff plan.
        
        Args:
            debts: List of debt dictionaries with amount, interest_rate, minimum_payment
            monthly_surplus: Monthly amount available for debt repayment
            strategy: 'avalanche', 'snowball', 'interest_minimization', or 'timeline'
            target_months: For timeline strategy, target payoff in months
            
        Returns:
            Dict with payoff plan and analysis
        """
        if (not isinstance(debts, list) or not debts or
                isinstance(monthly_surplus, bool) or not isinstance(monthly_surplus, (int, float)) or
                not math.isfinite(monthly_surplus) or monthly_surplus <= 0):
            return {'error': 'Invalid input', 'plan': []}
        
        # Prepare debt data
        working_debts = []
        for index, debt in enumerate(debts):
            if not isinstance(debt, dict) or any(
                isinstance(debt.get(field), bool)
                for field in ('amount', 'interest_rate', 'minimum_payment', 'monthly_payment')
            ):
                return {'error': 'Invalid debt input', 'plan': []}
            try:
                amount = float(debt.get('amount', 0))
                annual_rate = float(debt.get('interest_rate') or 0)
                # monthly_payment is a user budget value, not a lender minimum.
                provided_minimum = debt.get('minimum_payment')
                minimum = float(provided_minimum or 0)
            except (TypeError, ValueError, AttributeError):
                return {'error': 'Invalid debt input', 'plan': []}
            if not all(math.isfinite(value) for value in (amount, annual_rate, minimum)):
                return {'error': 'Invalid debt input', 'plan': []}
            if amount < 0 or annual_rate < 0 or minimum < 0:
                return {'error': 'Debt amounts, rates, and payments cannot be negative', 'plan': []}
            if amount == 0:
                continue
            if minimum == 0:
                minimum = min(amount, amount * 0.02)
                minimum_source = 'estimated_2_percent_of_initial_balance'
            else:
                minimum_source = 'user_provided_minimum_payment'
            working_debts.append({
                'id': debt.get('_id', str(index)),
                'amount': amount,
                'interest_rate': annual_rate / 100 / 12,
                'min_payment': min(minimum, amount),
                'minimum_payment_source': minimum_source,
                'minimum_payment_estimated': minimum_source != 'user_provided_minimum_payment',
                'name': debt.get('creditor') or f"Debt {index + 1}",
            })
        
        if not working_debts:
            if all(
                isinstance(debt, dict) and isinstance(debt.get('amount', 0), (int, float)) and debt.get('amount', 0) == 0
                for debt in debts
            ):
                return {'status': 'success', 'payoff_months': 0, 'payoff_date': datetime.now().strftime('%Y-%m'),
                        'total_interest': 0, 'monthly_payment': 0, 'schedule': [],
                        'summary': {'debts': [], 'total_debt': 0, 'months_to_payoff': 0, 'total_interest_paid': 0}}
            return {'error': 'No valid debts to plan', 'plan': []}
        
        # Calculate required minimum payments
        total_min_payments = sum(d['min_payment'] for d in working_debts)
        if monthly_surplus < total_min_payments:
            return {
                'status': 'warning',
                'message': f'Monthly payment (${monthly_surplus:.2f}) is less than minimum debt payments (${total_min_payments:.2f})',
                'recommendation': 'Consider increasing income or reducing expenses to allocate more to debt',
                'total_debt': sum(d['amount'] for d in working_debts),
                'minimum_payments': total_min_payments,
                'surplus': monthly_surplus - total_min_payments,
                'minimum_payment_assumptions': self._minimum_payment_assumptions(working_debts),
            }
        
        # Generate payoff plan based on strategy
        if strategy == 'avalanche':
            plan = self._avalanche_strategy(working_debts, monthly_surplus)
        elif strategy == 'snowball':
            plan = self._snowball_strategy(working_debts, monthly_surplus)
        elif strategy == 'interest_minimization':
            plan = self._interest_minimization_strategy(working_debts, monthly_surplus)
        elif strategy == 'timeline':
            if not isinstance(target_months, int) or isinstance(target_months, bool) or target_months <= 0:
                return {'error': 'Target months must be a positive integer', 'plan': []}
            plan = self._timeline_strategy(working_debts, monthly_surplus, target_months)
        else:
            plan = self._avalanche_strategy(working_debts, monthly_surplus)
        
        return plan

    @staticmethod
    def _minimum_payment_assumptions(debts: List[Dict]) -> Dict:
        return {
            'fallback_rate': 0.02,
            'fallback_method': '2% of initial debt balance, held fixed for the modeled plan when no minimum_payment is recorded',
            'debts': [
                {
                    'debt': debt['name'],
                    'minimum_payment': debt['min_payment'],
                    'source': debt['minimum_payment_source'],
                    'estimated': debt['minimum_payment_estimated'],
                }
                for debt in debts
            ],
        }
    
    def _avalanche_strategy(self, debts: List[Dict], extra_payment: float) -> Dict:
        """Highest interest rate first."""
        return self._calculate_payoff(debts, extra_payment, 'avalanche', 'avalanche')
    
    def _snowball_strategy(self, debts: List[Dict], extra_payment: float) -> Dict:
        """Smallest balance first."""
        return self._calculate_payoff(debts, extra_payment, 'snowball', 'snowball')
    
    def _interest_minimization_strategy(self, debts: List[Dict], extra_payment: float) -> Dict:
        """Minimize total interest paid."""
        return self._calculate_payoff(debts, extra_payment, 'interest_minimization', 'avalanche')
    
    def _timeline_strategy(
        self,
        debts: List[Dict],
        monthly_payment: float,
        target_months: int
    ) -> Dict:
        """Achieve payoff within specific timeline."""
        plan = self._calculate_payoff(debts, monthly_payment, f'timeline_{target_months}m', 'avalanche')
        if plan.get('payoff_months') is None or plan.get('payoff_months', 361) > target_months:
            plan['status'] = 'impossible'
            plan['message'] = f"Monthly payment does not pay off the debts within {target_months} months"
            plan['target_months'] = target_months
        return plan
    
    def _calculate_payoff(
        self,
        sorted_debts: List[Dict],
        monthly_payment: float,
        strategy_name: str,
        priority: str = 'avalanche',
    ) -> Dict:
        """Calculate month-by-month payoff schedule."""
        if not math.isfinite(float(monthly_payment)) or monthly_payment <= 0:
            return {'error': 'Monthly payment must be positive', 'plan': []}
        months = 0
        total_interest = 0
        schedule = []
        
        # Create working copy
        debts = [d.copy() for d in sorted_debts]
        initial_debts = [d.copy() for d in debts]
        initial_debt = sum(d['amount'] for d in debts)
        start_date = datetime.now()
        
        while any(d['amount'] > 0.0000001 for d in debts) and months < 360:
            months += 1
            month_data = {
                'month': months,
                'date': _add_months(start_date, months).strftime('%Y-%m'),
                'payments': [],
                'total_payment': 0,
                'total_interest': 0,
                'remaining_balance': 0
            }
            interest_by_debt = {}
            
            # Accrue interest on each opening balance, then cover each minimum.
            for debt in debts:
                if debt['amount'] > 0.0000001:
                    interest = debt['amount'] * debt['interest_rate']
                    interest_by_debt[id(debt)] = interest
                    total_interest += interest
                    month_data['total_interest'] += interest
                    debt['amount'] += interest

            available = float(monthly_payment)
            actual_payments = {id(debt): 0.0 for debt in debts}
            for debt in debts:
                if debt['amount'] <= 0:
                    continue
                payment = min(debt['amount'], debt['min_payment'], available)
                debt['amount'] = max(0.0, debt['amount'] - payment)
                available -= payment
                actual_payments[id(debt)] += payment

            if priority == 'snowball':
                payoff_order = sorted(debts, key=lambda d: (d['amount'], -d['interest_rate']))
            else:
                payoff_order = sorted(debts, key=lambda d: (-d['interest_rate'], d['amount']))
            for debt in payoff_order:
                if available <= 0.0000001:
                    break
                payment = min(debt['amount'], available)
                debt['amount'] = max(0.0, debt['amount'] - payment)
                available -= payment
                actual_payments[id(debt)] += payment

            for debt in debts:
                payment = actual_payments[id(debt)]
                if payment:
                    month_data['payments'].append({
                        'debt': debt['name'],
                        'payment': payment,
                        'interest': interest_by_debt.get(id(debt), 0.0),
                        'remaining': debt['amount'],
                    })
            month_data['total_payment'] = sum(actual_payments.values())
            month_data['remaining_balance'] = sum(d['amount'] for d in debts)
            schedule.append(month_data)

            # Stop safely when the supplied payment cannot reduce the total balance.
            if month_data['total_payment'] <= month_data['total_interest'] + 0.0000001 and month_data['remaining_balance'] > 0:
                return {'status': 'impossible', 'message': 'Monthly payment does not cover accrued interest and minimum payments',
                        'payoff_months': None, 'total_interest': total_interest, 'schedule': schedule[:12],
                        'monthly_payment': monthly_payment, 'minimum_payment_assumptions': self._minimum_payment_assumptions(debts),
                        'summary': {'debts': debts, 'total_debt': initial_debt}}
        
        # Calculate final metrics
        payoff_months = months
        payoff_date = _add_months(start_date, months).strftime('%Y-%m') if months < 360 else None
        
        completed = not any(d['amount'] > 0.0000001 for d in debts)
        return {
            'strategy': strategy_name,
            'status': 'success' if completed else 'impossible',
            'payoff_months': payoff_months if completed else None,
            'payoff_date': payoff_date if completed else None,
            'total_interest': total_interest,
            'monthly_payment': monthly_payment,
            'savings_potential': None,
            'minimum_payment_assumptions': self._minimum_payment_assumptions(initial_debts),
            'schedule': schedule[:12],  # First 12 months
            'summary': {
                'debts': initial_debts,
                'total_debt': initial_debt,
                'months_to_payoff': payoff_months if completed else None,
                'total_interest_paid': total_interest,
                'monthly_payment': monthly_payment
            }
        }


class SavingsGoalPlanner:
    """Plans and tracks savings goals."""
    
    def calculate_goal_plan(
        self,
        goal_amount: float,
        current_savings: float,
        monthly_contribution: float,
        target_months: Optional[int] = None
    ) -> Dict:
        """
        Calculate plan to reach savings goal.
        
        Args:
            goal_amount: Target amount to save
            current_savings: Current amount saved
            monthly_contribution: Monthly amount to contribute
            target_months: Optional target months to reach goal
            
        Returns:
            Dict with savings plan
        """
        values = (goal_amount, current_savings, monthly_contribution)
        if not all(
            not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
            for value in values
        ):
            return {'status': 'error', 'message': 'Goal values must be finite numbers'}
        if goal_amount <= 0 or current_savings < 0 or monthly_contribution < 0:
            return {'status': 'error', 'message': 'Goal must be positive and savings/contribution cannot be negative'}
        if target_months is not None and (not isinstance(target_months, int) or isinstance(target_months, bool) or target_months <= 0):
            return {'status': 'error', 'message': 'Target months must be a positive integer'}
        remaining = max(0, goal_amount - current_savings)
        
        if remaining <= 0:
            return {
                'status': 'achieved',
                'message': 'Goal already achieved!',
                'current': current_savings,
                'goal': goal_amount,
                'progress': 100
            }
        
        if monthly_contribution <= 0 and target_months is None:
            return {
                'status': 'impossible',
                'message': 'Monthly contribution must be positive',
                'required_contribution': 0
            }
        
        required_contribution = remaining / target_months if target_months else None
        months_needed = target_months if target_months is not None else math.ceil(remaining / monthly_contribution)
        
        plan = {
            'goal_amount': goal_amount,
            'current_savings': current_savings,
            'remaining': remaining,
            'monthly_contribution': monthly_contribution,
            'months_to_goal': months_needed,
            'target_date': _add_months(datetime.now(), months_needed).strftime('%Y-%m'),
            'progress_percentage': (current_savings / goal_amount * 100),
            'requested_target_months': target_months,
            'required_monthly_contribution': required_contribution,
            'meets_target': monthly_contribution >= required_contribution if required_contribution is not None else True,
            'milestones': []
        }
        
        # Create quarterly milestones
        for quarter in range(0, months_needed + 1, 3):
            milestone_amount = min(
                current_savings + (monthly_contribution * quarter),
                goal_amount
            )
            plan['milestones'].append({
                'month': quarter,
                'date': _add_months(datetime.now(), quarter).strftime('%Y-%m'),
                'target_amount': milestone_amount,
                'progress': milestone_amount / goal_amount * 100
            })
        if months_needed % 3:
            plan['milestones'].append({
                'month': months_needed,
                'date': _add_months(datetime.now(), months_needed).strftime('%Y-%m'),
                'target_amount': min(current_savings + monthly_contribution * months_needed, goal_amount),
                'progress': min((current_savings + monthly_contribution * months_needed) / goal_amount * 100, 100),
            })
        
        return plan
    
    def calculate_compound_savings(
        self,
        monthly_contribution: float,
        months: int,
        annual_interest_rate: float = 0.0
    ) -> Dict:
        """Calculate savings with compound interest."""
        total = 0
        monthly_rate = annual_interest_rate / 100 / 12
        
        contributions = []
        for month in range(1, months + 1):
            total = total * (1 + monthly_rate) + monthly_contribution
            contributions.append({
                'month': month,
                'amount': total,
                'date': (datetime.now() + timedelta(days=30*month)).strftime('%Y-%m')
            })
        
        total_contributed = monthly_contribution * months
        interest_earned = total - total_contributed
        
        return {
            'total_savings': total,
            'total_contributed': total_contributed,
            'interest_earned': interest_earned,
            'monthly_contribution': monthly_contribution,
            'annual_rate': annual_interest_rate,
            'timeline': contributions[-12:] if len(contributions) > 12 else contributions  # Last 12 months
        }


class FinancialHealthAnalyzer:
    """Analyzes overall financial health and provides recommendations."""
    
    # Thresholds for financial health
    HEALTH_BENCHMARKS = {
        'savings_rate': 0.20,  # 20% of income
        'debt_to_income': 0.36,  # 36% max
        'emergency_fund_months': 3,  # Months of expenses
        'housing_ratio': 0.30,  # 30% of income
        'debt_free_years': 10  # Target years to be debt-free
    }
    
    def analyze_financial_health(self, financial_data: Dict) -> Dict:
        """
        Comprehensive financial health analysis.
        
        Args:
            financial_data: Dict with income, expenses, debts, savings
            
        Returns:
            Dict with health score and recommendations
        """
        total_income = financial_data.get('totalIncome', 0)
        total_expenses = financial_data.get('totalExpenses', 0)
        total_debt = financial_data.get('totalDebt', 0)
        savings = financial_data.get('savings')
        monthly_debt_payments = financial_data.get('monthlyDebtPayments')
        period = financial_data.get('period', 'provided period')
        
        if total_income <= 0:
            return {'status': 'incomplete', 'message': 'Add income to analyze health'}
        
        health_metrics = {
            'savings_rate': (total_income - total_expenses) / total_income,
            'expense_ratio': total_expenses / total_income,
            'debt_to_income': (monthly_debt_payments / total_income) if monthly_debt_payments is not None else None,
            'debt_balance': total_debt,
            'emergency_fund_ratio': (savings / total_expenses) if savings is not None and total_expenses > 0 else None,
            'period': period,
        }
        
        # Calculate health score (0-100)
        score = 100
        recommendations = []
        
        # Savings rate analysis
        if health_metrics['savings_rate'] < self.HEALTH_BENCHMARKS['savings_rate']:
            score -= 25
            shortage = (self.HEALTH_BENCHMARKS['savings_rate'] - health_metrics['savings_rate']) * total_income
            if health_metrics['savings_rate'] >= 0:
                recommendations.append({
                    'category': 'savings',
                    'priority': 'high',
                    'title': 'Increase savings rate',
                    'description': f'The application’s illustrative savings target is 20% of income. Currently {health_metrics["savings_rate"]*100:.1f}%',
                    'action': f'Increase monthly savings by ${shortage:.2f}',
                    'potential_savings': shortage * 12,
                })
        
        # Debt to income analysis
        if health_metrics['debt_to_income'] is not None and health_metrics['debt_to_income'] > self.HEALTH_BENCHMARKS['debt_to_income']:
            score -= 25
            max_monthly_debt_payment = self.HEALTH_BENCHMARKS['debt_to_income'] * total_income
            excess = monthly_debt_payments - max_monthly_debt_payment
            recommendations.append({
                'category': 'debt',
                'priority': 'high',
                'title': 'Reduce monthly debt payments',
                'description': f'The application’s illustrative debt-payment threshold is 36% of income. Currently {health_metrics["debt_to_income"]*100:.1f}%',
                'action': f'Reduce monthly debt payments by ${excess:.2f}',
                'timeline_months': 24
            })
        
        # Emergency fund analysis
        if health_metrics['emergency_fund_ratio'] is not None and health_metrics['emergency_fund_ratio'] < self.HEALTH_BENCHMARKS['emergency_fund_months']:
            score -= 15
            target_emergency = total_expenses * self.HEALTH_BENCHMARKS['emergency_fund_months']
            shortfall = target_emergency - savings
            recommendations.append({
                'category': 'emergency_fund',
                'priority': 'high',
                'title': 'Build emergency fund',
                'description': f'The application’s illustrative emergency-fund target is {self.HEALTH_BENCHMARKS["emergency_fund_months"]} months of expenses',
                'action': f'Save ${shortfall:.2f}',
                'target_amount': target_emergency
            })
        
        # Expense ratio analysis
        if health_metrics['expense_ratio'] > 0.95:
            score -= 10
            recommendations.append({
                'category': 'expenses',
                'priority': 'medium',
                'title': 'Reduce expenses',
                'description': 'Expenses are too close to income',
                'action': 'Reduce discretionary spending by 5-10%',
                'target_ratio': 0.85
            })
        
        # Score interpretation
        unavailable_metrics = [
            name for name, value in (
                ('debt_to_income', health_metrics['debt_to_income']),
                ('emergency_fund_ratio', health_metrics['emergency_fund_ratio']),
            ) if value is None
        ]
        score_is_partial = bool(unavailable_metrics)
        if score_is_partial:
            health_status = 'incomplete'
            health_message = 'Some financial health metrics are unavailable; this score covers only the available data.'
        elif score >= 80:
            health_status = 'excellent'
            health_message = 'Your financial health is excellent!'
        elif score >= 60:
            health_status = 'good'
            health_message = 'Your financial health is good with some areas to improve.'
        elif score >= 40:
            health_status = 'fair'
            health_message = 'Your financial health needs improvement in several areas.'
        else:
            health_status = 'poor'
            health_message = 'Your financial health requires immediate attention.'
        
        return {
            'score': score,
            'status': health_status,
            'message': health_message,
            'metrics': health_metrics,
            'score_is_partial': score_is_partial,
            'unavailable_metrics': unavailable_metrics,
            'recommendations': recommendations,
            'benchmarks': self.HEALTH_BENCHMARKS
        }


# Singleton instances
debt_repayment_planner = DebtRepaymentPlanner()
savings_goal_planner = SavingsGoalPlanner()
financial_health_analyzer = FinancialHealthAnalyzer()
