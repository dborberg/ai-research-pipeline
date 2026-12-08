"""Cluster loading and display metrics for the signal dashboard."""

from __future__ import annotations

import hashlib
from datetime import date

import pandas as pd
import streamlit as st

from app.cluster_schema import normalize_cluster_df
from app.db import get_articles_by_ids, get_cluster_history, get_database_state_token, get_weekly_clusters, save_weekly_clusters
from app.xai_client import get_fast_xai_client
from app.velocity import apply_velocity_metrics, compute_velocity
from run_weekly_pipeline import cluster_articles, get_weekly_articles


def get_db_version() -> str:
    return get_database_state_token()


def safe_float(value, default=0.0):
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def compute_cluster_strength(avg_score, high_signal_ratio, article_count):
    return round(
        (0.5 * avg_score) +
        (0.3 * high_signal_ratio * 10) +
        (0.2 * article_count),
        2,
    )


def generate_theme_id(theme_name, representative_summary=None):
    theme_name = (theme_name or "").strip().lower()
    summary = (representative_summary or "").strip().lower()
    hash_input = f"{theme_name}|{summary}" if summary else theme_name
    return hashlib.md5(hash_input.encode()).hexdigest()[:10]


def prepare_clusters(clusters):
    for cluster in clusters:
        cluster["theme_id"] = str(
            cluster.get("theme_id") or generate_theme_id(
                cluster.get("theme_name"),
                cluster.get("representative_summary"),
            )
        )
        cluster["cluster_strength"] = compute_cluster_strength(
            safe_float(cluster.get("avg_score")),
            safe_float(cluster.get("high_signal_ratio")),
            int(cluster.get("article_count") or len(cluster.get("articles", []))),
        )
    return clusters


def build_cluster_dataframe(clusters, week_start):
    rows = []
    for cluster in clusters:
        avg_score = round(safe_float(cluster.get("avg_score")), 2)
        article_count = int(cluster.get("article_count") or len(cluster.get("articles", [])))
        high_signal_ratio = round(safe_float(cluster.get("high_signal_ratio")), 2)
        cluster_strength = round(
            safe_float(
                cluster.get("cluster_strength"),
                compute_cluster_strength(avg_score, high_signal_ratio, article_count),
            ),
            2,
        )
        signal_quality = round(avg_score * high_signal_ratio, 2)
        velocity = int(cluster.get("velocity") or 0)
        conviction_score = (
            (cluster_strength * 0.5) +
            (signal_quality * 0.3) +
            (max(velocity, 0) * 0.2)
        )
        rows.append(
            {
                "week_start": str(week_start),
                "theme_id": str(cluster.get("theme_id") or generate_theme_id(
                    cluster.get("theme_name"),
                    cluster.get("representative_summary"),
                )),
                "theme_name": str(cluster.get("theme_name") or "Untitled Theme").strip(),
                "theme": str(cluster.get("theme") or ""),
                "avg_score": avg_score,
                "article_count": article_count,
                "high_signal_ratio": high_signal_ratio,
                "cluster_strength": cluster_strength,
                "velocity": velocity,
                "signal_quality": signal_quality,
                "conviction_score": round(conviction_score, 2),
                "investment_relevance": str(cluster.get("investment_relevance") or "").strip(),
                "representative_summary": str(cluster.get("representative_summary") or "").strip(),
                "article_ids": cluster.get("article_ids", []),
                "articles": cluster.get("articles", []),
            }
        )

    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    return frame.sort_values(
        ["conviction_score", "velocity", "cluster_strength"],
        ascending=[False, False, False],
    ).reset_index(drop=True)


def ensure_display_fields(cluster_df):
    if cluster_df is None or cluster_df.empty:
        return cluster_df
    cluster_df = cluster_df.copy()
    if "persistence" not in cluster_df.columns:
        cluster_df["persistence"] = 1
    cluster_df["persistence"] = cluster_df["persistence"].fillna(1).astype(int)
    return cluster_df


def velocity_symbol(value):
    if value > 0:
        return "\u2191"
    if value < 0:
        return "\u2193"
    return "\u2192"


