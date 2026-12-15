"""
routes/customer.py
------------------
API endpoints for Customer Configuration & Profile management (Phase 8).

Provides:
  GET /api/customer/config    → Get current Acme Corporation customer configuration
  PUT /api/customer/config    → Update supported customer configuration settings
  GET /api/customer/scenario  → Get full FDE customer scenario, requirements, and feedback
  GET /api/customer/domains   → List recognized customer knowledge domains
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Any

from app.services.auth_service import require_role

from app.services.customer_config_service import (
    get_customer_config,
    save_customer_config,
    get_customer_scenario,
)

router = APIRouter(prefix="/api/customer", tags=["Customer Configuration"])


class CustomerConfigUpdate(BaseModel):
    organization: Optional[str] = Field(default=None, description="Organization name")
    assistant_name: Optional[str] = Field(default=None, description="Assistant display name")
    max_input_length: Optional[int] = Field(default=None, ge=100, le=10000, description="Maximum characters allowed in query")
    rag_top_k: Optional[int] = Field(default=None, ge=1, le=10, description="Default number of chunks to retrieve")
    grounding_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Minimum cosine similarity cutoff")
    allow_unknown_answers: Optional[bool] = Field(default=None, description="Whether to refuse on insufficient evidence")
    show_sources: Optional[bool] = Field(default=None, description="Whether to display source citations to employees")
    domains: Optional[List[str]] = Field(default=None, description="List of knowledge domains")


@router.get("/config", summary="Retrieve Acme Corporation customer configuration")
def get_config_endpoint(_user: dict = Depends(require_role("admin", "user"))):
    """Returns the current active customer configuration without editing source code."""
    return get_customer_config()


@router.put("/config", summary="Update customer configuration settings")
def update_config_endpoint(payload: CustomerConfigUpdate, _user: dict = Depends(require_role("admin"))):
    """
    Update supported customer configuration values.
    Changes immediately take effect in the backend RAG and Guardrail execution paths.
    """
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = save_customer_config(update_data)
    return {
        "success": True,
        "message": "Customer configuration updated successfully.",
        "config": updated,
    }


@router.get("/scenario", summary="Get FDE customer implementation scenario data")
def get_scenario_endpoint(_user: dict = Depends(require_role("admin", "user"))):
    """Returns requirements, engineering controls, customer feedback simulation, and lifecycle stages."""
    return get_customer_scenario()


@router.get("/domains", summary="List configured customer knowledge domains")
def get_domains_endpoint(_user: dict = Depends(require_role("admin", "user"))):
    config = get_customer_config()
    domains = config.get("domains", ["HR", "Finance", "IT"])
    return {
        "organization": config.get("organization", "Acme Corporation"),
        "domains": domains,
    }
