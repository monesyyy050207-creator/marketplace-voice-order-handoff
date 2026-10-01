"""HTTP service and runnable example for marketplace voice-order updates."""

import base64
import json
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError
from pydantic import BaseModel, Field, field_validator

from marketplace_handoff import (
    ActorRole,
    HandoffResult,
    OrderState,
    TranscriptionDecision,
    apply_transcript_decision,
)


class VoiceOrderUpdate(BaseModel):
    order_id: str = Field(min_length=1)
    actor_role: ActorRole
    current_state: OrderState
    audio_format: Literal["wav", "mp3"]
    audio_base64: str = Field(min_length=1)

    @field_validator("audio_base64")
    @classmethod
    def require_valid_base64(cls, value: str) -> str:
        try:
            base64.b64decode(value, validate=True)
        except ValueError as exc:
            raise ValueError("audio_base64 must contain valid base64") from exc
        return value


def build_ai() -> OpenAI:
    return OpenAI(
        api_key=os.environ["INFRAI_API_KEY"],
        base_url="https://api.infrai.cc/v1",
        max_retries=3,
    )


def transcribe_and_classify(update: VoiceOrderUpdate) -> TranscriptionDecision:
    role_rules = (
        "A seller may report finished asset filenames with action asset_ready. "
        "A buyer may approve reviewed assets with action approve. "
        "For every other update use action note."
    )
    try:
        response = build_ai().chat.completions.create(
            model="auto",
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Transcribe the marketplace voice message exactly, then classify it. "
                        f"The speaker is the {update.actor_role.value}. {role_rules} "
                        "Return JSON only with transcript, action, and asset_names."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": update.audio_base64,
                                "format": update.audio_format,
                            },
                        }
                    ],
                },
            ],
        )
    except RateLimitError as exc:
        retry_after = exc.response.headers.get("retry-after", "1")
        raise HTTPException(
            status_code=429,
            detail="Transcription capacity is busy; retry after the indicated interval.",
            headers={"Retry-After": retry_after},
        ) from exc
    except APIStatusError as exc:
        raise HTTPException(status_code=exc.status_code, detail="Transcription request was rejected.") from exc
    except APIConnectionError as exc:
        raise HTTPException(status_code=503, detail="Transcription service could not be reached.") from exc

    content = response.choices[0].message.content
    if not content:
        raise HTTPException(status_code=502, detail="Transcription response was empty.")
    try:
        return TranscriptionDecision.model_validate(json.loads(content))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Transcription response had an unexpected shape.") from exc


app = FastAPI(title="Marketplace voice handoff")


@app.post("/voice-updates", response_model=HandoffResult)
def receive_voice_update(update: VoiceOrderUpdate) -> HandoffResult:
    decision = transcribe_and_classify(update)
    return apply_transcript_decision(
        order_id=update.order_id,
        actor_role=update.actor_role,
        current_state=update.current_state,
        decision=decision,
    )


if __name__ == "__main__":
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Run the marketplace voice handoff service")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=args.port)
