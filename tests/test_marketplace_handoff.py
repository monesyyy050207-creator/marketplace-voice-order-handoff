from marketplace_handoff import (
    ActorRole,
    OrderState,
    TranscriptAction,
    TranscriptionDecision,
    apply_transcript_decision,
)


def test_buyer_approval_completes_handoff_after_review() -> None:
    result = apply_transcript_decision(
        order_id="order-1042",
        actor_role=ActorRole.BUYER,
        current_state=OrderState.BUYER_REVIEW,
        decision=TranscriptionDecision(
            transcript="I reviewed the logo files and approve the delivery.",
            action=TranscriptAction.APPROVE,
        ),
    )

    assert result.next_state is OrderState.READY_FOR_HANDOFF
    assert result.handoff_ready is True
    assert result.buyer_update == "I reviewed the logo files and approve the delivery."


def test_seller_cannot_approve_their_own_assets() -> None:
    result = apply_transcript_decision(
        order_id="order-1042",
        actor_role=ActorRole.SELLER,
        current_state=OrderState.BUYER_REVIEW,
        decision=TranscriptionDecision(
            transcript="The files are approved.",
            action=TranscriptAction.APPROVE,
        ),
    )

    assert result.next_state is OrderState.BUYER_REVIEW
    assert result.handoff_ready is False
