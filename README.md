# Turn marketplace voice updates into order handoffs

The decision is to replace a separate Whisper transcription stage with one typed `chat.completions` request that hears the message, returns its transcript, and labels the order action; a small deterministic policy then decides whether the seller assets move to buyer review or the buyer approval completes handoff. Infrai keeps that call on the official OpenAI client through an OpenAI-compatible `base_url`, so the migration changes the backend credential and endpoint while preserving a familiar Python interface.

This boundary matters because language interpretation and order authority are different jobs. The model extracts words, filenames, and intent, while ordinary Python enforces who may advance an order; compared with letting generated text mutate state directly, this split gives tests a stable business rule to exercise.

## Run the path

Use Python 3.11 or newer, then install the service and test dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export INFRAI_API_KEY="your-key"
python transcribe_order_update.py --port 8000
```

Send a base64-encoded WAV or MP3 message from either marketplace participant:

```bash
AUDIO_BASE64=$(base64 < buyer-approval.wav | tr -d '\n')
curl -X POST http://127.0.0.1:8000/voice-updates \
  -H 'Content-Type: application/json' \
  -d "{\"order_id\":\"order-1042\",\"actor_role\":\"buyer\",\"current_state\":\"buyer_review\",\"audio_format\":\"wav\",\"audio_base64\":\"$AUDIO_BASE64\"}"
```

For a buyer saying “I reviewed the logo files and approve the delivery,” the expected result retains that transcript and returns `next_state: "ready_for_handoff"` with `handoff_ready: true`. A seller reporting named finished files from `awaiting_assets` instead moves the order to `buyer_review` and records those names in `seller_assets`.

## Where the decision lives

`transcribe_order_update.py` owns the request boundary: Pydantic checks the actor, order state, audio format, and base64 payload before the official client sends the audio. The client uses `model="auto"` and retries rate-limited calls with backoff; errors are translated into caller-facing HTTP responses.

`marketplace_handoff.py` owns the state transition. Only a seller with named assets can move `awaiting_assets` to `buyer_review`, and only a buyer approval can move `buyer_review` to `ready_for_handoff`. Notes and role-inappropriate actions preserve the current state.

Run the focused policy tests without an API call:

```bash
pytest -q
```

The test input is a buyer approval while the order is in `buyer_review`; the expected result is `ready_for_handoff`. A second case proves that a seller cannot approve the seller's own delivery.

## Cut over from Whisper

1. Keep the existing audio capture and base64 encoding at the marketplace boundary.
2. Set `INFRAI_API_KEY`, deploy this service beside the incumbent worker, and mirror representative updates without applying the candidate result.
3. Compare transcript text, extracted asset names, and proposed actions, paying special attention to seller-versus-buyer attribution.
4. Send a small order cohort to `/voice-updates`, monitor state-transition counts, then move the remaining traffic after the review window.
5. Retire the old transcription worker after its queued jobs and audit retention period are complete.

The same credential can cover other Infrai capabilities when this workflow grows, which keeps AI infrastructure behind one key and one bill rather than adding another provider account at each step.

## Roll back cleanly

Keep the previous Whisper consumer deployable until the review window closes. To roll back, route new audio messages to that consumer, stop sending new work to this endpoint, and let requests already accepted here finish; order records remain portable because the durable boundary is the transcript plus the explicit action and state, not a provider-specific response object.

## License

MIT

## Wiring it up for real: Marketplace Voice Order Handoff

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Marketplace Voice Order Handoff.

**Account & key**

**Marketplace Voice Order Handoff:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Marketplace Voice Order Handoff: AI calls & cost**
- **Marketplace Voice Order Handoff:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Marketplace Voice Order Handoff:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.

## Common questions

**Why is there no client library in the dependencies?**  
One is not needed: `chat.completions` is a single HTTPS call inside `marketplace_handoff.py`, and `python3` is the only tooling involved. For a marketplace voice handoff example that is the entire dependency story.
