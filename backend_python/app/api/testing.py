"""
API endpoints for testing and evaluation of the personal finance advisor system.
"""
from fastapi import APIRouter, Depends, HTTPException
from app.services.testing_framework import testing_framework
from app.utils.auth import get_current_user
from typing import Dict

router = APIRouter()

@router.get("/run-tests")
async def run_comprehensive_tests(user=Depends(get_current_user)):
    """Internal test operations have no admin authorization mechanism; fail closed."""
    raise HTTPException(status_code=404, detail="Not found")

@router.get("/test-report")
async def generate_test_report(user=Depends(get_current_user)):
    """Internal test operations have no admin authorization mechanism; fail closed."""
    raise HTTPException(status_code=404, detail="Not found")

@router.get("/performance-tests")
async def run_performance_tests(user=Depends(get_current_user)):
    """Internal test operations have no admin authorization mechanism; fail closed."""
    raise HTTPException(status_code=404, detail="Not found")

@router.get("/accuracy-tests")
async def run_accuracy_tests(user=Depends(get_current_user)):
    """Internal test operations have no admin authorization mechanism; fail closed."""
    raise HTTPException(status_code=404, detail="Not found")
