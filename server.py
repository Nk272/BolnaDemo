# ABOUTME: FastAPI webhook server that receives Bolna call-end events and sends Slack alerts.
# ABOUTME: Extracts id, agent_id, duration, and transcript from completed calls.

import os
import json
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

load_dotenv()

BOLNA_API_KEY = os.environ["BOLNA_API_KEY"]
SLACK_WEBHOOK_URL = os.environ["SLACK_WEBHOOK_URL"]
BOLNA_API_BASE = "https://api.bolna.ai"
TRANSCRIPT_MAX_LENGTH = 3000

TERMINAL_STATUSES = {
    "completed",
    "call-disconnected",
}

app = FastAPI()


class WebhookPayload(BaseModel):
    id: str
    status: str


def FetchExecutionDetails(executionId: str) -> dict:
    response = requests.get(
        f"{BOLNA_API_BASE}/executions/{executionId}",
        headers={"Authorization": f"Bearer {BOLNA_API_KEY}"}
    )
    response.raise_for_status()
    return response.json()


def FormatSlackMessage(execution: dict) -> str:
    executionId = execution.get("id", "unknown")
    agentId = execution.get("agent_id", "unknown")
    conversationTime = execution.get("conversation_duration", 0) or 0
    minutes = int(conversationTime) // 60
    seconds = int(conversationTime) % 60
    transcript = execution.get("transcript")

    if not transcript:
        transcriptText = "No transcript available"
    elif len(transcript) > TRANSCRIPT_MAX_LENGTH:
        transcriptText = transcript[:TRANSCRIPT_MAX_LENGTH] + "... [truncated]"
    else:
        transcriptText = transcript

    message = (
        f"*Bolna Call Ended*\n\n"
        f"*ID:* `{executionId}`\n"
        f"*Agent ID:* `{agentId}`\n"
        f"*Duration:* {minutes}m {seconds}s\n"
        f"*Transcript:*\n```{transcriptText}```"
    )
    return message


def SendSlackAlert(message: str) -> bool:
    payload = {"text": message}
    response = requests.post(
        SLACK_WEBHOOK_URL,
        data=json.dumps(payload),
        headers={"Content-Type": "application/json"}
    )
    response.raise_for_status()
    return True


@app.post("/webhook")
def HandleWebhook(payload: WebhookPayload):
    if payload.status not in TERMINAL_STATUSES:
        return {
            "action": "ignored",
            "reason": f"status '{payload.status}' is not terminal",
        }

    try:
        execution = FetchExecutionDetails(payload.id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch execution: {e}")

    try:
        message = FormatSlackMessage(execution)
        SendSlackAlert(message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send Slack alert: {e}")

    return {"action": "alerted", "execution_id": payload.id}
