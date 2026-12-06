from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: Literal['ok']
    service: str
    environment: str


class HoldingSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: str
    symbol: str
    quantity: Decimal = Field(ge=0)
    cost_basis: Decimal = Field(ge=0)
    market_value: Decimal | None = Field(default=None, ge=0)


class PortfolioSummaryResponse(BaseModel):
    mode: Literal['illustrative', 'connected']
    source: str
    updated_at: str
    total_value: Decimal
    invested: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    holdings: list[HoldingSummary]
