"""Order state decisions made after a marketplace voice update is transcribed."""

from enum import Enum

from pydantic import BaseModel, Field


class ActorRole(str, Enum):
    SELLER = "seller"
    BUYER = "buyer"


class OrderState(str, Enum):
    AWAITING_ASSETS = "awaiting_assets"
    BUYER_REVIEW = "buyer_review"
    READY_FOR_HANDOFF = "ready_for_handoff"


class TranscriptAction(str, Enum):
    ASSET_READY = "asset_ready"
    APPROVE = "approve"
    NOTE = "note"


class TranscriptionDecision(BaseModel):
    transcript: str
    action: TranscriptAction
    asset_names: list[str] = Field(default_factory=list)


class HandoffResult(BaseModel):
    order_id: str
    transcript: str
    action: TranscriptAction
    previous_state: OrderState
    next_state: OrderState
    seller_assets: list[str]
    buyer_update: str | None
    handoff_ready: bool


def apply_transcript_decision(
    *,
    order_id: str,
    actor_role: ActorRole,
    current_state: OrderState,
    decision: TranscriptionDecision,
) -> HandoffResult:
    """Apply only role-appropriate actions so speech cannot skip order states."""
    next_state = current_state
    seller_assets: list[str] = []
    buyer_update: str | None = None

    if (
        actor_role is ActorRole.SELLER
        and current_state is OrderState.AWAITING_ASSETS
        and decision.action is TranscriptAction.ASSET_READY
        and decision.asset_names
    ):
        next_state = OrderState.BUYER_REVIEW
        seller_assets = decision.asset_names
    elif (
        actor_role is ActorRole.BUYER
        and current_state is OrderState.BUYER_REVIEW
        and decision.action is TranscriptAction.APPROVE
    ):
        next_state = OrderState.READY_FOR_HANDOFF
        buyer_update = decision.transcript

    return HandoffResult(
        order_id=order_id,
        transcript=decision.transcript,
        action=decision.action,
        previous_state=current_state,
        next_state=next_state,
        seller_assets=seller_assets,
        buyer_update=buyer_update,
        handoff_ready=next_state is OrderState.READY_FOR_HANDOFF,
    )
