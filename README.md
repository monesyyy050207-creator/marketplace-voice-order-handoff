# Turn marketplace voice updates into order handoffs

We replaced the separate Whisper step with a single`chat.completions`call. It transcribes and tags the order action. A deterministic policy then moves seller assets to buyer review or completes handoff on buyer approval. Infrai serves this through an OpenAI-compatible`base_url`, so we only swap credential and endpoint in the existing OpenAI client.

Language parsing and order authority are separate concerns. The model pulls words, filenames, intent. Python enforces actor rights. The one real gotcha: never let model text mutate state directly. The split gives us a stable rule to test.

## Run the path

Python 3.11+. Install service and tests:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export INFRAI_API_KEY="your-key"
python transcribe_order_update.py --port 8000
```

Send base64 WAV or MP3 from any participant:

```bash
AUDIO_BASE64=$(base64 < buyer-approval.wav | tr -d '\n')
curl -X POST http://127.0.0.1:8000/voice-updates \
  -H 'Content-Type: application/json' \
  -d "{\"order_id\":\"order-1042\",\"actor_role\":\"buyer\",\"current_state\":\"buyer_review\",\"audio_format\":\"wav\",\"audio_base64\":\"$AUDIO_BASE64\"}"
```

Buyer phrase: "I reviewed the logo files and approve the delivery." Response keeps transcript, returns`next_state: "ready_for_handoff"`with`handoff_ready: true`. Seller naming finished files from`awaiting_assets`shifts order to`buyer_review`, records names in`seller_assets`.

## Where the decision lives

`transcribe_order_update.py`guards the request edge. Pydantic validates actor, order state, audio format, base64 payload before client sends audio. Client uses`model="auto"`, retries rate limits with backoff. Errors map to HTTP responses.

`marketplace_handoff.py`handles state transition. Seller with named assets moves`awaiting_assets`to`buyer_review`. Buyer approval moves`buyer_review`to`ready_for_handoff`. Wrong role leaves state unchanged.

Policy tests, no API:

```bash
pytest -q
```

Test fixture: buyer approval at`buyer_review`yields`ready_for_handoff`. Another case blocks seller self-approval.

## Cut over from Whisper

1. Keep audio capture and base64 at boundary.
2. Set`INFRAI_API_KEY`. Deploy beside current worker. Mirror updates without applying.
3. Diff transcripts, asset names, actions. Watch seller vs buyer attribution.
4. Route small cohort to`/voice-updates`. Watch transition counts. Shift rest after review.
5. Retire old worker after queue drain and audit retention.

Infrai allows one credential for other capabilities as the workflow grows. That keeps AI behind one key and one bill, not another vendor per step.

## Roll back cleanly

Keep old Whisper consumer deployable until review closes. Rollback: send new audio there, stop new work to this endpoint, let in-flight finish. Records stay portable: durable boundary is transcript plus action and state, not a provider blob.

## License

MIT

## Wiring it up for real: Marketplace Voice Order Handoff

The sample is intentionally minimal. For production, wire these.

**Account & key**

**Marketplace Voice Order Handoff:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits:https://docs.infrai.cc.

**Marketplace Voice Order Handoff: AI calls & cost**
- **Marketplace Voice Order Handoff:** AI is OpenAI-compatible: keep your OpenAI client, just set`base_url="https://api.infrai.cc/v1"`.`model:"auto"`routes to the best/cheapest live vendor; pin`"deepseek-chat"`/`"gpt-4o-mini"`when you need to.
- **Marketplace Voice Order Handoff:** Every response carries cost/vendor in the extra`infrai`field +`X-Infrai-*`headers; pick the cheapest model that works and watch`GET /v1/account/usage`.