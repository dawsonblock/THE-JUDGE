"""Adapter for Federal Court of Canada HTML decision pages.

Handles source key: ``federal_court_canada``
Parser key: ``federal_court_html``
Creates: ``ReviewItem`` records only
Authority: ``official_court_record``

Validated against live site (2026-05-06):
- The decisions page uses an iframe; the actual content is at
  ``{base_url}?iframe=true``
- Decision links are ``<a href="/fc-cf/decisions/en/item/NNNNN/index.do">``
- Each ``<h3>`` contains: ``CaseName-NeutralCitation-Date``
- English decisions use ``/en/item/``, French use ``/fr/item/``

Evidence contract: every run() call that fetches data must set
    result.raw_snapshot_bytes, result.fetch_http_status,
    result.fetch_content_type, and result.fetch_url.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.ingestion.adapters import (
    CanadianSourceAdapter,
    CreatedReviewItem,
    IngestionResult,
    ParsedRecord,
)
from app.ingestion.source_rules import check_domain_allowed, check_record_type_allowed

logger = logging.getLogger(__name__)

_RECORD_TYPE = "ReviewItem"

# Base URL for the Federal Court decisions iframe content.
_FC_IFRAME_PATH = "/fc-cf/en/0/ann.do?iframe=true"
_FC_BASE = "https://decisions.fct-cf.gc.ca"

# Regex to parse the h3 title: "CaseName-NeutralCitation-Date"
# e.g. "Mokrycke v. Canada (Attorney General)-2026 FC 597-2026-05-05"
_H3_PATTERN = re.compile(
    r"^(?P<case_name>.+?)-(?P<citation>\d{4}\s+(?:FC|CF)\s+\d+)-(?P<date>\d{4}-\d{2}-\d{2})$"
)


class FederalCourtHtmlAdapter(CanadianSourceAdapter):
    """Scrape Federal Court of Canada decision index for ReviewItem candidates.

    The Federal Court publishes decisions through a bilingual web interface.
    The main page uses an iframe; this adapter fetches the iframe content
    directly, extracts English decision links and metadata, and produces
    ``ReviewItem`` records for human review.

    All records require manual review (``requires_manual_review: true``).

    Validated structure (2026-05-06):
    - Iframe URL: ``https://decisions.fct-cf.gc.ca/fc-cf/en/0/ann.do?iframe=true``
    - Decision links: ``<a href="/fc-cf/decisions/en/item/NNNNN/index.do">``
    - Heading: ``<h3>CaseName-NeutralCitation-Date</h3>``
    """

    def __init__(
        self,
        source_key: str,
        base_url: str,
        allowed_domains_json: str | None = None,
        public_record_authority: str | None = None,
    ) -> None:
        self._source_key = source_key
        self._base_url = base_url
        self._allowed_domains_json = (
            allowed_domains_json or '["decisions.fct-cf.gc.ca", "fct-cf.gc.ca"]'
        )
        self._public_record_authority = public_record_authority
        # Evidence snapshot fields — populated during fetch().
        self._raw_bytes: bytes | None = None
        self._fetch_http_status: int | None = None
        self._fetch_content_type: str | None = None
        self._fetch_url: str | None = None

    def _build_iframe_url(self) -> str:
        """Return the iframe content URL for the Federal Court decisions."""
        # Allow base_url override; default to the validated iframe endpoint.
        if self._base_url and "iframe=true" in self._base_url:
            return self._base_url
        return _FC_BASE + _FC_IFRAME_PATH

    def _parse_index(self, html: str) -> list[dict[str, Any]]:
        """Extract English decision entries from the Federal Court iframe HTML.

        Looks for ``<a href="/fc-cf/decisions/en/item/NNNNN/index.do">`` links
        and pairs them with the sibling ``<h3>`` heading for metadata.
        """
        soup = BeautifulSoup(html, "html.parser")
        items: list[dict[str, Any]] = []

        for link in soup.find_all("a", href=True):
            href = str(link["href"])
            # Only English decisions (/en/item/)
            if "/decisions/en/item/" not in href:
                continue
            full_url = (
                href if href.startswith("http") else _FC_BASE + href
            )
            headline = link.get_text(strip=True)
            if not headline:
                continue

            # Try to find the sibling h3 for neutral citation and date.
            neutral_citation: str | None = None
            date: str | None = None
            h3 = link.find_parent("h3") or link.find_next("h3")
            if h3:
                h3_text = h3.get_text(strip=True)
                m = _H3_PATTERN.match(h3_text)
                if m:
                    neutral_citation = m.group("citation")
                    date = m.group("date")

            items.append(
                {
                    "url": full_url,
                    "headline": headline,
                    "neutral_citation": neutral_citation,
                    "date": date,
                }
            )
        return items

    def fetch(self) -> list[dict[str, Any]]:
        iframe_url = self._build_iframe_url()
        violation = check_domain_allowed(iframe_url, self._allowed_domains_json)
        if violation:
            logger.warning(
                "Domain check failed for %s: %s", self._source_key, violation.detail
            )
            return []
        try:
            with httpx.Client(
                timeout=30, headers={"User-Agent": "JudgeTracker-Research/1.0"}
            ) as client:
                resp = client.get(iframe_url)
                resp.raise_for_status()
            # Preserve raw evidence bytes for snapshot contract.
            self._raw_bytes = resp.content
            self._fetch_http_status = resp.status_code
            self._fetch_content_type = resp.headers.get("content-type", "text/html")
            self._fetch_url = str(resp.url)
            return self._parse_index(resp.text)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to fetch %s: %s", self._source_key, exc)
            return []

    def parse(self, raw: list[dict[str, Any]]) -> list[ParsedRecord]:
        records: list[ParsedRecord] = []
        for item in raw:
            url = item.get("url", "")
            violation = check_record_type_allowed(
                _RECORD_TYPE,
                self._public_record_authority,
                f'["{_RECORD_TYPE}"]',
            )
            if violation:
                continue
            url_violation = check_domain_allowed(url, self._allowed_domains_json)
            if url_violation:
                continue
            records.append(
                ParsedRecord(
                    source_name=self._source_key,
                    source_key=self._source_key,
                    record_type=_RECORD_TYPE,
                    external_id=url or None,
                    payload={
                        "headline": item.get("headline"),
                        "url": url,
                        "neutral_citation": item.get("neutral_citation"),
                        "date": item.get("date"),
                    },
                    source_url=url,
                )
            )
        return records

    def run(self) -> IngestionResult:
        result = IngestionResult(source_key=self._source_key)
        try:
            raw = self.fetch()
            result.records_fetched = len(raw)
            # Propagate evidence snapshot fields.
            result.raw_snapshot_bytes = self._raw_bytes
            result.fetch_http_status = self._fetch_http_status
            result.fetch_content_type = self._fetch_content_type
            result.fetch_url = self._fetch_url
            parsed = self.parse(raw)
            result.records_skipped = len(raw) - len(parsed)
            for p in parsed:
                result.review_items.append(
                    CreatedReviewItem(
                        source_key=p.source_key,
                        headline=p.payload.get("headline"),
                        url=p.source_url,
                        extracted_text=p.payload.get("neutral_citation"),
                        confidence_score=0.9,
                        payload=p.payload,
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error in %s adapter", self._source_key)
            result.errors.append(str(exc))
        return result
