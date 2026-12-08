"""Signal dashboard: stored clusters, optional runtime clustering, and weekly outputs."""

from __future__ import annotations

import streamlit as st

from app.command_center.clusters import (
    cluster_history_frame,
    filter_by_theme,
    load_runtime_clusters,
    load_stored_clusters,
    load_weekly_digest,
    prepare_dashboard_frame,
    strength_label,
    theme_summary,
    top_velocity_name,
    velocity_symbol,
    week_pair,
)
from app.command_center.constants import API_KEY_MISSING_MESSAGE
from app.command_center.ui_state import restore_widget_value, save_ui_state
from app.reporting import get_week_start

try:
    from plotly import express as px
except ImportError:  # pragma: no cover - optional dependency
    px = None


def _render_strength_badge(column, cluster_strength):
    label = strength_label(cluster_strength)
    if cluster_strength > 8:
        column.success(label)
    elif cluster_strength > 6:
        column.warning(label)
    else:
        column.info(label)


def render_top_clusters(cluster_df, velocity_df):
    st.subheader("Top Themes By Conviction")
    if cluster_df.empty:
        st.info("No clusters were generated for the selected week.")
        return

    velocity_lookup = velocity_df.set_index("theme_id")["velocity"].to_dict() if not velocity_df.empty else {}
    top_clusters = cluster_df.head(5)
    columns = st.columns(5)
    for column, (_, row) in zip(columns, top_clusters.iterrows()):
        velocity = int(velocity_lookup.get(row["theme_id"], 0))
        delta_text = f"{velocity_symbol(velocity)} {velocity:+d} vs prior week"
        column.metric("Cluster Strength", f"{row['cluster_strength']:.2f}", delta_text)
        column.markdown(f"**{row['theme_name']}**")
        column.caption(f"Persistence: {int(row.get('persistence', 1))} weeks")
        column.caption(f"Signal Quality: {row['signal_quality']:.2f}")
        column.caption(f"Avg Score: {row['avg_score']:.2f}")
        column.caption(f"Articles: {int(row['article_count'])}")
        _render_strength_badge(column, row["cluster_strength"])


def render_attention_section(cluster_df, velocity_df):
    st.subheader("Where PMs Should Focus")
    if cluster_df.empty or velocity_df.empty:
        st.info("No cluster momentum data is available yet.")
        return

    attention_df = cluster_df[cluster_df["conviction_score"] > 6].sort_values(
        ["conviction_score", "velocity", "cluster_strength"],
        ascending=[False, False, False],
    ).head(5)
    if attention_df.empty:
        st.info("No themes currently clear the conviction threshold.")
        return

    for _, row in attention_df.iterrows():
        st.markdown(f"### {row['theme_name']}")
        st.caption(f"Theme: {row['theme']}")
        st.write(row["investment_relevance"] or "No investment relevance summary was generated.")
        st.caption(
            f"Conviction: {row['conviction_score']:.2f} | "
            f"Velocity: {int(row['velocity']):+d} | "
            f"Persistence: {int(row.get('persistence', 1))} weeks | "
            f"Strength: {row['cluster_strength']:.2f}"
        )


def render_signal_buckets(cluster_df):
    if cluster_df.empty:
        return

    conviction_median = cluster_df["conviction_score"].median()
    structural = cluster_df[
        (cluster_df["persistence"] >= 3) &
        (cluster_df["conviction_score"] >= conviction_median)
    ].head(3)
    rising = cluster_df[cluster_df["velocity"] > 0].head(3)
    breaking_down = cluster_df[cluster_df["velocity"] < 0].sort_values("velocity").head(3)
    bucket_columns = st.columns(3)
    buckets = [
        ("Structural Winners", structural, "No structural winners are standing out yet."),
        ("Rising Themes", rising, "No rising themes are breaking out yet."),
        ("Breaking Down", breaking_down, "No themes are clearly breaking down this week."),
    ]
    for column, (title, bucket_df, empty_message) in zip(bucket_columns, buckets):
        column.markdown(f"**{title}**")
        if bucket_df.empty:
            column.caption(empty_message)
            continue
        for _, row in bucket_df.iterrows():
            column.markdown(f"**{row['theme_name']}**")
            column.caption(
                f"Conviction {row['conviction_score']:.2f} | "
                f"{velocity_symbol(int(row['velocity']))} {int(row['velocity']):+d} | "
                f"{int(row.get('persistence', 1))} weeks"
            )


