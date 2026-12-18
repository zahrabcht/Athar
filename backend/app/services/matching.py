"""Stage 4: Version matching, SimHash deduplication, sentence alignment, and version graph."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Iterable
from urllib.parse import urlparse

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import get_settings
from app.schemas import ExtractedSnapshot, VersionGraph, VersionGraphEdge
from app.services.arabic_nlp import (
    normalize_arabic_for_matching,
    normalize_digits,
    split_sentences_with_offsets,
)

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def simhash_hamming_distance(hex_a: str, hex_b: str) -> int:
    """Compute bit-level Hamming distance between two 64-bit hex SimHashes."""
    try:
        a = int(hex_a, 16)
        b = int(hex_b, 16)
    except ValueError:
        return 64
    return (a ^ b).bit_count()


def canonicalize_url(url: str) -> str:
    """Normalize URL scheme/host/trailing slash for exact URL matching."""
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = (parsed.path or "/").rstrip("/") or "/"
    return f"{host}{path}"


def _extract_numeric_tokens(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(normalize_digits(text)))


def _compute_tfidf_similarity(text_a: str, text_b: str) -> float:
    if not text_a.strip() or not text_b.strip():
        return 0.0
    try:
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
        mat = vec.fit_transform([text_a, text_b])
        sim = float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
        return max(0.0, min(1.0, sim))
    except Exception:
        return SequenceMatcher(None, text_a[:4000], text_b[:4000]).ratio()


_EMBEDDING_MODEL = None


def _try_optional_bge_m3_similarity(text_a: str, text_b: str) -> float | None:
    """Use multilingual BGE-M3 embeddings ONLY when explicitly enabled via ATHAR_ENABLE_SEMANTIC_EMBEDDINGS."""
    settings = get_settings()
    if not settings.enable_semantic_embeddings:
        return None
    global _EMBEDDING_MODEL
    try:
        if _EMBEDDING_MODEL is None:
            from sentence_transformers import SentenceTransformer

            _EMBEDDING_MODEL = SentenceTransformer("BAAI/bge-m3")
        embs = _EMBEDDING_MODEL.encode([text_a[:2500], text_b[:2500]], normalize_embeddings=True)
        score = float(embs[0] @ embs[1])
        return max(0.0, min(1.0, score))
    except Exception:
        return None


def compute_snapshot_similarity(snap_a: ExtractedSnapshot, snap_b: ExtractedSnapshot) -> tuple[float, str, bool]:
    """Compute similarity score, method label, and whether snapshots belong to the same story.

    Prevents automatic merging of unrelated articles (e.g. soft-404 redirect or error page).
    """
    norm_a = snap_a.normalized_body_for_matching or normalize_arabic_for_matching(snap_a.title)
    norm_b = snap_b.normalized_body_for_matching or normalize_arabic_for_matching(snap_b.title)

    if not norm_a or not norm_b:
        return 0.0, "empty_content", False

    # Calibrated SimHash similarity (random 64-bit hashes average ~32 bits difference -> 0.0 floor)
    hamming = simhash_hamming_distance(snap_a.simhash, snap_b.simhash)
    simhash_score = max(0.0, 1.0 - (hamming / 28.0))

    tfidf_score = _compute_tfidf_similarity(norm_a, norm_b)
    bge_score = _try_optional_bge_m3_similarity(snap_a.body_text, snap_b.body_text)

    if bge_score is not None:
        combined = round(0.55 * bge_score + 0.35 * tfidf_score + 0.10 * simhash_score, 4)
        method = "bge_m3+tfidf+simhash"
    else:
        combined = round(0.85 * tfidf_score + 0.15 * simhash_score, 4)
        method = "tfidf_char_ngram+simhash"

    # Lexical word overlap guard to prevent unrelated pages on the same URL from merging
    words_a = {w for w in re.findall(r"[\w\u0600-\u06FF]{3,}", norm_a)}
    words_b = {w for w in re.findall(r"[\w\u0600-\u06FF]{3,}", norm_b)}
    word_jaccard = (len(words_a & words_b) / len(words_a | words_b)) if (words_a and words_b) else 0.0

    # Cross-language or close-rewrite check (shared numerals + URL match)
    same_url = canonicalize_url(snap_a.canonical_url or snap_a.original_url) == canonicalize_url(
        snap_b.canonical_url or snap_b.original_url
    )
    nums_a = _extract_numeric_tokens(snap_a.body_text)
    nums_b = _extract_numeric_tokens(snap_b.body_text)
    shared_nums = len(nums_a & nums_b)

    title_norm_a = normalize_arabic_for_matching(snap_a.title)
    title_norm_b = normalize_arabic_for_matching(snap_b.title)
    title_sim = SequenceMatcher(None, title_norm_a, title_norm_b).ratio() if (title_norm_a and title_norm_b) else 0.0

    if snap_a.language != snap_b.language and shared_nums >= 1:
        same_story = combined >= 0.16 or (same_url and shared_nums >= 2)
    else:
        same_story = (
            combined >= 0.32
            or (same_url and tfidf_score >= 0.24 and word_jaccard >= 0.08)
            or (title_sim >= 0.55 and tfidf_score >= 0.18)
        )

    return combined, method, same_story


def align_sentences(
    sentences_a: list[tuple[str, int, int]],
    sentences_b: list[tuple[str, int, int]],
) -> list[tuple[int | None, int | None, float]]:
    """Align sentences between two snapshots using normalized word/character similarity.

    Returns a chronological list of (idx_a, idx_b, similarity) tuples:
    - (i, j, sim): matched or modified sentence pair
    - (i, None, 0.0): sentence deleted from A
    - (None, j, 0.0): sentence added in B
    """
    norm_a = [normalize_arabic_for_matching(s[0]) for s in sentences_a]
    norm_b = [normalize_arabic_for_matching(s[0]) for s in sentences_b]

    matcher = SequenceMatcher(None, norm_a, norm_b, autojunk=False)
    aligned: list[tuple[int | None, int | None, float]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                aligned.append((i1 + offset, j1 + offset, 1.0))
        elif tag == "delete":
            for i in range(i1, i2):
                aligned.append((i, None, 0.0))
        elif tag == "insert":
            for j in range(j1, j2):
                aligned.append((None, j, 0.0))
        elif tag == "replace":
            # Pair similar sentences inside replace block greedily using character ratio
            block_a = list(range(i1, i2))
            block_b = list(range(j1, j2))
            used_b: set[int] = set()
            for ia in block_a:
                best_jb: int | None = None
                best_sim = 0.0
                for jb in block_b:
                    if jb in used_b:
                        continue
                    sim = SequenceMatcher(None, norm_a[ia], norm_b[jb]).ratio()
                    if sim > best_sim:
                        best_sim = sim
                        best_jb = jb
                if best_jb is not None and best_sim >= 0.48:
                    used_b.add(best_jb)
                    aligned.append((ia, best_jb, round(best_sim, 4)))
                else:
                    aligned.append((ia, None, 0.0))
            for jb in block_b:
                if jb not in used_b:
                    aligned.append((None, jb, 0.0))

    return aligned


def build_version_graph(snapshots: Iterable[ExtractedSnapshot]) -> VersionGraph:
    """Build chronological version graph and filter out unrelated / non-article snapshots."""
    ordered = sorted(snapshots, key=lambda s: s.capture_timestamp)
    if not ordered:
        return VersionGraph(nodes=[], edges=[])

    # Anchor on the earliest non-empty snapshot
    anchor = next((s for s in ordered if s.word_count >= 15), ordered[0])
    accepted: list[ExtractedSnapshot] = [anchor]
    rejected_ids: list[str] = []
    notes: list[str] = []
    edges: list[VersionGraphEdge] = []

    for cand in ordered:
        if cand.snapshot_id == anchor.snapshot_id:
            continue
        if cand.word_count < 8:
            rejected_ids.append(cand.snapshot_id)
            notes.append(f"Rejected {cand.snapshot_id}: extracted text too short ({cand.word_count} words).")
            continue

        prev = accepted[-1]
        score, method, same_story = compute_snapshot_similarity(prev, cand)
        if not same_story:
            # Also compare against anchor in case intermediate was partial
            score_anchor, method_anchor, same_anchor = compute_snapshot_similarity(anchor, cand)
            if not same_anchor:
                rejected_ids.append(cand.snapshot_id)
                notes.append(
                    f"Did not merge {cand.snapshot_id} (similarity={score:.2f}): content diverges from story anchor."
                )
                continue
            score, method = score_anchor, method_anchor

        hamming = simhash_hamming_distance(prev.simhash, cand.simhash)
        edge_note = (
            "Near-identical text (SimHash distance <= 3)"
            if hamming <= 3
            else f"Substantive version step (SimHash distance {hamming})"
        )
        edges.append(
            VersionGraphEdge(
                from_snapshot_id=prev.snapshot_id,
                to_snapshot_id=cand.snapshot_id,
                from_timestamp=prev.capture_timestamp,
                to_timestamp=cand.capture_timestamp,
                similarity_score=score,
                same_story=True,
                alignment_method=method,
                notes=edge_note,
            )
        )
        accepted.append(cand)

    return VersionGraph(
        nodes=[s.snapshot_id for s in accepted],
        edges=edges,
        rejected_unrelated_ids=rejected_ids,
        matching_notes=notes,
    )
