# Bolna Call-End Slack Alert Integration

Sends a Slack alert whenever a Bolna voice AI call ends, containing:

- Execution ID
- Agent ID
- Duration
- Transcript

A sample output image is attached below
![alt text](image.png)

## Implementation

A FastAPI server exposes a `POST /webhook` endpoint. Bolna is configured (via the agent's Analytics Tab) to hit this endpoint on every call status change. The server filters for terminal statuses (`completed`, `call-disconnected`), fetches the full execution details from `GET https://api.bolna.ai/executions/{id}`, extracts the required fields (id, agent_id, conversation_duration, transcript), formats a Slack message, and posts it to a Slack channel via an Incoming Webhook URL.

## Running

### Local development with ngrok

```bash
uvicorn server:app --port 8000
```

In another terminal:

```bash
ngrok http 8000
```

## Testing

```bash
pytest test_server.py -v
```