def render_trend_chart(theme_id, limit=12):
    st.markdown("**Trend Chart**")
    history_df = cluster_history_frame(theme_id, limit=limit)
    if history_df.empty:
        st.info("Not enough history is available for this theme yet.")
        return
    if px is not None:
        chart = px.line(
            history_df,
            x="week_start",
            y=["article_count", "smoothed"],
            markers=True,
            title="Theme Momentum (Smoothed)",
        )
        chart.update_layout(height=280, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(chart, use_container_width=True)
    else:
        st.dataframe(
            history_df[["week_start", "article_count", "avg_score", "high_signal_ratio"]],
            use_container_width=True,
            hide_index=True,
        )


def render_theme_explorer(cluster_df, velocity_df):
    st.subheader("Theme Explorer")
    if cluster_df.empty:
        st.info("No theme data is available.")
        return

    selected_theme = st.selectbox("Theme", cluster_df["theme_name"].tolist())
    selected_row = cluster_df[cluster_df["theme_name"] == selected_theme].iloc[0]
    velocity_lookup = velocity_df.set_index("theme_id")["velocity"].to_dict() if not velocity_df.empty else {}
    velocity = int(velocity_lookup.get(selected_row["theme_id"], 0))
    metric_columns = st.columns(4)
    metric_columns[0].metric("Average Score", f"{selected_row['avg_score']:.2f}")
    metric_columns[1].metric("Article Count", int(selected_row["article_count"]))
    metric_columns[2].metric("Persistence", f"{int(selected_row.get('persistence', 1))} weeks")
    metric_columns[3].metric(
        "Signal Quality",
        f"{selected_row['signal_quality']:.2f}",
        f"{velocity_symbol(velocity)} {velocity:+d}",
    )
    st.markdown("**Investment Relevance**")
    st.write(selected_row["investment_relevance"] or "No investment relevance summary was generated.")
    if selected_row["representative_summary"]:
        st.markdown("**Cluster Summary**")
        st.write(selected_row["representative_summary"])
    trend_window = st.selectbox("Trend Window", [4, 8, 12], index=1)
    render_trend_chart(selected_row["theme_id"], trend_window)
    st.markdown("**Top Articles**")
    articles = selected_row["articles"][:5]
    if not articles:
        st.info("No stored articles were found for this cluster.")
        return
    for article in articles:
        title = article.get("title") or "Untitled Article"
        source = article.get("source") or "Unknown Source"
        summary = article.get("summary") or "No summary available."
        st.markdown(f"**{title}**")
        st.caption(source)
        st.write(summary)


def render_signal_velocity(velocity_df):
    st.subheader("Signal Velocity")
    if velocity_df.empty:
        st.info("No week-over-week velocity data is available yet.")
        return
    rising = velocity_df.sort_values(["velocity", "article_count"], ascending=[False, False]).head(5)
    st.markdown("**Top Rising Themes**")
    st.dataframe(
        rising[["theme_name", "article_count", "previous_article_count", "velocity"]],
        use_container_width=True,
        hide_index=True,
    )
    if px is not None:
        chart = px.bar(
            rising.sort_values("velocity", ascending=True),
            x="velocity",
            y="theme_name",
            orientation="h",
            title="Top Rising Themes",
        )
        chart.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(chart, use_container_width=True)


def _weekly_outputs(current_week, db_version: str) -> tuple[str, str]:
    return (
        load_weekly_digest(current_week.isoformat(), "thematic", db_version),
        load_weekly_digest(current_week.isoformat(), "wholesaler", db_version),
    )


def _load_cluster_source(api_key: str, current_week, db_version: str):
    st.caption("Stored clusters come from the daily pipeline. Runtime clustering is optional and calls OpenAI.")
    if st.button("Compute runtime clusters for this week"):
        st.session_state["use_runtime_clusters"] = True
    previous_week = week_pair(current_week)[1]
    thematic_digest, wholesaler_digest = _weekly_outputs(current_week, db_version)
    if st.session_state.get("use_runtime_clusters"):
        if st.button("Use stored pipeline clusters"):
            st.session_state["use_runtime_clusters"] = False
            st.rerun()
        if not api_key:
            st.error(API_KEY_MISSING_MESSAGE)
            st.stop()
        with st.status("Computing runtime clusters...", expanded=True) as status:
            status.write("Reading this week's articles and asking OpenAI for themes.")
            cluster_df = load_runtime_clusters(current_week.isoformat(), api_key, db_version)
            status.update(label="Runtime clusters ready", state="complete")
        previous_cluster_df = load_stored_clusters(previous_week.isoformat(), db_version)
        return cluster_df, previous_cluster_df, thematic_digest, wholesaler_digest

    cluster_df = load_stored_clusters(current_week.isoformat(), db_version)
    previous_cluster_df = load_stored_clusters(previous_week.isoformat(), db_version)
    return cluster_df, previous_cluster_df, thematic_digest, wholesaler_digest


def render_signal_dashboard(api_key: str, state_path, db_version: str) -> None:
    current_week, _previous_week = week_pair(get_week_start())
    try:
        cluster_df, previous_cluster_df, thematic_digest, wholesaler_digest = _load_cluster_source(
            api_key,
            current_week,
            db_version,
        )
    except Exception as exc:
        st.error(f"Unable to load cluster data: {exc}")
        st.stop()

    if cluster_df.empty:
        st.warning("No weekly article clusters were generated. Check whether the article pipeline has recent scored content.")
        st.stop()

    cluster_df, velocity_df = prepare_dashboard_frame(cluster_df, previous_cluster_df)
    theme_options = ["All"] + sorted(cluster_df["theme_name"].dropna().astype(str).unique())
    restore_widget_value(state_path, "dashboard_theme_filter", "All", theme_options)
    selected_theme = st.selectbox("Filter by Theme", theme_options, key="dashboard_theme_filter")
    save_ui_state(state_path, {"dashboard_theme_filter": selected_theme})
    cluster_df = filter_by_theme(cluster_df, selected_theme)
    if cluster_df.empty:
        st.warning("No clusters matched the selected theme filter.")
        st.stop()

    top_theme_name = cluster_df.iloc[0]["theme_name"]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Top Theme", top_theme_name)
    col2.metric("Highest Conviction", f"{cluster_df['conviction_score'].max():.2f}")
    col3.metric("Strongest Momentum", top_velocity_name(velocity_df))
    col4.metric("Themes Active", cluster_df["theme_name"].nunique())

    summary = theme_summary(cluster_df)
    st.divider()
    if px is not None and not summary.empty:
        fig = px.bar(
            summary,
            x="theme_name",
            y="avg_conviction",
            color="avg_velocity",
            title="Conviction by Theme",
        )
        st.plotly_chart(fig, use_container_width=True)
        st.divider()

    with st.expander("Latest Weekly Outputs", expanded=False):
        if thematic_digest:
            st.markdown("**Stored Thematic Digest**")
            st.text(thematic_digest)
        if wholesaler_digest:
            st.markdown("**Stored Wholesaler Digest**")
            st.text(wholesaler_digest)
        if not thematic_digest and not wholesaler_digest:
            st.caption("No stored weekly digest output found for the selected week yet.")

    render_top_clusters(cluster_df, velocity_df)
    st.divider()
    render_signal_buckets(cluster_df)
    st.divider()
    render_attention_section(cluster_df, velocity_df)
    st.divider()
    render_theme_explorer(cluster_df, velocity_df)
    st.divider()
    render_signal_velocity(velocity_df)
