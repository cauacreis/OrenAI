"""Schemas Pydantic v2 correspondentes ao contrato em docs/API_CONTRACT.md."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

HitlStatus = Literal["confirmado", "rejeitado", "pendente"]
GisFormat = Literal["geojson", "gpkg", "shp"]
GisCrs = Literal["epsg4326", "sirgas2000"]


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "orenai-api"
    version: str = "1.0.0"
    model_loaded: bool
    mapda_package_available: bool
    auth_required: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    tenant_id: str
    role: str
    expires_in: int


class SampleInput(BaseModel):
    sample_id: str | None = None
    region: str | None = None
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    unidade_litologica: str | None = None
    fonte_campanha: str | None = None
    dist_falha_km: float | None = None
    cu_mgkg: float | None = None
    zn_mgkg: float | None = None
    pb_mgkg: float | None = None
    ni_mgkg: float | None = None
    co_mgkg: float | None = None
    cr_ppm: float | None = None
    fe_pct: float | None = None
    mn_mgkg: float | None = None
    ag_mgkg: float | None = None
    au_ppb: float | None = None
    as_ppm: float | None = None
    bi_ppm: float | None = None
    mo_ppm: float | None = None
    v_ppm: float | None = None
    ba_ppm: float | None = None
    sr_ppm: float | None = None
    y_ppm: float | None = None
    zr_ppm: float | None = None


class PredictJsonRequest(BaseModel):
    dataset_name: str = "amostras.json"
    intent: str = "Exploração de ouro em Goiás"
    samples: list[SampleInput] = Field(..., min_length=1)


class ShapContribution(BaseModel):
    feature: str
    contribution: float


class IntentSummary(BaseModel):
    commodity: str
    specialist_active: str
    silo_isolated: bool = True
    warning: str | None = None


class BboxSummary(BaseModel):
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float


class ClusterSummary(BaseModel):
    top_score: float
    strong_count: int
    bbox: BboxSummary


class TargetPrediction(BaseModel):
    sample_id: str
    region: str
    latitude: float
    longitude: float
    score: float
    percentile: float = 50.0
    quartile: str = "Q2"
    uncertainty: float = 0.25
    uncertainty_level: str = "BAIXA"
    confidence: str
    risk: int
    risk_level: str
    shap_factors: list[str]
    shap_breakdown: list[ShapContribution]
    data_warnings: list[str] = Field(default_factory=list)
    geologist_rationale: str
    status: HitlStatus = "pendente"


class PredictResponse(BaseModel):
    prediction_id: str
    tenant_id: str
    dataset_name: str
    model_version: str
    engine: str
    intent: IntentSummary
    sample_count: int
    cluster_summary: ClusterSummary
    targets: list[TargetPrediction]


class PredictionSummaryItem(BaseModel):
    prediction_id: str
    tenant_id: str
    dataset_name: str
    model_version: str
    engine: str
    sample_count: int
    created_at: datetime


class FeedbackCreateRequest(BaseModel):
    prediction_id: str = Field(..., min_length=3)
    sample_id: str = Field(..., min_length=1)
    status: HitlStatus
    notes: str = Field(default="", max_length=1000)
    geologist_id: str = Field(default="geologist_default", min_length=1, max_length=120)


class FeedbackResponse(BaseModel):
    id: int
    prediction_id: str
    tenant_id: str
    sample_id: str
    status: HitlStatus
    notes: str
    geologist_id: str
    created_at: datetime