def strength_label(value):
    if value > 8:
        return "High conviction"
    if value > 6:
        return "Watch closely"
    return "Early signal"


@st.cache_data(ttl=300)
def load_articles(week_start, db_version):
    _ = week_start
    _ = db_version
    article_data = get_weekly_articles()
    return article_data.get("articles", [])


@st.cache_data(ttl=300)
def load_articles_by_ids(article_ids, db_version):
    _ = db_version
    return get_articles_by_ids(list(article_ids))


@st.cache_data(ttl=300)
def load_runtime_clusters(week_start, api_key, db_version):
    _ = db_version
    if not api_key:
        raise RuntimeError("XAI_API_KEY must be set to compute runtime clusters.")

    articles = load_articles(week_start, db_version)
    if not articles:
        return build_cluster_dataframe([], week_start)

    client = get_fast_xai_client(api_key)
    clusters = prepare_clusters(cluster_articles(client, articles))
    save_weekly_clusters(week_start, clusters)
    return build_cluster_dataframe(clusters, week_start)


@st.cache_data(ttl=300)
def load_stored_clusters(week_start, db_version):
    _ = db_version
    stored_rows = get_weekly_clusters(week_start)
    if not stored_rows:
        return build_cluster_dataframe([], week_start)
    hydrated_clusters = []
    for row in stored_rows:
        article_ids = tuple(row.get("article_ids", []))
        articles = load_articles_by_ids(article_ids, db_version) if article_ids else []
        hydrated_clusters.append({**dict(row), "articles": articles})
    return build_cluster_dataframe(hydrated_clusters, week_start)


@st.cache_data(ttl=300)
def load_weekly_digest(week_start, digest_type, db_version):
    from app.db import fetch_weekly_digests

    _ = db_version
    rows = fetch_weekly_digests(digest_type=digest_type, limit=12)
    for row in rows:
        if str(row["week_start"]) == str(week_start):
            return row.get("content") or ""
    return ""


def load_clusters(week_start, api_key, db_version):
    _ = api_key
    return load_stored_clusters(week_start, db_version)


def prepare_dashboard_frame(cluster_df, previous_cluster_df):
    cluster_df = normalize_cluster_df(cluster_df)
    velocity_df = compute_velocity(cluster_df, previous_cluster_df)
    cluster_df = apply_velocity_metrics(cluster_df, velocity_df)
    cluster_df = ensure_display_fields(cluster_df)
    if cluster_df.empty:
        return cluster_df, velocity_df
    cluster_df = cluster_df.sort_values(
        ["conviction_score", "velocity", "cluster_strength"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    return cluster_df, velocity_df


def filter_by_theme(cluster_df, selected_theme: str):
    if selected_theme == "All" or cluster_df.empty:
        return cluster_df
    return cluster_df[cluster_df["theme_name"] == selected_theme].reset_index(drop=True)


def theme_summary(cluster_df):
    if cluster_df.empty:
        return cluster_df
    summary = cluster_df.groupby("theme_name", as_index=False).agg(
        total_articles=("article_count", "sum"),
        avg_conviction=("conviction_score", "mean"),
        avg_velocity=("velocity", "mean"),
        strongest_theme=("theme_name", "first"),
    )
    return summary.sort_values(["avg_conviction", "avg_velocity"], ascending=[False, False])


def top_velocity_name(velocity_df) -> str:
    if velocity_df.empty:
        return "No rising theme"
    positive_velocity = velocity_df[velocity_df["velocity"] > 0]
    if positive_velocity.empty:
        return "No rising theme"
    return str(positive_velocity.iloc[0]["theme_name"])


def cluster_history_frame(theme_id: str, limit: int = 12):
    history = get_cluster_history(theme_id, limit=limit)
    if not history:
        return pd.DataFrame()
    history_df = pd.DataFrame([dict(row) for row in history])
    history_df["week_start"] = pd.to_datetime(history_df["week_start"], errors="coerce")
    history_df = history_df.sort_values("week_start")
    history_df["smoothed"] = history_df["article_count"].rolling(2).mean()
    return history_df


def week_pair(current_week: date) -> tuple[date, date]:
    from datetime import timedelta

    return current_week, current_week - timedelta(days=7)
