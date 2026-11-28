"""Mock tests for the Rezolve path of ``anticommerce.search_client``.

Run:  python test_search_client.py        (stdlib unittest, no network)

Covers: exactly-once search counting, transport-error fallback, malformed
response shapes, fuzzy / filter-ignoring responses, missing ``hasMore``, and an
end-to-end Agent run that must never crash or wrong-commit on a broken backend.
"""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "DATA"))

import evaluate  # noqa: E402
from agent import Agent  # noqa: E402
from anticommerce.catalog_priors import CatalogPriors  # noqa: E402
from anticommerce.commit_policy import CommitPolicy  # noqa: E402
from anticommerce.search_client import SearchClient  # noqa: E402
from anticommerce.state_machine import SlotStateMachine  # noqa: E402

URLOPEN = "anticommerce.search_client.urllib.request.urlopen"


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def resp(body) -> FakeResp:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    return FakeResp(raw)


def item(pid="P1", **kw):
    base = {
        "id": pid,
        "metadata": {
            "title": "t",
            "brand": "Kudova",
            "category": "sandals",
            "colour": "black",
            "size": "8",
            "price": 999,
            "description": "d",
        },
    }
    base["metadata"].update(kw)
    return base


class CountingTools:
    """Same contract as evaluate.Tools, but with a spy-able search."""

    def __init__(self, search_error=None):
        self.searches = 0
        self.search_error = search_error
        self._real = evaluate.Tools()

    def search(self, query="", filters=None, k=10):
        self.searches += 1
        if self.search_error:
            raise self.search_error
        return evaluate.search(query, filters, k)

    def record_search(self, n=1):
        self.searches += n


def make_client(tools, **kw):
    return SearchClient(
        tools, backend="rezolve", rezolve_api_key="k", rezolve_kb_id="kb", **kw
    )


FILTERS = {"category": "sandals", "colour": "black", "size": "8"}


class RezolveApiV1Spec(unittest.TestCase):
    """Verify exact Rezolve Labs API v1 specification compliance."""

    def test_base_url_and_auth_header(self):
        tools = CountingTools()
        client = SearchClient(
            tools,
            backend="rezolve",
            rezolve_api_key="my_secret_key",
            rezolve_kb_id="my_kb_id",
        )
        captured_req: list[urllib.request.Request] = []

        def spy_urlopen(req, *args, **kwargs):
            captured_req.append(req)
            return resp({"data": {"results": [item()], "hasMore": False}})

        with mock.patch(URLOPEN, side_effect=spy_urlopen):
            hits, trunc = client.query_remote(FILTERS, query="black sandals", k=15)

        self.assertEqual(len(captured_req), 1)
        req = captured_req[0]
        # 1. Base URL & endpoint
        self.assertEqual(
            req.full_url,
            "https://api.rezolvelabs.com/api/v1/product-discovery/search",
        )
        self.assertEqual(req.get_method(), "POST")
        # 2. Auth header & Content-Type
        self.assertEqual(req.get_header("X-api-key"), "my_secret_key")
        self.assertEqual(req.get_header("Content-type"), "application/json")

    def test_payload_and_filter_key_mapping(self):
        """price bounds use price_lte/price_gte, columns use plain values, max_price not in sent payload."""
        tools = CountingTools()
        client = SearchClient(
            tools,
            backend="rezolve",
            rezolve_api_key="key123",
            rezolve_kb_id="kb_xyz",
        )
        captured_body: list[dict] = []

        def spy_urlopen(req, *args, **kwargs):
            captured_body.append(json.loads(req.data.decode("utf-8")))
            return resp({"data": {"results": [item()], "hasMore": False}})

        filters_with_price = {
            "category": "sandals",
            "colour": "black",
            "size": "8",
            "brand": "Kudova",
            "max_price": 2000,
            "min_price": 500,
        }
        with mock.patch(URLOPEN, side_effect=spy_urlopen):
            client.query_remote(filters_with_price, query="kudova sandals", k=25)

        self.assertEqual(len(captured_body), 1)
        payload = captured_body[0]
        # Payload shape
        self.assertEqual(payload["knowledgeBaseId"], "kb_xyz")
        self.assertEqual(payload["query"], "kudova sandals")
        self.assertEqual(payload["limit"], 25)
        # Filter mapping:
        sent_filters = payload["filters"]
        self.assertEqual(sent_filters["category"], "sandals")
        self.assertEqual(sent_filters["colour"], "black")
        self.assertEqual(sent_filters["size"], "8")
        self.assertEqual(sent_filters["brand"], "Kudova")
        self.assertEqual(sent_filters["price_lte"], 2000)
        self.assertEqual(sent_filters["price_gte"], 500)
        self.assertNotIn("max_price", sent_filters)
        self.assertNotIn("min_price", sent_filters)

    def test_hitcount_is_never_used_for_exhaustiveness(self):
        """hitCount is the number of results returned, not total matches: use hasMore."""
        tools = CountingTools()
        client = make_client(tools)

        # Case 1: hitCount is 1, but hasMore is True -> MUST be truncated
        body_has_more = {
            "data": {
                "results": [item("P1")],
                "hitCount": 1,
                "hasMore": True,
            }
        }
        with mock.patch(URLOPEN, return_value=resp(body_has_more)):
            hits, trunc = client.query_remote(FILTERS, k=10)
        self.assertEqual(len(hits), 1)
        self.assertTrue(trunc, "hasMore=True must force truncated=True despite hitCount=1")

        # Case 2: hitCount is arbitrary number, but hasMore is False and len < limit -> exhaustive
        body_exhaustive = {
            "data": {
                "results": [item("P1")],
                "hitCount": 999,
                "hasMore": False,
            }
        }
        with mock.patch(URLOPEN, return_value=resp(body_exhaustive)):
            hits, trunc = client.query_remote(FILTERS, k=10)
        self.assertEqual(len(hits), 1)
        self.assertFalse(trunc, "hasMore=False with len < limit must allow truncated=False")

    def test_top_level_item_attributes_parsed(self):
        """Each result's id maps to product_id, supporting top-level attributes without metadata wrapper."""
        tools = CountingTools()
        client = make_client(tools)
        body = {
            "data": {
                "results": [
                    {
                        "id": "P0999",
                        "title": "Strydo Runners",
                        "brand": "Strydo",
                        "category": "sandals",
                        "colour": "black",
                        "size": "8",
                        "price": 1299,
                        "description": "Sporty slides",
                    }
                ],
                "hasMore": False,
            }
        }
        with mock.patch(URLOPEN, return_value=resp(body)):
            hits, trunc = client.query_remote(FILTERS, k=10)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["product_id"], "P0999")
        self.assertEqual(hits[0]["brand"], "Strydo")
        self.assertEqual(hits[0]["price"], 1299)
        self.assertFalse(trunc)


