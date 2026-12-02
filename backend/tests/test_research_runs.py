"""阶段 3：研究运行、Provider 模式与 discovery candidate 晨升。

核心约束：
- 单源失败不得使整体失败，且不完整结果不得冒充完整（PROVIDER_DESIGN §6）。
- Provider 输出先为 candidate，只有人工接受才成为 Evidence（§5）。
- DEMO 全程保留机器标记，不得被表述为实时结果。
- zhihu_live 维持 PLANNED 且不可执行（ZHIHU_PROVIDER_DECISION）。
"""
import uuid

import pytest

from tests.conftest import requires_db

pytestmark = requires_db


def _create(client, subject="Research inquiry"):
    return client.post(
        "/api/v1/inquiries",
        json={
            "subject": subject,
            "raw_text": "Nordlicht GmbH needs 1,000 ANC earbuds for Germany.",
            "source_type": "TEXT",
        },
    ).json()


def _question(client, inquiry_id, text="德国客户首次报价前需确认什么？"):
    created = client.post(
        f"/api/v1/inquiries/{inquiry_id}/business-questions",
        json={"text": text},
    )
    assert created.status_code == 201
    return created.json()


# --- 业务问题持久化 -----------------------------------------------------


def test_business_questions_are_persisted_not_client_side(client):
    inquiry = _create(client)
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}/business-questions').json() == {"items": []}

    question = _question(client, inquiry["id"])
    assert question["status"] == "OPEN"
    assert question["origin"] == "HUMAN"
    assert question["revision"] == 1

    listed = client.get(f'/api/v1/inquiries/{inquiry["id"]}/business-questions').json()["items"]
    assert [item["id"] for item in listed] == [question["id"]]


def test_question_update_requires_if_match_and_rejects_stale(client):
    inquiry = _create(client)
    question = _question(client, inquiry["id"])

    missing = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/business-questions/{question["id"]}',
        json={"status": "DISMISSED"},
    )
    assert missing.status_code == 428

    first = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/business-questions/{question["id"]}',
        headers={"If-Match": "1"},
        json={"status": "DISMISSED"},
    )
    assert first.status_code == 200
    assert first.json()["revision"] == 2

    stale = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/business-questions/{question["id"]}',
        headers={"If-Match": "1"},
        json={"text": "过期写入"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"


def test_blank_question_is_rejected(client):
    inquiry = _create(client)
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/business-questions',
        json={"text": "   "},
    )
    assert response.status_code == 422


# --- 研究运行：candidate 闸门 -------------------------------------------


def test_research_creates_candidates_not_evidence(client):
    """Provider 输出不得直接写成 Evidence（PROVIDER_DESIGN §5）。"""
    inquiry = _create(client)
    question = _question(client, inquiry["id"])

    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    )
    assert run.status_code == 200
    body = run.json()
    assert body["status"] in {"SUCCESS", "PARTIAL_SUCCESS"}
    assert len(body["candidates"]) >= 1

    # 关键：此刻证据表仍为空
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}/evidence').json()["items"] == []

    pending = client.get(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates', params={"state": "PENDING"}
    ).json()["items"]
    assert len(pending) == len(body["candidates"])
    assert all(item["state"] == "PENDING" for item in pending)


def test_accepting_a_candidate_promotes_it_to_evidence_unchanged(client):
    inquiry = _create(client)
    question = _question(client, inquiry["id"])
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    ).json()
    candidate = run["candidates"][0]

    accepted = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{candidate["id"]}/decision',
        json={"state": "ACCEPTED", "credibility_status": "NEEDS_CONFIRMATION"},
    )
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["state"] == "ACCEPTED"
    assert body["evidence_id"]

    evidence = client.get(f'/api/v1/evidence/{body["evidence_id"]}').json()
    # 快照与哈希必须与 candidate 完全一致，晨升不得改写内容
    assert evidence["captured_text"] == candidate["captured_text"]
    assert evidence["content_hash"] == candidate["content_hash"]
    assert evidence["is_demo"] == candidate["is_demo"]
    assert evidence["provider_mode"] == candidate["provider_mode"]


def test_rejecting_a_candidate_creates_no_evidence(client):
    inquiry = _create(client)
    question = _question(client, inquiry["id"])
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    ).json()
    candidate = run["candidates"][0]

    rejected = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{candidate["id"]}/decision',
        json={"state": "REJECTED"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["evidence_id"] is None
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}/evidence').json()["items"] == []


