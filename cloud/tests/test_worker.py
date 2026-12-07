"""Offline tests for the Lambda worker's deterministic/idempotent contract."""

import sys
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

LAMBDA_DIR = Path(__file__).resolve().parents[1] / "lambda"
sys.path.insert(0, str(LAMBDA_DIR))
import worker  # noqa: E402


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item, ConditionExpression):
        key = (Item["job_id"], Item["page_no"])
        if key in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem"
            )
        self.items[key] = dict(Item)

    def get_item(self, Key, ConsistentRead=False):
        key = (Key["job_id"], Key["page_no"])
        item = self.items.get(key)
        return {"Item": dict(item)} if item is not None else {}


class FakeDynamoDB:
    def __init__(self, table):
        self.table = table

    def Table(self, name):
        assert name == "page-results-test"
        return self.table


def test_new_execution_replay_keeps_one_row_per_page(monkeypatch):
    table = FakeTable()
    monkeypatch.setenv("TABLE_NAME", "page-results-test")
    monkeypatch.setattr(worker.boto3, "resource", lambda service: FakeDynamoDB(table))

    first = worker.lambda_handler({"job_id": "job-1", "page_no": 1}, None)
    replay = worker.lambda_handler({"job_id": "job-1", "page_no": 1}, None)

    assert first == {"job_id": "job-1", "page_no": 1, "area_sqft": 10, "status": "created"}
    assert replay == {
        "job_id": "job-1",
        "page_no": 1,
        "area_sqft": 10,
        "status": "already_present",
    }
    assert table.items == {("job-1", 1): {"job_id": "job-1", "page_no": 1, "area_sqft": 10}}


def test_replay_rejects_a_conflicting_existing_measurement(monkeypatch):
    table = FakeTable()
    table.items[("job-2", 2)] = {"job_id": "job-2", "page_no": 2, "area_sqft": 999}
    monkeypatch.setenv("TABLE_NAME", "page-results-test")
    monkeypatch.setattr(worker.boto3, "resource", lambda service: FakeDynamoDB(table))

    with pytest.raises(RuntimeError, match="conflicts"):
        worker.lambda_handler({"job_id": "job-2", "page_no": 2}, None)


@pytest.mark.parametrize(
    "event",
    [
        None,
        [],
        {},
        {"job_id": "   ", "page_no": 1},
        {"job_id": 123, "page_no": 1},
        {"job_id": "job", "page_no": True},
        {"job_id": "job", "page_no": 1.5},
        {"job_id": "job", "page_no": "1"},
        {"job_id": "job", "page_no": 0},
    ],
)
def test_invalid_input_is_rejected_before_dynamodb_access(monkeypatch, event):
    def unexpected_resource(_service):
        raise AssertionError("DynamoDB must not be accessed for invalid input")

    monkeypatch.setattr(worker.boto3, "resource", unexpected_resource)
    with pytest.raises(ValueError):
        worker.lambda_handler(event, None)
