# ABOUTME: Tests for the Bolna webhook server that forwards call-end alerts to Slack.
# ABOUTME: Covers webhook filtering, Slack message formatting, and error handling.

from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from server import app, TERMINAL_STATUSES, FormatSlackMessage, FetchExecutionDetails

client = TestClient(app)

SAMPLE_EXECUTION = {
    "id": "4c06b4d1-4096-4561-919a-4f94539c8d4a",
    "agent_id": "3c90c3cc-0d44-4b50-8888-8dd25736052a",
    "conversation_time": 125,
    "transcript": "Agent: Hello. User: Hi there.",
    "status": "completed",
    "telephony_data": {
        "duration": 42
    }
}


class TestWebhookFiltering:
    def test_NonTerminalStatusIsIgnored(self):
        payload = {"id": "abc-123", "status": "in-progress"}
        response = client.post("/webhook", json=payload)
        assert response.status_code == 200
        assert response.json()["action"] == "ignored"

    def test_TerminalStatusIsProcessed(self):
        payload = {"id": "abc-123", "status": "completed"}
        with patch("server.FetchExecutionDetails") as mockFetch, \
             patch("server.SendSlackAlert") as mockSlack:
            mockFetch.return_value = SAMPLE_EXECUTION
            mockSlack.return_value = True
            response = client.post("/webhook", json=payload)
            assert response.status_code == 200
            assert response.json()["action"] == "alerted"
            mockFetch.assert_called_once_with("abc-123")
            mockSlack.assert_called_once()

    def test_AllTerminalStatusesTriggerAlert(self):
        for status in TERMINAL_STATUSES:
            payload = {"id": f"test-{status}", "status": status}
            with patch("server.FetchExecutionDetails") as mockFetch, \
                 patch("server.SendSlackAlert") as mockSlack:
                mockFetch.return_value = SAMPLE_EXECUTION
                mockSlack.return_value = True
                response = client.post("/webhook", json=payload)
                assert response.status_code == 200
                assert response.json()["action"] == "alerted"


class TestSlackMessageFormatting:
    def test_MessageContainsRequiredFields(self):
        message = FormatSlackMessage(SAMPLE_EXECUTION)
        assert SAMPLE_EXECUTION["id"] in message
        assert SAMPLE_EXECUTION["agent_id"] in message
        assert "2m 5s" in message
        assert SAMPLE_EXECUTION["transcript"] in message

    def test_LongTranscriptIsTruncated(self):
        longExecution = dict(SAMPLE_EXECUTION)
        longExecution["transcript"] = "word " * 1000
        message = FormatSlackMessage(longExecution)
        assert len(message) < 4000

    def test_MissingTranscriptHandledGracefully(self):
        noTranscript = dict(SAMPLE_EXECUTION)
        noTranscript["transcript"] = None
        message = FormatSlackMessage(noTranscript)
        assert SAMPLE_EXECUTION["id"] in message
        assert "No transcript available" in message

    def test_ZeroDurationFormatting(self):
        zeroExecution = dict(SAMPLE_EXECUTION)
        zeroExecution["conversation_duration"] = 0
        message = FormatSlackMessage(zeroExecution)
        assert "0m 0s" in message


class TestBolnaApiFetch:
    def test_SuccessfulFetch(self):
        mockResponse = MagicMock()
        mockResponse.status_code = 200
        mockResponse.json.return_value = SAMPLE_EXECUTION
        with patch("server.requests.get", return_value=mockResponse):
            result = FetchExecutionDetails("test-id")
            assert result["id"] == SAMPLE_EXECUTION["id"]
            assert result["transcript"] == SAMPLE_EXECUTION["transcript"]

    def test_FailedFetchRaisesException(self):
        mockResponse = MagicMock()
        mockResponse.status_code = 500
        mockResponse.raise_for_status.side_effect = Exception("API Error")
        with patch("server.requests.get", return_value=mockResponse):
            try:
                FetchExecutionDetails("bad-id")
                assert False, "Should have raised"
            except Exception:
                pass


class TestWebhookErrorHandling:
    def test_BolnaApiFetchFailureReturnsError(self):
        payload = {"id": "abc-123", "status": "completed"}
        with patch("server.FetchExecutionDetails") as mockFetch:
            mockFetch.side_effect = Exception("Bolna API down")
            response = client.post("/webhook", json=payload)
            assert response.status_code == 500

    def test_SlackPostFailureReturnsError(self):
        payload = {"id": "abc-123", "status": "completed"}
        with patch("server.FetchExecutionDetails") as mockFetch, \
             patch("server.SendSlackAlert") as mockSlack:
            mockFetch.return_value = SAMPLE_EXECUTION
            mockSlack.side_effect = Exception("Slack down")
            response = client.post("/webhook", json=payload)
            assert response.status_code == 500

    def test_MissingIdInPayloadReturns422(self):
        payload = {"status": "completed"}
        response = client.post("/webhook", json=payload)
        assert response.status_code == 422

    def test_MissingStatusInPayloadReturns422(self):
        payload = {"id": "abc-123"}
        response = client.post("/webhook", json=payload)
        assert response.status_code == 422