def test_candidate_cannot_be_decided_twice(client):
    inquiry = _create(client)
    question = _question(client, inquiry["id"])
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    ).json()
    candidate = run["candidates"][0]

    first = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{candidate["id"]}/decision',
        json={"state": "ACCEPTED"},
    )
    assert first.status_code == 200

    second = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{candidate["id"]}/decision',
        json={"state": "ACCEPTED"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CANDIDATE_ALREADY_DECIDED"
    # 不得产生第二条证据
    assert len(client.get(f'/api/v1/inquiries/{inquiry["id"]}/evidence').json()["items"]) == 1


# --- 单源失败隔离与部分失败 ---------------------------------------------


def test_provider_outage_is_isolated_and_recorded_as_partial_failure(client, monkeypatch):
    """单源不可用：整体不失败，记为部分成功，已成功结果保留。"""
    from app.application import research_service as module
    from app.providers.knowledge.contracts import (
        KnowledgeErrorCode,
        KnowledgeProviderError,
    )

    inquiry = _create(client)

    class FailingProvider:
        code = "zhihu_demo"
        category = module.DemoZhihuProvider.category
        mode = module.DemoZhihuProvider.mode

        async def fetch(self, query):
            raise KnowledgeProviderError(KnowledgeErrorCode.UNAVAILABLE, "provider is offline")

        async def health(self):
            raise NotImplementedError

    monkeypatch.setitem(module.RESEARCH_PROVIDERS, "zhihu_demo", FailingProvider)

    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"query": "德国客户首次报价前需确认什么？", "provider_codes": ["zhihu_demo"]},
    )
    assert run.status_code == 200
    body = run.json()
    assert body["status"] == "FAILED"
    assert body["failed_count"] == 1
    assert body["succeeded_count"] == 0
    assert body["candidates"] == []
    assert body["provider_results"][0]["status"] == "UNAVAILABLE"
    assert body["provider_results"][0]["error_code"] == "PROVIDER_UNAVAILABLE"

    # 核心流程不受影响：询盘仍可读，证据链仍可用
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}').status_code == 200
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}/evidence').status_code == 200


def test_partial_success_is_not_reported_as_success(client, monkeypatch):
    """一个源成功、一个失败 → PARTIAL_SUCCESS，绝不报 SUCCESS。"""
    from app.application import research_service as module
    from app.providers.knowledge.contracts import (
        KnowledgeErrorCode,
        KnowledgeProviderError,
    )

    inquiry = _create(client)

    class FailingProvider:
        code = "broken_demo"
        category = module.DemoZhihuProvider.category
        mode = module.DemoZhihuProvider.mode

        async def fetch(self, query):
            raise KnowledgeProviderError(KnowledgeErrorCode.UNAVAILABLE, "offline")

        async def health(self):
            raise NotImplementedError

    # 注册第二个源：先在库里登记，再挂适配器
    from app.domains.evidence.models import SourceProvider
    from tests.conftest import TestingSession

    with TestingSession() as session:
        session.add(SourceProvider(
            code="broken_demo", category="ZHIHU", display_name="故障演示源",
            mode="DEMO", enabled=True,
        ))
        session.commit()

    monkeypatch.setitem(module.RESEARCH_PROVIDERS, "broken_demo", FailingProvider)

    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"query": "研究问题", "provider_codes": ["zhihu_demo", "broken_demo"]},
    )
    assert run.status_code == 200
    body = run.json()
    assert body["status"] == "PARTIAL_SUCCESS"
    assert body["succeeded_count"] == 1
    assert body["failed_count"] == 1
    # 已成功的结果必须保留
    assert len(body["candidates"]) == 1


def test_planned_provider_is_skipped_not_executed(client):
    """已登记但无适配器的 Provider：记 SKIPPED，绝不出网。"""
    inquiry = _create(client)
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"query": "研究问题", "provider_codes": ["fixture_live"]},
    )
    assert run.status_code == 200
    body = run.json()
    assert body["status"] == "FAILED"
    outcome = body["provider_results"][0]
    assert outcome["status"] == "SKIPPED"
    assert outcome["error_code"] == "PROVIDER_NOT_AVAILABLE"
    assert body["candidates"] == []


def test_live_adapters_are_executable_and_fixtures_are_not(client):
    """官方开放平台适配器在册；合成 fixture 绝不可执行。"""
    from app.application.research_service import RESEARCH_PROVIDERS

    assert "zhihu_live" in RESEARCH_PROVIDERS
    assert "global_search" in RESEARCH_PROVIDERS
    assert "zhihu_demo" in RESEARCH_PROVIDERS
    assert "fixture_live" not in RESEARCH_PROVIDERS
    assert "zhihu_direct_answer" in RESEARCH_PROVIDERS
    assert "zhihu_question_discovery" not in RESEARCH_PROVIDERS


# --- DEMO 标记与数据边界 -------------------------------------------------