class RezolveSetupSpec(unittest.TestCase):
    """Verify rezolve_setup.py against the 3-step Rezolve Knowledge Base API spec."""

    def test_setup_flow_3_steps(self):
        import rezolve_setup

        api_key = "test_setup_key"
        calls: list[tuple[str, str, Any]] = []

        def mock_urlopen(req, *args, **kwargs):
            url = req.full_url
            method = req.get_method()
            auth = req.get_header("X-api-key")
            calls.append((url, method, auth))

            if "knowledge-bases" in url and "documents" not in url:
                # Step 1: Create KB
                return resp({"data": {"id": "KB_TEST_123"}})
            elif "documents" in url and method == "POST":
                # Step 2: Upload document
                return resp({"data": {"id": "DOC_TEST_456"}})
            elif "documents" in url and method == "GET":
                # Step 3: Poll status
                return resp({
                    "data": {
                        "id": "DOC_TEST_456",
                        "status": "ready",
                        "availableFilters": ["category", "colour", "size", "brand", "price"],
                    }
                })
            raise ValueError(f"Unexpected url: {url}")

        with mock.patch("rezolve_setup.urllib.request.urlopen", side_effect=mock_urlopen):
            with mock.patch("sys.argv", ["rezolve_setup.py", "--api-key", api_key]):
                output_buf = io.StringIO()
                with mock.patch("sys.stdout", output_buf):
                    exit_code = rezolve_setup.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(calls), 3)

        # Step 1: POST /developer-platform/knowledge-bases
        self.assertEqual(calls[0][0], "https://api.rezolvelabs.com/api/v1/developer-platform/knowledge-bases")
        self.assertEqual(calls[0][1], "POST")
        self.assertEqual(calls[0][2], api_key)

        # Step 2: POST /developer-platform/knowledge-bases/<KB_ID>/documents
        self.assertEqual(calls[1][0], "https://api.rezolvelabs.com/api/v1/developer-platform/knowledge-bases/KB_TEST_123/documents")
        self.assertEqual(calls[1][1], "POST")
        self.assertEqual(calls[1][2], api_key)

        # Step 3: GET /developer-platform/knowledge-bases/<KB_ID>/documents/<DOC_ID>
        self.assertEqual(calls[2][0], "https://api.rezolvelabs.com/api/v1/developer-platform/knowledge-bases/KB_TEST_123/documents/DOC_TEST_456")
        self.assertEqual(calls[2][1], "GET")
        self.assertEqual(calls[2][2], api_key)

        # Verify stdout includes availableFilters and environment export variables
        printed = output_buf.getvalue()
        self.assertIn("availableFilters", printed)
        self.assertIn("category", printed)
        self.assertIn("REZOLVE_KB_ID=KB_TEST_123", printed)


