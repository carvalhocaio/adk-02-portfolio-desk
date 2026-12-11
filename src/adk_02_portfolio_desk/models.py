from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, PlainSerializer

from .domain import (
    Portfolio,
    Position,
    Sector,
    SectorExposure,
    Side,
    Trade,
    exposure_by_sector,
    sector_of,
)

# Tool results go to the model as JSON, and the Gemini client serializes them
# with json.dumps after a Python-mode dump, which keeps Decimal as is.
Amount = Annotated[Decimal, PlainSerializer(str, return_type=str)]


class _Output(BaseModel):
    model_config = ConfigDict(frozen=True)


class TradeEntry(_Output):
    ticker: str
    side: Side
    quantity: int
    price: Amount
    notional: Amount

    @classmethod
    def of(cls, trade: Trade) -> Self:
        return cls(
            ticker=trade.ticker,
            side=trade.side,
            quantity=trade.quantity,
            price=trade.price,
            notional=trade.notional,
        )

    def to_trade(self) -> Trade:
        return Trade(self.ticker, self.side, self.quantity, self.price)


class PositionEntry(_Output):
    ticker: str
    sector: Sector
    quantity: int
    average_price: Amount
    cost: Amount

    @classmethod
    def of(cls, position: Position) -> Self:
        return cls(
            ticker=position.ticker,
            sector=sector_of(position.ticker),
            quantity=position.quantity,
            average_price=position.average_price,
            cost=position.cost,
        )


class PortfolioReport(_Output):
    positions: list[PositionEntry]
    total_cost: Amount

    @classmethod
    def of(cls, portfolio: Portfolio) -> Self:
        return cls(
            positions=[PositionEntry.of(p) for p in portfolio.positions],
            total_cost=portfolio.total_cost,
        )


class SectorEntry(_Output):
    sector: Sector
    cost: Amount
    weight_percent: Amount
    tickers: list[str]

    @classmethod
    def of(cls, exposure: SectorExposure) -> Self:
        return cls(
            sector=exposure.sector,
            cost=exposure.cost,
            weight_percent=exposure.weight_percent,
            tickers=list(exposure.tickers),
        )


class ExposureReport(_Output):
    total_cost: Amount
    sectors: list[SectorEntry]

    @classmethod
    def of(cls, portfolio: Portfolio) -> Self:
        return cls(
            total_cost=portfolio.total_cost,
            sectors=[SectorEntry.of(e) for e in exposure_by_sector(portfolio)],
        )


class TradeReceipt(_Output):
    trade: TradeEntry
    position: PositionEntry | None

    @classmethod
    def of(cls, trade: Trade, portfolio: Portfolio) -> Self:
        position = portfolio.position(trade.ticker)
        return cls(
            trade=TradeEntry.of(trade),
            position=PositionEntry.of(position) if position else None,
        )


class ScenarioReport(_Output):
    trades: list[TradeEntry]
    projected: PortfolioReport
    projected_exposure: ExposureReport

    @classmethod
    def of(cls, trades: tuple[Trade, ...], projected: Portfolio) -> Self:
        return cls(
            trades=[TradeEntry.of(t) for t in trades],
            projected=PortfolioReport.of(projected),
            projected_exposure=ExposureReport.of(projected),
        )
