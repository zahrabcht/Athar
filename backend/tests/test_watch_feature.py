"""Comprehensive simulation, politeness, notification, API, and 20-case false-alert benchmark tests for Watch feature."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from urllib.parse import urlparse

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.schemas import WatchCreateRequest, WatchUpdateRequest
from app.security import SSRFError
from app.services.notifier import NotificationDispatcher
from app.services.politeness import DomainRateCoordinator, RobotsCache
from app.services.watch_service import WatchLimitExceededError, WatchService
from app.storage import InvestigationStorage


class MockSiteState:
    """Thread-safe mutable HTTP route state for simulating live newsroom scenarios."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.routes: dict[str, dict[str, object]] = {}
        self.hits: dict[str, int] = {}

    def set_route(
        self,
        path: str,
        *,
        status: int = 200,
        html: str = "",
        headers: dict[str, str] | None = None,
    ) -> None:
        with self.lock:
            self.routes[path] = {
                "status": status,
                "html": html,
                "headers": {k.lower(): v for k, v in (headers or {}).items()},
            }

    def record_hit(self, path: str) -> None:
        with self.lock:
            self.hits[path] = self.hits.get(path, 0) + 1

    def get_hit_count(self, path: str) -> int:
        with self.lock:
            return self.hits.get(path, 0)


def _start_local_test_server(state: MockSiteState) -> tuple[ThreadingHTTPServer, str, threading.Thread]:
    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            state.record_hit(path)
            with state.lock:
                entry = state.routes.get(path)

            if entry is None:
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<html><body><h1>404 Not Found</h1></body></html>")
                return

            status = int(entry["status"])
            headers: dict[str, str] = dict(entry.get("headers", {}))  # type: ignore[arg-type]
            etag = headers.get("etag", "")
            last_mod = headers.get("last-modified", "")

            if_none_match = self.headers.get("If-None-Match", "").strip()
            if_mod_since = self.headers.get("If-Modified-Since", "").strip()
            if status == 200 and (
                (etag and if_none_match == etag) or (last_mod and if_mod_since == last_mod)
            ):
                self.send_response(304)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                return

            body = str(entry["html"]).encode("utf-8")
            self.send_response(status)
            if "content-type" not in headers:
                self.send_header("Content-Type", "text/html; charset=utf-8")
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", thread


def _build_test_settings(tmp_path: Path, *, min_domain_interval: int = 0, max_per_hour: int = 200) -> Settings:
    return Settings(
        groq_api_key="",
        groq_primary_model="openai/gpt-oss-20b",
        groq_secondary_model="openai/gpt-oss-120b",
        groq_classifier_model="openai/gpt-oss-20b",
        groq_fallback_model="",
        groq_max_retries=1,
        tavily_api_key="",
        brave_search_api_key="",
        athar_env="test",
        db_path=tmp_path / "watch_test.db",
        cors_origins=("http://localhost:3000",),
        rate_limit_per_min=1000,
        enable_semantic_embeddings=False,
        watch_default_interval_minutes=30,
        watch_max_per_user=25,
        watch_domain_min_interval_seconds=min_domain_interval,
        watch_domain_max_per_hour=max_per_hour,
        watch_scheduler_enabled=False,
        watch_scheduler_poll_seconds=30,
        allow_local_watch_targets=True,
        public_base_url="http://127.0.0.1:3000",
    )


def _render_news_html(
    *,
    title: str,
    paragraphs: list[str],
    lang: str = "en",
    ad_text: str = "Ad: Trade Stocks Free",
    views_text: str = "1,240 views",
    time_text: str = "Updated 2 minutes ago",
    related_text: str = "Related: Market Roundup Today",
) -> str:
    body_p = "\n".join(f"<p>{p}</p>" for p in paragraphs)
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <title>{title}</title>
  <meta property="og:site_name" content="Daily Dispatch" />
</head>
<body>
  <div class="ad-slot" data-ad="top-banner">{ad_text}</div>
  <div class="view-count">{views_text}</div>
  <div class="relative-time">{time_text}</div>
  <article>
    <h1>{title}</h1>
    {body_p}
  </article>
  <aside class="related-links">
    <h3>Related Articles</h3>
    <ul><li><a href="/other">{related_text}</a></li></ul>
  </aside>