class RezolveCounting(unittest.TestCase):
    def test_success_exhaustive_counts_once(self):
        tools = CountingTools()
        c = make_client(tools)
        with mock.patch(URLOPEN, return_value=resp({"data": {"results": [item()], "hasMore": False}})):
            hits, trunc = c.query_remote(FILTERS)
        self.assertEqual([h["product_id"] for h in hits], ["P1"])
        self.assertFalse(trunc)
        self.assertEqual(tools.searches, 1)
        self.assertEqual(c.searches_used, 1)

    def test_transport_error_falls_back_and_counts_once(self):
        for exc in (
            urllib.error.URLError("down"),
            TimeoutError("slow"),
            ConnectionResetError("reset"),
            urllib.error.HTTPError("u", 500, "boom", {}, None),
        ):
            tools = CountingTools()
            c = make_client(tools)
            with mock.patch(URLOPEN, side_effect=exc):
                hits, trunc = c.query_remote(FILTERS)
            self.assertEqual(tools.searches, 1, type(exc).__name__)
            self.assertEqual(c.searches_used, 1)
            self.assertTrue(all(h["colour"] == "black" for h in hits))

    def test_circuit_breaker_stops_calling_rezolve(self):
        tools = CountingTools()
        c = make_client(tools, rezolve_max_failures=2)
        with mock.patch(URLOPEN, side_effect=urllib.error.URLError("down")) as m:
            for _ in range(5):
                c.reset()
                c.query_remote(FILTERS)
        self.assertEqual(m.call_count, 2)
        self.assertFalse(c.use_rezolve)
        self.assertEqual(tools.searches, 5)  # one count per logical search

    def test_local_search_exception_is_swallowed(self):
        tools = CountingTools(search_error=RuntimeError("boom"))
        c = SearchClient(tools, backend="local")
        hits, trunc = c.query_remote(FILTERS)
        self.assertEqual(hits, [])
        self.assertTrue(trunc)


class MalformedResponses(unittest.TestCase):
    BODIES = {
        "not-json": b"<html>502</html>",
        "list-body": [1, 2, 3],
        "null-body": None,
        "data-not-dict": {"data": "oops"},
        "results-not-list": {"data": {"results": {"a": 1}, "hasMore": False}},
        "no-results-key": {"data": {"hasMore": False}},
        "items-not-dicts": {"data": {"results": ["P1", 7, None], "hasMore": False}},
        "bad-price": {"data": {"results": [item(price="abc")], "hasMore": False}},
        "null-price": {"data": {"results": [item(price=None)], "hasMore": False}},
        "missing-id": {"data": {"results": [{"metadata": {"price": 5}}], "hasMore": False}},
    }

    def test_never_crashes_counts_once_and_is_non_exhaustive(self):
        for name, body in self.BODIES.items():
            tools = CountingTools()
            c = make_client(tools)
            with mock.patch(URLOPEN, return_value=resp(body)):
                hits, trunc = c.query_remote(FILTERS)
            self.assertTrue(trunc, name)
            self.assertEqual(tools.searches, 1, name)
            self.assertEqual(c.searches_used, 1, name)
            self.assertFalse(c.cache_covers(FILTERS), name)

    def test_float_and_string_prices_are_accepted(self):
        for price in (999.0, "999", "999.0", "₹999", "999"):
            tools = CountingTools()
            c = make_client(tools)
            body = {"data": {"results": [item(price=price)], "hasMore": False}}
            with mock.patch(URLOPEN, return_value=resp(body)):
                hits, trunc = c.query_remote(FILTERS)
            self.assertEqual(hits[0]["price"], 999, price)
            self.assertFalse(trunc, price)


