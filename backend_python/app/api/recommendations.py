"""
    Recommendations API - Endpoints for fetching rule-based recommendations.
"""
from fastapi import APIRouter, Depends, HTTPException
from app.utils.auth import get_current_user
from app.services.recommendation_engine_v2 import financial_recommendation_engine
from app.services.recommendation_history import (
    RECOMMENDATIONS_FILE,
    recommendation_history_path,
    read_recommendation_history,
    save_recommendation_for_user,
)
from app.services.json_store import read_json, write_json
from app.services.expense_classifier import expense_classifier
from typing import List, Dict
from datetime import datetime

router = APIRouter()

# File-based storage paths
EXPENSES_FILE = "expenses.json"
BUDGETS_FILE = "budgets.json"
INCOMES_FILE = "incomes.json"


def load_data(filename):
    """Read data through shared storage; preserve legacy CWD path semantics."""
    path = recommendation_history_path() if filename == RECOMMENDATIONS_FILE else filename
    return read_json(path)


def save_data(filename, data):
    """Write data through the shared atomic JSON store."""
    path = recommendation_history_path() if filename == RECOMMENDATIONS_FILE else filename
    write_json(path, data)


def get_user_data_key(user):
    """Get user data key for file-based storage."""
    return user.get("email", str(user.get("_id", "")))


@router.get("", response_model=Dict)
async def get_recommendations(user=Depends(get_current_user)):
    """
    Get rule-based recommendations for the authenticated user.
    Analyzes spending patterns and generates intelligent suggestions.
    """
    try:
        period = datetime.now().strftime("%Y-%m")
        recommendations = await financial_recommendation_engine.generate_for_user(user, period)
        
        # Get ethical disclaimer
        ethical_disclaimer = financial_recommendation_engine.get_ethical_disclosure()
        
        return {
            'status': 'success',
            'recommendations': recommendations,
            'total_count': len(recommendations),
            'period': period,
            'ethical_disclaimer': ethical_disclaimer,
            'generated_at': datetime.utcnow().isoformat()
        }
    except Exception as e:
        # Avoid returning storage paths, implementation details, or tracebacks.
        raise HTTPException(status_code=500, detail="Unable to generate recommendations") from None


@router.post("/recommendations/save")
async def save_recommendation(
    recommendation: Dict,
    user=Depends(get_current_user)
):
    """
    Save a recommendation for the user.
    Allows tracking of which recommendations have been implemented.
    """
    try:
        recommendation_id, duplicate = save_recommendation_for_user(user, recommendation)
        
        return {
            'status': 'success',
            'message': 'Recommendation already saved' if duplicate else 'Recommendation saved',
            'recommendation_id': recommendation_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Unable to save recommendation") from None


@router.get("/recommendations/history")
async def get_recommendations_history(user=Depends(get_current_user)):
    """
    Get historical recommendations for the user.
    """
    try:
        user_key = get_user_data_key(user)
        recommendations_data = read_recommendation_history()
        
        user_recommendations = recommendations_data.get(user_key, [])
        
        return {
            'status': 'success',
            'recommendations': user_recommendations,
            'total_count': len(user_recommendations)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Unable to fetch recommendation history") from None


@router.get("/categories")
async def get_expense_categories(user=Depends(get_current_user)):
    """
    Get all available expense categories for classification.
    """
    try:
        categories = expense_classifier.get_all_categories()
        
        return {
            'status': 'success',
            'categories': categories,
            'total_count': len(categories)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching categories: {str(e)}")


@router.post("/classify-expense")
async def classify_expense(
    body: dict,
    user=Depends(get_current_user)
):
    """
    Classify an expense into a category using rule-based logic.
    
    Returns:
        {
            'classified_category': str,
            'confidence': float (0-1),
            'suggestions': List[str]
        }
    """
    try:
        title = body.get("title", body.get("description", ""))
        description = body.get("description", "")
        # Get classification
        classified_category, confidence = expense_classifier.classify_expense(title, description)
        
        # Get all categories as suggestions
        all_categories = expense_classifier.get_all_categories()
        
        return {
            'status': 'success',
            'classified_category': classified_category,
            'confidence': confidence,
            'suggestions': all_categories,
            'explanation': (
                f'Based on keywords in "{title}", this expense is classified as {classified_category} '
                f'with {confidence*100:.0f}% confidence.'
            )
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error classifying expense: {str(e)}")


@router.get("/how-it-works")
async def get_how_it_works(user=Depends(get_current_user)):
    """
    Get explanation of how the recommendation engine works.
    Transparency layer for users.
    """
    return {
        'status': 'success',
        'how_it_works': {
                    'title': 'How the Rule-Based Advisor Works',
            'sections': [
                {
                    'title': '1. Expense Tracking',
                    'description': (
                        'The system tracks your expenses by category (Food, Transportation, '
                        'Housing, Entertainment, etc.). Each expense is automatically classified '
                        'using keyword matching and rule-based logic.'
                    )
                },
                {
                    'title': '2. Budget Analysis',
                    'description': (
                        'Your spending is compared against your monthly budgets. The system alerts '
                        'you when you approach or exceed budget limits (80%, 95%, 100%).'
                    )
                },
                {
                    'title': '3. Financial Health Assessment',
                    'description': (
                        'The system calculates key metrics: savings rate, expense ratio, budget '
                        'compliance. These metrics are used to assess your overall financial health.'
                    )
                },
                {
                    'title': '4. Rule-Based Recommendations',
                    'description': (
                        'Recommendations are generated using clear, transparent rules: '
                        'IF (condition) THEN (recommendation). '
                        'Examples: "IF entertainment > 30% of income, THEN suggest reducing". '
                        'All recommendations include detailed explanations of the reasoning.'
                    )
                },
                {
                    'title': '5. Action Steps',
                    'description': (
                        'Each recommendation comes with specific, actionable steps you can take '
                        'to improve your financial situation.'
                    )
                },
                {
                    'title': '6. Educational Content',
                    'description': (
                        'The system explains financial concepts and best practices, helping you '
                        'understand why certain behaviors are recommended.'
                    )
                }
            ],
            'ethical_guidelines': [
                '✅ All recommendations are transparent and explainable',
                '✅ You control which recommendations to implement',
                '✅ Your financial data is private and secure',
                '✅ Recommendations are educational, not financial advice',
                '✅ No risky or high-risk financial advice is given',
                '✅ You should consult a professional before major financial decisions'
            ],
            'disclaimer': financial_recommendation_engine.get_ethical_disclosure()
        }
    }
