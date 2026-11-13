"""Structured contracts and schemas for DevForge AI multi-agent orchestration."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from ai_engine.intelligence.development_planner import PlanTaskItem


class ProjectManagerScopeOutput(BaseModel):
    """Output of Step 1: Project Manager Scope & Validation."""
    project_title: str = Field(description="Normalized project title")
    project_domain: str = Field(description="Domain e.g. Fintech, SaaS, Developer Tools")
    estimated_complexity: str = Field(default="medium", description="small, medium, or high")
    orchestration_scope: str = Field(description="High-level engineering scope and objectives")
    initial_risks: list[str] = Field(default_factory=list, description="Initial high-level risks identified")
    key_milestones: list[str] = Field(default_factory=list, description="Expected major development phases")


class RequirementsAnalystOutput(BaseModel):
    """Output of Step 2: Requirements Analysis."""
    core_functional_requirements: list[str] = Field(default_factory=list)
    non_functional_requirements: list[str] = Field(default_factory=list)
    user_personas: list[str] = Field(default_factory=list)
    mvp_feature_set: list[str] = Field(default_factory=list)
    constraints_and_assumptions: list[str] = Field(default_factory=list)


class SystemArchitectOutput(BaseModel):
    """Output of Step 3: System Architecture Design."""
    architectural_pattern: str = Field(description="e.g. Layered Clean Architecture, Microservices, Modular Monolith")
    system_topology: str = Field(description="High-level system component interaction topology")
    recommended_tech_stack: list[str] = Field(default_factory=list)
    core_modules: list[str] = Field(default_factory=list)
    cross_cutting_concerns: list[str] = Field(default_factory=list)


class FrontendDeveloperOutput(BaseModel):
    """Output of Step 4: Frontend Implementation Plan."""
    ui_framework_and_libraries: list[str] = Field(default_factory=list)
    pages_and_routes: list[str] = Field(default_factory=list)
    component_hierarchy: list[str] = Field(default_factory=list)
    state_management_strategy: str = Field(default="Local Context / Reactive Store")
    responsive_design_strategy: str = Field(default="Mobile-first responsive grid")


class BackendDeveloperOutput(BaseModel):
    """Output of Step 5: Backend & API Plan."""
    server_framework_and_services: list[str] = Field(default_factory=list)
    rest_endpoints: list[str] = Field(default_factory=list)
    websocket_channels: list[str] = Field(default_factory=list)
    authentication_and_jwt_flow: str = Field(default="Stateless JWT access and refresh rotation")
    business_logic_modules: list[str] = Field(default_factory=list)


class DatabaseArchitectOutput(BaseModel):
    """Output of Step 6: Database Design."""
    database_engine: str = Field(default="PostgreSQL / SQLite")
    entities_and_attributes: list[str] = Field(default_factory=list)
    relationships_and_foreign_keys: list[str] = Field(default_factory=list)
    indexes_and_optimizations: list[str] = Field(default_factory=list)
    data_integrity_constraints: list[str] = Field(default_factory=list)


class SecurityAnalystOutput(BaseModel):
    """Output of Step 7: Security & Threat Assessment."""
    threat_assessment: list[str] = Field(default_factory=list)
    authentication_and_rbac_controls: list[str] = Field(default_factory=list)
    data_protection_and_encryption: list[str] = Field(default_factory=list)
    owasp_mitigations: list[str] = Field(default_factory=list)
    local_privacy_guarantees: str = Field(default="Strict local storage; no cloud leakage")


class DevOpsEngineerOutput(BaseModel):
    """Output of Step 8: Infrastructure & Deployment Plan."""
    container_specification: str = Field(default="Docker isolated non-root execution")
    environment_variables_spec: list[str] = Field(default_factory=list)
    ci_cd_pipeline_stages: list[str] = Field(default_factory=list)
    monitoring_and_health_checks: list[str] = Field(default_factory=list)
    backup_and_recovery_strategy: str = Field(default="Daily automated snapshots with transactional migrations")


class QAEngineerOutput(BaseModel):
    """Output of Step 9: Quality Assurance & Testing Strategy."""
    unit_testing_plan: list[str] = Field(default_factory=list)
    integration_testing_plan: list[str] = Field(default_factory=list)
    e2e_acceptance_criteria: list[str] = Field(default_factory=list)
    performance_and_load_benchmarks: list[str] = Field(default_factory=list)
    verification_commands: list[str] = Field(default_factory=list)


class CodeReviewerOutput(BaseModel):
    """Output of Step 10: Technical Review & Consistency Check."""
    review_status: str = Field(default="Approved with recommendations")
    identified_inconsistencies: list[str] = Field(default_factory=list)
    missing_specifications: list[str] = Field(default_factory=list)
    technical_debt_and_risk_factors: list[str] = Field(default_factory=list)
    approval_summary: str = Field(description="Summary of architectural and planning review")


class ConsolidatedWorkflowResult(BaseModel):
    """Consolidated blueprint and development plan produced by Project Manager."""
    workflow_id: str
    project_title: str
    executive_summary: str
    architectural_synthesis: str
    agent_outputs: dict[str, Any] = Field(default_factory=dict)
    ordered_development_tasks: list[PlanTaskItem] = Field(default_factory=list)
    total_estimated_complexity: str = Field(default="medium")
    ready_for_review: bool = True