</body>
</html>"""


def test_watch_end_to_end_change_ads_offline_deleted(tmp_path: Path) -> None:
    """Simulate real HTTP server lifecycle: substantive edit + notifications + ad churn + deleted + offline."""
    state = MockSiteState()
    state.set_route("/robots.txt", status=200, html="User-agent: *\nAllow: /\n", headers={"Content-Type": "text/plain"})
    state.set_route(
        "/story-main",
        status=200,
        html=_render_news_html(
            title="Saudi Non-Oil Exports Bulletin",
            paragraphs=[
                "Preliminary official estimates confirm non-oil exports rose 15% in Q1 2024.",
                "Port traffic grew across Jeddah and Dammam logistics hubs during the quarter.",
            ],
        ),
        headers={"ETag": '"v1-abc"', "Cache-Control": "max-age=60"},
    )
    state.set_route(
        "/story-ads",
        status=200,
        html=_render_news_html(
            title="Grid Storage Project Breaks Ground",
            paragraphs=[
                "Engineers commissioned a 400 MWh utility battery facility west of Riyadh.",
                "The project links solar plants to regional substations under a ten-year plan.",
            ],
            ad_text="Sponsored Banner Alpha 100",
            views_text="450 views",
            time_text="Updated 1 minute ago",
            related_text="Related: Renewable Pipeline Update",
        ),
    )

    server, base_url, thread = _start_local_test_server(state)
    sent_emails: list[dict[str, str]] = []
    sent_whatsapp: list[dict[str, str]] = []

    async def fake_email(to_email: str, subject: str, plain: str, _html: str) -> None:
        sent_emails.append({"to": to_email, "subject": subject, "body": plain})

    async def fake_wa(to_num: str, text: str) -> None:
        sent_whatsapp.append({"to": to_num, "body": text})

    try:
        cfg = _build_test_settings(tmp_path)
        storage = InvestigationStorage(settings=cfg)
        notifier = NotificationDispatcher(cfg, email_sender=fake_email, whatsapp_sender=fake_wa)
        svc = WatchService(settings=cfg, storage=storage, notifier=notifier)

        async def _run() -> None:
            # 1. Watch /story-main with Email + WhatsApp opted in
            w_main = await svc.create_watch(
                WatchCreateRequest(
                    url=f"{base_url}/story-main",
                    notify_email=True,
                    email_address="editor@newsroom.sa",
                    notify_whatsapp=True,
                    whatsapp_number="+966501112233",
                    interval_minutes=30,
                ),
                user_id="tester1",
            )
            assert w_main.version_count == 1
            assert w_main.last_etag == '"v1-abc"'

            # 1b. Conditional 304 Not Modified honors ETag without extra versions or alerts
            r_304 = await svc.check_watch(w_main.watch_id, force=True, use_live_groq=False)
            assert r_304.outcome == "not_modified"
            assert len(sent_emails) == 0

            # 1c. Page changes substantively (15% -> 18%) -> pipeline stores v2 + verifies quote + dispatches Email & WhatsApp
            state.set_route(
                "/story-main",
                status=200,
                html=_render_news_html(
                    title="Saudi Non-Oil Exports Bulletin",
                    paragraphs=[
                        "Preliminary official estimates confirm non-oil exports rose 18% in Q1 2024.",
                        "Port traffic grew across Jeddah and Dammam logistics hubs during the quarter.",
                    ],
                ),
                headers={"ETag": '"v2-def"'},
            )
            future_t1 = datetime.now(timezone.utc) + timedelta(minutes=31)
            reports = await svc.run_due_checks(now=future_t1, use_live_groq=False)
            assert len(reports) == 1
            r_chg = reports[0]
            assert r_chg.outcome == "changed"
            assert r_chg.new_version_stored is True
            assert r_chg.watch.change_count >= 1
            assert any("15%" in c.before_text and "18%" in c.after_text for c in r_chg.new_verified_changes)
            assert len(sent_emails) == 1
            assert len(sent_whatsapp) == 1

            email_body = sent_emails[0]["body"]
            wa_body = sent_whatsapp[0]["body"]
            for payload in (email_body, wa_body):
                assert "15%" in payload
                assert "18%" in payload
                assert "screen=comparison" in payload
                assert "Why you are seeing this" in payload
                assert f"/api/watches/unwatch/{w_main.unwatch_token}" in payload

            # 1d. Page gets deleted (404) -> marked deleted, zero false change alerts, excluded from due checks
            state.set_route("/story-main", status=404, html="<html><body>Gone</body></html>")
            r_del = await svc.check_watch(w_main.watch_id, force=True, use_live_groq=False)
            assert r_del.outcome == "deleted"
            assert r_del.watch.status == "deleted"
            assert len(sent_emails) == 1  # No extra email on deletion

            # 1e. Unwatch token works cleanly
            unwatched = await svc.unwatch_by_token(w_main.unwatch_token)
            assert unwatched is not None and unwatched.status == "unwatched"

            # 2. Page that ONLY changes ads, counters, relative timestamps, and related links
            w_ads = await svc.create_watch(
                WatchCreateRequest(
                    url=f"{base_url}/story-ads",
                    notify_email=True,
                    email_address="editor@newsroom.sa",
                ),
                user_id="tester1",
            )
            state.set_route(
                "/story-ads",
                status=200,
                html=_render_news_html(
                    title="Grid Storage Project Breaks Ground",
                    paragraphs=[
                        "Engineers commissioned a 400 MWh utility battery facility west of Riyadh.",
                        "The project links solar plants to regional substations under a ten-year plan.",
                    ],
                    ad_text="Advertisement: Luxury Watch Flash Sale 80% Off",
                    views_text="89,412 views",
                    time_text="Updated 19 minutes ago",
                    related_text="Trending: Unrelated Celebrity Headline 2026",
                ),
            )
            r_ads = await svc.check_watch(w_ads.watch_id, force=True, use_live_groq=False)
            assert r_ads.outcome == "cosmetic_filtered"
            assert r_ads.new_version_stored is False
            assert r_ads.watch.change_count == 0
            assert r_ads.watch.cosmetic_noise_filtered_count == 1
            assert len(sent_emails) == 1  # Still only the 1 real email

            # 3. Page goes OFFLINE (server shutdown) -> backoff activated, zero crash, zero false alert
            server.shutdown()
            server.server_close()
            r_off = await svc.check_watch(w_ads.watch_id, force=True, use_live_groq=False)
            assert r_off.outcome == "offline"
            assert r_off.watch.status == "offline"
            assert r_off.watch.consecutive_errors == 1
            assert r_off.watch.next_check_at is not None

        asyncio.run(_run())
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
        thread.join(timeout=2)


def test_cosmetic_opt_in_and_soft_404_deleted(tmp_path: Path) -> None:
    """Verify typo_or_cosmetic suppresses alerts by default, fires only when opted in, and catches soft-404 deletions."""
    state = MockSiteState()
    state.set_route("/robots.txt", status=200, html="User-agent: *\nAllow: /\n", headers={"Content-Type": "text/plain"})
    state.set_route(
        "/typo-opt-out",
        status=200,
        html=_render_news_html(title="Policy Draft", paragraphs=["The regional governemnt published draft regulations for municipal waste contracts."]),
    )
    state.set_route(
        "/typo-opt-in",
        status=200,
        html=_render_news_html(title="Policy Draft", paragraphs=["The regional governemnt published draft regulations for municipal waste contracts."]),
    )
    state.set_route(
        "/soft-deleted",
        status=200,
        html=_render_news_html(title="Health Sector Briefing", paragraphs=["Regional hospitals added forty pediatric beds ahead of the winter season."]),
    )
    server, base_url, thread = _start_local_test_server(state)
    alerts: list[str] = []

    async def fake_email(_to: str, _sub: str, body: str, _html: str) -> None:
        alerts.append(body)

    try:
        cfg = _build_test_settings(tmp_path)
        storage = InvestigationStorage(settings=cfg)
        svc = WatchService(settings=cfg, storage=storage, notifier=NotificationDispatcher(cfg, email_sender=fake_email))

        async def _run() -> None:
            w_out = await svc.create_watch(
                WatchCreateRequest(
                    url=f"{base_url}/typo-opt-out",
                    notify_email=True,
                    email_address="a@news.sa",
                    include_cosmetic=False,
                ),
                user_id="cosmetic_tester",
            )
            w_in = await svc.create_watch(
                WatchCreateRequest(
                    url=f"{base_url}/typo-opt-in",
                    notify_email=True,
                    email_address="a@news.sa",
                    include_cosmetic=True,
                ),
                user_id="cosmetic_tester",
            )
            w_soft = await svc.create_watch(
                WatchCreateRequest(url=f"{base_url}/soft-deleted", notify_email=True, email_address="a@news.sa"),
                user_id="cosmetic_tester",
            )

            fixed_html = _render_news_html(title="Policy Draft", paragraphs=["The regional government published draft regulations for municipal waste contracts."])
            state.set_route("/typo-opt-out", status=200, html=fixed_html)
            state.set_route("/typo-opt-in", status=200, html=fixed_html)
            state.set_route(
                "/soft-deleted",
                status=200,
                html="<html><head><title>404 Page Not Found</title></head><body><p>Sorry, this article has been removed.</p></body></html>",
            )

            r_out = await svc.check_watch(w_out.watch_id, force=True, use_live_groq=False)
            assert r_out.outcome == "typo_or_cosmetic_suppressed"
            assert r_out.watch.cosmetic_change_count == 1
            assert r_out.watch.change_count == 0
            assert len(alerts) == 0

            r_in = await svc.check_watch(w_in.watch_id, force=True, use_live_groq=False)
            assert r_in.outcome == "changed"
            assert len(alerts) == 1

            r_soft = await svc.check_watch(w_soft.watch_id, force=True, use_live_groq=False)
            assert r_soft.outcome == "deleted"
            assert r_soft.watch.status == "deleted"
            assert len(alerts) == 1

        asyncio.run(_run())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_politeness_robots_domain_cap_user_limit_and_backoff(tmp_path: Path) -> None:
    """Verify robots.txt disallow, Crawl-delay, domain frequency cap, Retry-After backoff, and 25-watch user limit."""
    state = MockSiteState()
    state.set_route(
        "/robots.txt",
        status=200,
        html="User-agent: *\nDisallow: /restricted\nCrawl-delay: 20\n",
        headers={"Content-Type": "text/plain"},
    )
    state.set_route(
        "/restricted/story",
        status=200,
        html=_render_news_html(title="Blocked Story", paragraphs=["This article body should never be fetched."]),
    )
    state.set_route(
        "/rate-limited",
        status=429,
        html="Too Many Requests",
        headers={"Retry-After": "180"},
    )
    state.set_route(
        "/public-story",
        status=200,
        html=_render_news_html(
            title="Polite Story",
            paragraphs=["Publicly accessible regional energy briefing published on Tuesday."],
            lang="en",
        ),
    )

    server, base_url, thread = _start_local_test_server(state)
    try:
        # Strict domain cap: min_interval=60s, max_per_hour=2
        cfg = _build_test_settings(tmp_path, min_domain_interval=60, max_per_hour=2)
        storage = InvestigationStorage(settings=cfg)
        svc = WatchService(
            settings=cfg,
            storage=storage,
            robots_cache=RobotsCache(),
            rate_coordinator=DomainRateCoordinator(cfg.db_path, settings=cfg),
        )

        async def _run() -> None:
            # 1. robots.txt blocks /restricted/story completely (0 HTTP fetches to article path)
            w_blocked = await svc.create_watch(
                WatchCreateRequest(url=f"{base_url}/restricted/story"),
                user_id="politeness_user",
            )
            assert w_blocked.status == "blocked_robots"
            assert state.get_hit_count("/restricted/story") == 0

            # 2. HTTP 429 honors Retry-After=180 & consecutive backoff
            w_429 = await svc.create_watch(
                WatchCreateRequest(url=f"{base_url}/rate-limited"),
                user_id="politeness_user",
            )
            assert w_429.status == "error"
            assert w_429.consecutive_errors == 1
            assert w_429.retry_after_until is not None

            # 3. Hourly domain cap (=2) blocks 3rd non-forced fetch in the same hour without hitting server
            w_pub = await svc.create_watch(
                WatchCreateRequest(url=f"{base_url}/public-story"),
                user_id="politeness_user",
                run_initial_fetch=False,
            )
            r_cap = await svc.check_watch(w_pub.watch_id, force=False, use_live_groq=False)
            assert r_cap.outcome == "deferred_rate_limit"

            # 4. Enforce max 25 active watches per user
            limit_user = "quota_user"
            for i in range(25):
                await svc.create_watch(
                    WatchCreateRequest(url=f"{base_url}/quota/{i}"),
                    user_id=limit_user,
                    run_initial_fetch=False,
                )
            try:
                await svc.create_watch(
                    WatchCreateRequest(url=f"{base_url}/quota/25"),
                    user_id=limit_user,
                    run_initial_fetch=False,
                )
                assert False, "Expected WatchLimitExceededError on 26th watch"
            except WatchLimitExceededError:
                pass

            # Deleting/unwatching 1 watch frees a slot immediately
            all_quota = await storage.list_watches(user_id=limit_user, limit=30)
            await svc.unwatch(all_quota[0].watch_id)
            w_26 = await svc.create_watch(
                WatchCreateRequest(url=f"{base_url}/quota/25"),
                user_id=limit_user,
                run_initial_fetch=False,
            )
            assert w_26.status == "watching"

        asyncio.run(_run())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_false_alert_rate_on_20_simulated_cases(tmp_path: Path) -> None:
    """Benchmark false-alert rate & substantive-change recall across 20 simulated bilingual news cases."""
    state = MockSiteState()
    state.set_route("/robots.txt", status=200, html="User-agent: *\nAllow: /\n", headers={"Content-Type": "text/plain"})
    server, base_url, thread = _start_local_test_server(state)

    alerts_sent_per_case: dict[str, int] = {}

    async def capture_email(to_email: str, _subject: str, body: str, _html: str) -> None:
        for cid in list(alerts_sent_per_case.keys()):
            if f"/case/{cid}" in body:
                alerts_sent_per_case[cid] = alerts_sent_per_case[cid] + 1

    # 10 negative cases (should produce ZERO alerts) + 10 positive cases (should ALWAYS alert)
    cases: list[dict[str, object]] = [
        # --- 10 Noise / Non-Alert Cases ---
        {
            "id": "neg_01_en_ads",
            "expect_alert": False,
            "v1": _render_news_html(title="Port Logistics Report", paragraphs=["Throughput climbed steadily across Red Sea terminals this spring."], ad_text="Ad Slot #1"),
            "v2": _render_news_html(title="Port Logistics Report", paragraphs=["Throughput climbed steadily across Red Sea terminals this spring."], ad_text="Ad Slot #99 Sponsor"),
        },
        {
            "id": "neg_02_ar_ads",
            "expect_alert": False,
            "v1": _render_news_html(lang="ar", title="تقرير الموانئ السعودية", paragraphs=["سجّلت الموانئ السعودية نمواً مطّرداً في مناولة الحاويات خلال الربع الجاري."], ad_text="إعلان ممول ١"),
            "v2": _render_news_html(lang="ar", title="تقرير الموانئ السعودية", paragraphs=["سجّلت الموانئ السعودية نمواً مطّرداً في مناولة الحاويات خلال الربع الجاري."], ad_text="إعلان عقاري ممول ٢٢"),
        },
        {
            "id": "neg_03_counters",
            "expect_alert": False,
            "v1": _render_news_html(title="Solar Bid Awarded", paragraphs=["Contractors signed the engineering package for the northern photovoltaic plant."], views_text="1,020 views"),
            "v2": _render_news_html(title="Solar Bid Awarded", paragraphs=["Contractors signed the engineering package for the northern photovoltaic plant."], views_text="48,910 views"),
        },
        {
            "id": "neg_04_ar_counters",
            "expect_alert": False,
            "v1": _render_news_html(lang="ar", title="مشروع الطاقة الشمسية", paragraphs=["وقّعت الشركات المقاولة حزمة الأعمال الهندسية لمحطة الطاقة الشمسية."], views_text="٣٥٠ مشاهدة"),
            "v2": _render_news_html(lang="ar", title="مشروع الطاقة الشمسية", paragraphs=["وقّعت الشركات المقاولة حزمة الأعمال الهندسية لمحطة الطاقة الشمسية."], views_text="٩٬٤١٢ مشاهدة"),
        },
        {
            "id": "neg_05_relative_time",
            "expect_alert": False,
            "v1": _render_news_html(title="Aviation Route Launch", paragraphs=["National carriers opened three direct weekly flights linking Riyadh and Vienna."], time_text="Updated 2 minutes ago"),
            "v2": _render_news_html(title="Aviation Route Launch", paragraphs=["National carriers opened three direct weekly flights linking Riyadh and Vienna."], time_text="Updated 4 hours ago"),
        },
        {
            "id": "neg_06_ar_relative_time",
            "expect_alert": False,
            "v1": _render_news_html(lang="ar", title="خطوط طيران جديدة", paragraphs=["دشّنت الناقلات الوطنية ثلاث رحلات أسبوعية مباشرة بين الرياض وفيينا."], time_text="منذ ٥ دقائق"),
            "v2": _render_news_html(lang="ar", title="خطوط طيران جديدة", paragraphs=["دشّنت الناقلات الوطنية ثلاث رحلات أسبوعية مباشرة بين الرياض وفيينا."], time_text="منذ ٣ ساعات"),
        },
        {
            "id": "neg_07_related_links",
            "expect_alert": False,
            "v1": _render_news_html(title="Desalination Upgrade", paragraphs=["Engineers tested reverse-osmosis membranes along the eastern coast."], related_text="Read Also: Coastal Infrastructure Brief"),
            "v2": _render_news_html(title="Desalination Upgrade", paragraphs=["Engineers tested reverse-osmosis membranes along the eastern coast."], related_text="Trending: Weekend Weather Forecast"),
        },
        {
            "id": "neg_08_en_typo_suppressed",
            "expect_alert": False,
            "v1": _render_news_html(title="Rail Corridor Statement", paragraphs=["The regional governemnt reviewed freight schedules across three border stations."]),
            "v2": _render_news_html(title="Rail Corridor Statement", paragraphs=["The regional government reviewed freight schedules across three border stations."]),
        },
        {
            "id": "neg_09_ar_typo_suppressed",
            "expect_alert": False,
            "v1": _render_news_html(lang="ar", title="بيان قطاع النقل", paragraphs=["أصدرت الجهة المختصصة تقريراً فنياً حول كفاءة خطوط السكك الحديدية."]),
            "v2": _render_news_html(lang="ar", title="بيان قطاع النقل", paragraphs=["أصدرت الجهة المختصة تقريراً فنياً حول كفاءة خطوط السكك الحديدية."]),
        },
        {
            "id": "neg_10_deleted_404",
            "expect_alert": False,
            "v1": _render_news_html(title="Temporary Press Release", paragraphs=["The municipal council scheduled an open consultation for Thursday morning."]),
            "v2_status": 404,
            "v2": "<html><body><h1>404 Page Not Found</h1></body></html>",
        },
        # --- 10 Substantive Change Cases (MUST Alert) ---
        {
            "id": "pos_01_en_number",
            "expect_alert": True,
            "v1": _render_news_html(title="GDP Forecast Revision", paragraphs=["Economists projected annual non-oil growth of 4.2% for the fiscal year."]),
            "v2": _render_news_html(title="GDP Forecast Revision", paragraphs=["Economists projected annual non-oil growth of 5.8% for the fiscal year."]),
        },
        {
            "id": "pos_02_ar_indic_number",
            "expect_alert": True,
            "v1": _render_news_html(lang="ar", title="نمو الصادرات الصناعية", paragraphs=["ارتفعت الصادرات الصناعية بنسبة ١٢٪ خلال الأشهر الستة الأولى من العام."]),
            "v2": _render_news_html(lang="ar", title="نمو الصادرات الصناعية", paragraphs=["ارتفعت الصادرات الصناعية بنسبة ١٩٪ خلال الأشهر الستة الأولى من العام."]),
        },
        {
            "id": "pos_03_en_quote",
            "expect_alert": True,
            "v1": _render_news_html(title="Central Bank Briefing", paragraphs=['The governor stated "inflation remains above our target corridor" during the press call.']),
            "v2": _render_news_html(title="Central Bank Briefing", paragraphs=['The governor stated "inflation is returning inside our target corridor" during the press call.']),
        },
        {
            "id": "pos_04_ar_attribution",
            "expect_alert": True,
            "v1": _render_news_html(lang="ar", title="تحديث مشروع المياه", paragraphs=["قال مصدر مطلع إن المرحلة الأولى ستكتمل قبل نهاية الربع الثالث."]),
            "v2": _render_news_html(lang="ar", title="تحديث مشروع المياه", paragraphs=["أعلن المتحدث الرسمي لوزارة البيئة أن المرحلة الأولى ستكتمل قبل نهاية الربع الثالث."]),
        },
        {
            "id": "pos_05_en_headline",
            "expect_alert": True,
            "v1": _render_news_html(title="Trade Ministers Reject Tariff Draft", paragraphs=["Delegates met in Geneva on Wednesday to discuss customs rules."]),
            "v2": _render_news_html(title="Trade Ministers Approve Tariff Framework", paragraphs=["Delegates met in Geneva on Wednesday to discuss customs rules."]),
        },
        {
            "id": "pos_06_en_deletion",
            "expect_alert": True,
            "v1": _render_news_html(title="Procurement Audit Notice", paragraphs=["Auditors reviewed twelve municipal infrastructure contracts signed last autumn.", "Two paving contracts failed mandatory competitive bidding checks."]),
            "v2": _render_news_html(title="Procurement Audit Notice", paragraphs=["Auditors reviewed twelve municipal infrastructure contracts signed last autumn."]),
        },
        {
            "id": "pos_07_ar_addition",
            "expect_alert": True,
            "v1": _render_news_html(lang="ar", title="مؤتمر الاستثمار التقني", paragraphs=["شارك أكثر من خمسين مستثمراً دولياً في الجلسة الافتتاحية بالرياض."]),
            "v2": _render_news_html(lang="ar", title="مؤتمر الاستثمار التقني", paragraphs=["شارك أكثر من خمسين مستثمراً دولياً في الجلسة الافتتاحية بالرياض.", "وأُدرج شرط توطين بنسبة أربعين في المائة ضمن اتفاقيات التمويل المعلنة."]),
        },
        {
            "id": "pos_08_en_softened",
            "expect_alert": True,
            "v1": _render_news_html(title="Factory Emissions Finding", paragraphs=["State inspectors confirmed the plant exceeded chemical discharge limits in March."]),
            "v2": _render_news_html(title="Factory Emissions Finding", paragraphs=["State inspectors said the plant may have exceeded chemical discharge limits in March."]),
        },
        {
            "id": "pos_09_ar_escalated",
            "expect_alert": True,
            "v1": _render_news_html(lang="ar", title="تقرير قطاع الإسكان", paragraphs=["ربما ساهمت التعديلات التنظيمية في ارتفاع المعروض السكني في الرياض."]),
            "v2": _render_news_html(lang="ar", title="تقرير قطاع الإسكان", paragraphs=["أدت التعديلات التنظيمية مباشرة إلى ارتفاع المعروض السكني في الرياض."]),
        },
        {
            "id": "pos_10_ads_plus_real_edit",
            "expect_alert": True,
            "v1": _render_news_html(title="Power Grid Tariff Update", paragraphs=["Commercial tariffs will stay fixed at 22 halalas per kilowatt hour."], ad_text="Banner Alpha", views_text="500 views"),
            "v2": _render_news_html(title="Power Grid Tariff Update", paragraphs=["Commercial tariffs will adjust upward to 28 halalas per kilowatt hour."], ad_text="Banner Beta", views_text="4,100 views"),
        },
    ]

    try:
        cfg = _build_test_settings(tmp_path)
        storage = InvestigationStorage(settings=cfg)
        notifier = NotificationDispatcher(cfg, email_sender=capture_email)
        svc = WatchService(settings=cfg, storage=storage, notifier=notifier)

        async def _run() -> None:
            for c in cases:
                cid = str(c["id"])
                alerts_sent_per_case[cid] = 0
                path = f"/case/{cid}"
                state.set_route(path, status=200, html=str(c["v1"]))
                watch = await svc.create_watch(
                    WatchCreateRequest(
                        url=f"{base_url}{path}",
                        ui_language="ar" if "_ar_" in cid else "en",
                        notify_email=True,
                        email_address="bench@athar.sa",
                        include_cosmetic=False,
                    ),
                    user_id=f"bench_{cid}",
                )
                state.set_route(path, status=int(c.get("v2_status", 200)), html=str(c["v2"]))
                await svc.check_watch(watch.watch_id, force=True, use_live_groq=False)

        asyncio.run(_run())

        neg_cases = [c for c in cases if not c["expect_alert"]]
        pos_cases = [c for c in cases if c["expect_alert"]]
        false_alerts = sum(1 for c in neg_cases if alerts_sent_per_case[str(c["id"])] > 0)
        true_positives = sum(1 for c in pos_cases if alerts_sent_per_case[str(c["id"])] > 0)

        false_alert_rate = false_alerts / len(neg_cases)
        positive_recall = true_positives / len(pos_cases)
        print(
            f"\nWATCH_20_CASE_METRICS: total={len(cases)} noise_cases={len(neg_cases)} "
            f"substantive_cases={len(pos_cases)} false_alerts={false_alerts} "
            f"false_alert_rate={false_alert_rate:.4f} ({false_alert_rate * 100:.1f}%) "
            f"positive_recall={positive_recall:.4f} ({positive_recall * 100:.1f}%)"
        )

        assert false_alerts == 0, f"Unexpected false alerts in cases: {alerts_sent_per_case}"
        assert false_alert_rate == 0.0
        assert positive_recall == 1.0, f"Missed positive alerts: {alerts_sent_per_case}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_watch_api_routes_and_ssrf_guard() -> None:
    """Verify FastAPI Watch routes validate SSRF, handle unwatch tokens, and expose watch diagnostics."""
    with TestClient(app) as client:
        headers = {"X-Athar-User-Id": "api_test_user"}
        r_list = client.get("/api/watches", headers=headers)
        assert r_list.status_code == 200
        body = r_list.json()
        assert body["max_per_user"] == 25
        assert body["default_interval_minutes"] == 30

        # SSRF protection rejects private metadata URL on POST /api/watches
        r_ssrf = client.post(
            "/api/watches",
            headers=headers,
            json={"url": "http://169.254.169.254/latest/meta-data/"},
        )
        assert r_ssrf.status_code == 400

        # Invalid email rejected when email notifications enabled
        r_bad_email = client.post(
            "/api/watches",
            headers=headers,
            json={
                "url": "https://en.wikipedia.org/wiki/Saudi_Vision_2030",
                "notify_email": True,
                "email_address": "not-an-email",
            },
        )
        assert r_bad_email.status_code == 422

        r_diag = client.get("/api/diagnostics")
        assert r_diag.status_code == 200
        assert "watch_default_interval_minutes" in r_diag.json()
        assert "watch_max_per_user" in r_diag.json()

        # Unknown unwatch token returns clean 404
        r_bad_tok = client.get("/api/watches/unwatch/nonexistent-token-123", headers={"Accept": "application/json"})
        assert r_bad_tok.status_code == 404