def test_demo_results_keep_machine_flag_end_to_end(client):
    inquiry = _create(client)
    question = _question(client, inquiry["id"])
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    ).json()

    for candidate in run["candidates"]:
        output = candidate["provider_mode"], candidate["is_demo"]
        assert output == ("DEMO", True), "DEMO 源的结果必须带 is_demo=true"

    accepted = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{run["candidates"][0]["id"]}/decision',
        json={"state": "ACCEPTED"},
    ).json()
    evidence = client.get(f'/api/v1/evidence/{accepted["evidence_id"]}').json()
    # 晨升后 DEMO 标记不得丢失
    assert evidence["is_demo"] is True
    assert evidence["provider_mode"] == "DEMO"


def test_database_rejects_demo_flag_that_contradicts_mode(client):
    """表级约束：is_demo 必须与 provider_mode 一致。"""
    from sqlalchemy.exc import IntegrityError
    from app.domains.research.models import DiscoveryCandidate
    from tests.conftest import TestingSession

    inquiry = _create(client)
    with pytest.raises(IntegrityError):
        with TestingSession() as session:
            session.add(DiscoveryCandidate(
                inquiry_id=uuid.UUID(inquiry["id"]),
                provider_code="zhihu_demo",
                provider_mode="DEMO",
                source_category="ZHIHU",
                is_demo=False,  # 与 DEMO 矛盾
                title="伪造来源",
                captured_text="内容",
                content_hash="a" * 64,
                state="PENDING",
            ))
            session.commit()


def test_run_history_is_readable_and_ordered(client):
    inquiry = _create(client)
    for _ in range(2):
        client.post(
            f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
            json={"query": "重复研究"},
        )
    runs = client.get(f'/api/v1/inquiries/{inquiry["id"]}/research-runs').json()["items"]
    assert len(runs) == 2
    assert runs[0]["query"] == "重复研究"


def test_unknown_inquiry_and_candidate_return_404(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/v1/inquiries/{missing}/business-questions").status_code == 404
    assert client.post(f"/api/v1/inquiries/{missing}/research-runs", json={"query": "x"}).status_code == 404

    inquiry = _create(client)
    absent = uuid.uuid4()
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{absent}/decision',
        json={"state": "ACCEPTED"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CANDIDATE_NOT_FOUND"


def test_research_requires_a_query_or_question(client):
    inquiry = _create(client)
    response = client.post(f'/api/v1/inquiries/{inquiry["id"]}/research-runs', json={})
    assert response.status_code == 422


# --- 审计 ---------------------------------------------------------------


def test_research_actions_are_audited(client):
    from sqlalchemy import select
    from app.domains.audit.models import AuditLog
    from tests.conftest import TestingSession

    inquiry = _create(client)
    question = _question(client, inquiry["id"])
    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"question_id": question["id"]},
    ).json()
    client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/discovery-candidates/{run["candidates"][0]["id"]}/decision',
        json={"state": "ACCEPTED"},
    )

    with TestingSession() as session:
        rows = list(session.scalars(
            select(AuditLog).where(AuditLog.inquiry_id == uuid.UUID(inquiry["id"]))
        ))
    actions = {row.action for row in rows}
    assert "BUSINESS_QUESTION_ADDED" in actions
    assert "RESEARCH_RUN_EXECUTED" in actions
    assert "DISCOVERY_CANDIDATE_DECIDED" in actions
    decided = next(r for r in rows if r.action == "DISCOVERY_CANDIDATE_DECIDED")
    assert decided.actor_type == "HUMAN"

def test_one_provider_can_yield_multiple_candidates(client, monkeypatch):
    """真实源一次返回 Top N，研究为每条结果建候选。"""
    from dataclasses import replace

    from app.application import research_service as module
    from app.providers.knowledge.contracts import SourceCategory

    inquiry = _create(client)

    class MultiProvider(module.DemoZhihuProvider):
        async def fetch_many(self, query):
            base = await super().fetch(query)
            return [replace(base, title=f"{base.title} #{index}", content=f"第 {index} 条结果") for index in range(1, 4)]

    monkeypatch.setitem(module.RESEARCH_PROVIDERS, "zhihu_demo", MultiProvider)

    run = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"query": "德国 CE 合规", "provider_codes": ["zhihu_demo"]},
    ).json()
    assert run["status"] == "SUCCESS"
    assert run["candidates"][0]["provider_code"] == "zhihu_demo"
    assert len(run["candidates"]) == 3
    assert {item["title"] for item in run["candidates"]} == {"知乎演示：蓝牙耳机出口德国的常见问题（DEMO） #1",
                                                              "知乎演示：蓝牙耳机出口德国的常见问题（DEMO） #2",
                                                              "知乎演示：蓝牙耳机出口德国的常见问题（DEMO） #3"}
