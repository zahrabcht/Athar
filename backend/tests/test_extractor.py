"""Tests for HTML extraction, JSON-LD parsing, Wayback toolbar stripping, and date separation."""

from app.schemas import CaptureRecord
from app.services.extractor import extract_article_snapshot


def test_extract_json_ld_and_separate_dates() -> None:
    html = """
    <!doctype html>
    <html lang="ar">
    <head>
      <title>تقرير الصادرات غير النفطية</title>
      <meta property="og:site_name" content="صحيفة الاقتصادية" />
      <link rel="canonical" href="https://news.example.sa/ar/exports" />
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": "ارتفاع الصادرات غير النفطية بنسبة 15%",
        "datePublished": "2024-04-18T09:30:00+03:00",
        "dateModified": "2024-05-02T11:00:00+03:00",
        "publisher": {"@type": "Organization", "name": "الاقتصادية"},
        "author": {"@type": "Person", "name": "سارة الحربي"}
      }
      </script>
    </head>
    <body>
      <!-- BEGIN WAYBACK TOOLBAR INSERT -->
      <div id="wm-ipp-base">Wayback Machine Banner Noise</div>
      <!-- END WAYBACK TOOLBAR INSERT -->
      <article>
        <p>أظهرت البيانات الرسمية ارتفاع الصادرات غير النفطية بنسبة 15% خلال الربع الأول مقارنة بالعام السابق.</p>
        <p>وشمل التقرير الصادرات المباشرة وإعادة التصدير عبر الموانئ السعودية.</p>
      </article>
    </body>
    </html>
    """
    cap = CaptureRecord(
        capture_id="cap_1",
        original_url="https://news.example.sa/ar/exports",
        archive_url="https://web.archive.org/web/20240502140000/https://news.example.sa/ar/exports",
        capture_timestamp="20240502140000",
        capture_iso="2024-05-02T14:00:00+00:00",
    )
    snap = extract_article_snapshot(html, cap)
    assert snap.title == "ارتفاع الصادرات غير النفطية بنسبة 15%"
    assert snap.publication_date == "2024-04-18T09:30:00+03:00"
    assert snap.modification_date == "2024-05-02T11:00:00+03:00"
    assert snap.capture_timestamp == "20240502140000"
    assert snap.publication_date != snap.capture_iso
    assert snap.publisher == "الاقتصادية"
    assert snap.author == "سارة الحربي"
    assert "Wayback Machine Banner Noise" not in snap.body_text
    assert "15%" in snap.body_text
    assert snap.language == "ar"