class FuzzyResponses(unittest.TestCase):
    def test_missing_has_more_is_non_exhaustive(self):
        c = make_client(CountingTools())
        with mock.patch(URLOPEN, return_value=resp({"data": {"results": [item()]}})):
            _, trunc = c.query_remote(FILTERS)
        self.assertTrue(trunc)

    def test_has_more_true_is_truncated(self):
        c = make_client(CountingTools())
        with mock.patch(URLOPEN, return_value=resp({"data": {"results": [item()], "hasMore": True}})):
            _, trunc = c.query_remote(FILTERS)
        self.assertTrue(trunc)

    def test_full_page_is_truncated_even_if_has_more_false(self):
        c = make_client(CountingTools(), page_size=2)
        body = {"data": {"results": [item("P1"), item("P2")], "hasMore": False}}
        with mock.patch(URLOPEN, return_value=resp(body)):
            _, trunc = c.query_remote(FILTERS)
        self.assertTrue(trunc)

    def test_filter_ignoring_response_is_non_exhaustive(self):
        # Server ignored colour/price: returns a red item and an over-budget item.
        body = {
            "data": {
                "results": [item("P1"), item("P2", colour="red"), item("P3", price=9999)],
                "hasMore": False,
            }
        }
        c = make_client(CountingTools())
        with mock.patch(URLOPEN, return_value=resp(body)):
            hits, trunc = c.query_remote({**FILTERS, "max_price": 2000})
        self.assertTrue(trunc)
        self.assertFalse(c.cache_covers({**FILTERS, "max_price": 2000}))

    def test_fuzzy_single_hit_is_never_committed(self):
        """One non-exhaustive hit must not satisfy CommitPolicy (even in a closing tail)."""
        priors = CatalogPriors()
        state = SlotStateMachine(priors)
        for w in "black Kudova sandals size 8 UK please".split():
            state.update(w)
        self.assertTrue(state.in_closing_tail)
        cands = [dict(item()["metadata"], product_id="P1")]
        for mode in ("conservative", "balanced"):
            pol = CommitPolicy(mode)
            self.assertFalse(pol.should_commit(state, cands, True, priors), mode)

    def test_agent_does_not_commit_on_fuzzy_backend(self):
        """Backend ignores filters and returns exactly one wrong-colour hit, hasMore missing."""
        reqs = [json.loads(l) for l in (ROOT / "DATA" / "dev.jsonl").read_text(encoding="utf-8").splitlines()[:40]]
        body = {"data": {"results": [item("P0001", colour="red")]}}
        env = {"REZOLVE_API_KEY": "k", "REZOLVE_KB_ID": "kb"}
        with mock.patch.dict(os.environ, env), mock.patch(URLOPEN, side_effect=lambda *a, **k: resp(body)):
            res, _ = evaluate.run(lambda t: Agent(t, backend="rezolve"), reqs)
        self.assertEqual(sum(r["wrong_commits"] for r in res), 0)
        self.assertEqual(sum(1 for r in res if r["commits"]), 0)


class AgentEndToEndOnBrokenBackend(unittest.TestCase):
    def run_agent(self, side_effect=None, return_value=None, n=30):
        reqs = [json.loads(l) for l in (ROOT / "DATA" / "dev.jsonl").read_text(encoding="utf-8").splitlines()[:n]]
        env = {"REZOLVE_API_KEY": "k", "REZOLVE_KB_ID": "kb"}
        if side_effect is None:
            side_effect = lambda *a, **k: resp(return_value)  # fresh stream per call
        kw = {"side_effect": side_effect}
        with mock.patch.dict(os.environ, env), mock.patch(URLOPEN, **kw):
            return evaluate.run(lambda t: Agent(t, backend="rezolve"), reqs)[0]

    def test_network_down_degrades_to_local_search(self):
        res = self.run_agent(side_effect=urllib.error.URLError("down"))
        self.assertEqual(sum(r["wrong_commits"] for r in res), 0)
        self.assertGreaterEqual(sum(r["correct"] for r in res) / len(res), 0.95)
        self.assertLessEqual(max(r["wasted"] for r in res), 2)

    def test_unexpected_exception_types_do_not_crash(self):
        for exc in (TypeError("t"), AttributeError("a"), KeyError("k"), ValueError("v"), OSError("o")):
            res = self.run_agent(side_effect=exc, n=10)
            self.assertEqual(len(res), 10)
            self.assertEqual(sum(r["wrong_commits"] for r in res), 0)

    def test_garbage_bodies_do_not_crash(self):
        for body in (b"garbage", {"data": None}, [], {"data": {"results": [None, 3]}}):
            res = self.run_agent(return_value=body, n=10)
            self.assertEqual(len(res), 10)
            self.assertEqual(sum(r["wrong_commits"] for r in res), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
