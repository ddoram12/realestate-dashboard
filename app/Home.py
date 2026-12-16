"""전국 부동산 시장 분석 대시보드 — 메인 페이지 (활황 예상지역).

실행::
    streamlit run app/Home.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── 프로젝트 루트 sys.path ─────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.utils import (  # noqa: E402
    SIGNAL_LABELS,
    ensure_db,
    fmt_num,
    fmt_rate,
    hotspot_badge,
    load_all_signals,
    require_auth,
    signal_badge,
)
import importlib
import config.cities as cities_mod
try:
    importlib.reload(cities_mod)
except Exception:
    pass

CITIES = cities_mod.CITIES
SIDO_SHORT_MAP = getattr(cities_mod, "SIDO_SHORT_MAP", {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
    "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종",
    "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
    "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주특별자치도": "제주",
})
CITY_BY_LABEL = getattr(cities_mod, "CITY_BY_LABEL", {
    getattr(c, "full_label", f"{SIDO_SHORT_MAP.get(c.sido, c.sido[:2])} {c.name}"): c for c in CITIES
})

# ── 페이지 설정 ───────────────────────────────────────────────
st.set_page_config(
    page_title="전국 부동산 시장 분석",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

require_auth()
ensure_db()


# ── 헤더 ──────────────────────────────────────────────────────
st.title("🏙️ 전국 부동산 시장 분석 대시보드")
st.caption("인구 5만 이상 전국 도시 및 전국 모든 시(109개) · 4개 신호 종합 평가 (수요·공급·청약·가격)")


# ── 데이터 로드 ───────────────────────────────────────────────
all_signals = load_all_signals()

if not all_signals:
    st.warning(
        "⚠️ 아직 수집된 데이터가 없습니다.  \n"
        "`python scripts/refresh_data.py --all` 을 실행해 데이터를 먼저 수집하세요."
    )
    st.stop()

df = pd.DataFrame(all_signals)


# ── 사이드바 필터 ─────────────────────────────────────────────
with st.sidebar:
    st.header("🔍 필터")

    sidos = ["전체"] + sorted(df["sido"].unique().tolist())
    sel_sido = st.selectbox("광역시도", sidos)

    score_range = st.slider("최소 신호 충족 개수", min_value=0, max_value=4, value=0, help="0으로 설정하면 영천시 등 충족 신호가 적은 모든 도시도 표시됩니다.")
    hotspot_only = st.checkbox("활황 예상지역만 보기", value=False)

    st.divider()
    st.header("🏙️ 도시 바로가기")
    # 전체 도시 라벨 목록 (가나다 순)
    all_city_labels = sorted([c.full_label for c in CITIES])
    # 시도 선택이 되어있으면 해당 시도 도시를 기본 또는 좁혀서 표시
    if sel_sido != "전체":
        disp_city_labels = [c.full_label for c in CITIES if c.sido == sel_sido]
    else:
        disp_city_labels = all_city_labels

    target_city_label = st.selectbox("상세 분석할 도시", disp_city_labels)
    if st.button("👉 도시 상세 분석 보기", use_container_width=True):
        c_obj = CITY_BY_LABEL.get(target_city_label)
        if c_obj:
            st.session_state["nav_city"] = c_obj.code
            st.switch_page("pages/1_도시별_상세.py")

    last_update = (
        df["evaluated_at"].max()[:19].replace("T", " ")
        if "evaluated_at" in df.columns and not df.empty and df["evaluated_at"].notna().any()
        else "미수집"
    )

    st.divider()
    st.subheader("🔄 데이터 관리")
    st.markdown(f"🕒 **최종 업데이트**: `{last_update}`")
    st.caption("💡 매주 월요일 자동 갱신되며, 아래 버튼으로 지금 즉시 수집할 수도 있습니다.")
    
    col_u1, col_u2 = st.columns([1, 1])
    with col_u1:
        btn_refresh = st.button("🔄 즉시 수집", use_container_width=True, help="외부 API에서 최신 데이터를 수집하고 신호를 재계산합니다.")
    with col_u2:
        btn_clear_cache = st.button("🧹 화면 새로고침", use_container_width=True, help="저장된 화면 캐시를 비우고 최신 DB를 즉시 다시 불러옵니다.")

    if btn_clear_cache:
        st.cache_data.clear()
        st.cache_resource.clear()
        st.success("캐시가 초기화되었습니다!")
        st.rerun()

    if btn_refresh:
        with st.spinner("최신 데이터를 수집 및 분석하는 중입니다... 잠시만 기다려주세요 (약 30~50초 소요)."):
            try:
                from src import ingest as _ingest
                summary = _ingest.run()
                st.cache_data.clear()
                st.cache_resource.clear()

                # GitHub 토큰이 설정되어 있는 경우 원격 저장소에도 즉시 영구 저장
                pushed = False
                try:
                    import os, subprocess
                    token = os.getenv("GITHUB_TOKEN")
                    if not token:
                        try:
                            token = st.secrets.get("GITHUB_TOKEN", "")
                        except Exception:
                            pass
                    if token:
                        remote_url = f"https://x-access-token:{token}@github.com/ddoram12/realestate-dashboard.git"
                        subprocess.run(["git", "config", "user.name", "Streamlit App"], cwd=str(ROOT), check=False)
                        subprocess.run(["git", "config", "user.email", "app@realestate-dashboard.local"], cwd=str(ROOT), check=False)
                        subprocess.run(["git", "add", "data/realestate.db"], cwd=str(ROOT), check=False)
                        subprocess.run(["git", "commit", "-m", "data: 웹 UI 데이터 업데이트"], cwd=str(ROOT), check=False)
                        p_res = subprocess.run(["git", "push", remote_url, "main"], cwd=str(ROOT), capture_output=True, text=True, check=False)
                        pushed = (p_res.returncode == 0)
                except Exception:
                    pass

                summary["_pushed"] = pushed
                st.session_state["_update_summary"] = summary
                st.rerun()
            except Exception as e:
                st.error(f"업데이트 중 오류가 발생했습니다: {type(e).__name__}: {e}")

# ── 데이터 업데이트 결과 안내 (있을 경우) ──────────────────────
if "_update_summary" in st.session_state:
    summary = st.session_state.pop("_update_summary")
    pushed = summary.pop("_pushed", False)
    ok_steps = {k: v for k, v in summary.items() if v >= 0}
    fail_steps = {k: v for k, v in summary.items() if v < 0}
    
    if not fail_steps:
        detail_msg = " · ".join([f"{k}: {v:,}건" for k, v in ok_steps.items()])
        st.success(f"🎉 **최신 데이터 업데이트 완료!** ({detail_msg})")
    else:
        st.warning(f"⚠️ **일부 항목 수집 완료**: 성공({', '.join(ok_steps.keys())}) / 실패 또는 키 누락({', '.join(fail_steps.keys())})")




mask = pd.Series([True] * len(df))
if sel_sido != "전체":
    mask &= df["sido"] == sel_sido
if hotspot_only:
    mask &= df["is_hotspot"] == 1
mask &= df["total_score"] >= score_range
df_filtered = df[mask].copy()


# ── 상단 지표 ─────────────────────────────────────────────────
hotspot_cnt = int(df["is_hotspot"].sum())
total_cnt = len(df)
avg_score = df["total_score"].mean()
top_sido = (
    df[df["is_hotspot"] == 1].groupby("sido").size().idxmax()
    if hotspot_cnt else "—"
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("전체 분석 도시", f"{total_cnt}개")
c2.metric("🔥 활황 예상지역", f"{hotspot_cnt}개", help="4개 신호 중 3개 이상 충족")
c3.metric("평균 신호 점수", f"{avg_score:.1f} / 4")
c4.metric("활황 집중 지역", top_sido)

st.divider()


# ── 지도 (버블 맵) ────────────────────────────────────────────
col_map, col_legend = st.columns([3, 1])

with col_map:
    st.subheader("📍 전국 부동산 시장 현황 지도")
    st.caption("💡 지도 위 도시(원)를 클릭하면 해당 도시의 상세 분석 화면으로 바로 이동합니다.")

    df_map = df_filtered[
        df_filtered["lat"].notna() & df_filtered["lng"].notna()
    ].copy()
    df_map["is_hotspot_label"] = df_map["is_hotspot"].map(
        {1: "🔥 활황 예상", 0: "관찰 중"}
    )
    df_map["city_label"] = df_map["sido"].map(lambda s: SIDO_SHORT_MAP.get(s, s[:2])) + " " + df_map["name"]
    df_map["hover"] = (
        df_map["city_label"]
        + "<br>신호: " + df_map["total_score"].astype(str) + "/4"
        + "<br>인구: " + df_map["population"].apply(lambda x: f"{x:,}" if x else "—")
        + "<br><i>클릭하여 상세보기 →</i>"
    )

    color_map = {"🔥 활황 예상": "#E74C3C", "관찰 중": "#3498DB"}
    size_map = df_map["total_score"].clip(lower=1) * 4 + 2

    fig_map = px.scatter_map(
        df_map,
        lat="lat",
        lon="lng",
        size=size_map,
        color="is_hotspot_label",
        color_discrete_map=color_map,
        hover_name="city_label",
        hover_data={"lat": False, "lng": False, "is_hotspot_label": False},
        custom_data=["hover", "city_code"],
        zoom=6.2,
        center={"lat": 36.5, "lon": 127.8},
        height=540,
    )
    fig_map.update_traces(
        hovertemplate="%{customdata[0]}<extra></extra>"
    )
    fig_map.update_layout(
        map_style="carto-positron",
        clickmode="event+select",
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        legend_title_text="시장 상태",
    )
    map_event = st.plotly_chart(
        fig_map,
        use_container_width=True,
        key="main_city_map",
        on_select="rerun",
        selection_mode="points",
    )

    sel_points = []
    if map_event and isinstance(map_event, dict):
        sel_points = (map_event.get("selection") or {}).get("points") or []
    elif map_event is not None and hasattr(map_event, "selection"):
        sel_points = getattr(map_event.selection, "points", None) or []

    if sel_points:
        pt = sel_points[0]
        selected_code = None
        cdata = pt.get("customdata") if isinstance(pt, dict) else getattr(pt, "customdata", None)
        if isinstance(cdata, (list, tuple)) and len(cdata) >= 2:
            selected_code = cdata[1]
        if not selected_code:
            pt_lat = pt.get("lat") if isinstance(pt, dict) else getattr(pt, "lat", None)
            pt_lon = pt.get("lon") if isinstance(pt, dict) else getattr(pt, "lon", None)
            if pt_lat is not None and pt_lon is not None and not df_map.empty:
                dists = (df_map["lat"] - float(pt_lat)).abs() + (df_map["lng"] - float(pt_lon)).abs()
                selected_code = df_map.loc[dists.idxmin(), "city_code"]
        if selected_code:
            st.session_state["nav_city"] = str(selected_code)
            st.switch_page("pages/1_도시별_상세.py")

with col_legend:
    st.subheader("신호 범례")
    for key, label in SIGNAL_LABELS.items():
        st.markdown(
            f"{signal_badge(label, True)}", unsafe_allow_html=True
        )
    st.divider()
    st.markdown(
        f"""
        **활황 예상지역 판정 기준**
        4개 신호 중 **3개 이상** 충족

        | 신호 | 기준 |
        |------|------|
        | 수요 증가 | 세대수 또는 인구 증가율 > 0 |
        | 미분양 감소 | 6개월 추세↓ + 세대수 대비 0.2% 이하 |
        | 청약 경쟁 | 평균경쟁률 > 1 |
        | 가격 상승⭐ | 매매·전세 모두 9개월 연속↑ **(필수)** |
        """
    )


# ── 도시 카드 ────────────────────────────────────────────────
st.divider()
hotspots = df_filtered.sort_values(
    ["is_hotspot", "total_score", "population"], ascending=[False, False, False]
)

if not hotspots.empty:
    if hotspot_only:
        section_title = f"🔥 활황 예상지역 ({len(hotspots)}개)"
    else:
        section_title = f"📊 신호 {score_range}개 이상 충족 도시 ({len(hotspots)}개)"
    st.subheader(section_title)
    cols_per_row = 3
    rows = [
        hotspots.iloc[i : i + cols_per_row]
        for i in range(0, len(hotspots), cols_per_row)
    ]
    for row_df in rows:
        cols = st.columns(cols_per_row)
        for col, (_, city) in zip(cols, row_df.iterrows()):
            detail = city.get("detail") or {}
            with col:
                with st.container(border=True):
                    st.markdown(
                        f"### {city['sido'][:2]} **{city['name']}**",
                    )
                    st.markdown(
                        hotspot_badge(bool(city["is_hotspot"]), int(city["total_score"])),
                        unsafe_allow_html=True,
                    )
                    st.markdown("")

                    # 신호 배지
                    badges = "".join(
                        signal_badge(label, bool(city[key]))
                        for key, label in SIGNAL_LABELS.items()
                    )
                    st.markdown(badges, unsafe_allow_html=True)
                    st.divider()

                    # 핵심 지표 요약
                    cols_m = st.columns(2)
                    cols_m[0].metric(
                        "세대수 증감",
                        fmt_rate(detail.get("household_growth")),
                    )
                    cols_m[1].metric(
                        "미분양",
                        fmt_num(detail.get("latest_unsold_total")),
                    )
                    cols_m2 = st.columns(2)
                    cols_m2[0].metric(
                        "청약 경쟁률",
                        f"{detail.get('avg_competition_rate', 0) or 0:.1f}:1"
                        if detail.get("avg_competition_rate") else "—",
                    )
                    cols_m2[1].metric(
                        "매매가격",
                        fmt_rate(detail.get("sale_yoy")),
                    )

                    if st.button("상세보기 →", key=f"btn_{city['city_code']}"):
                        st.session_state["nav_city"] = city["city_code"]
                        st.switch_page("pages/1_도시별_상세.py")
else:
    st.info("필터 조건을 만족하는 도시가 없습니다.")


# ── 전체 도시 테이블 ──────────────────────────────────────────
st.divider()
with st.expander("📋 전체 도시 분석표", expanded=False):
    display_cols = {
        "sido": "광역시도",
        "name": "도시명",
        "population": "인구",
        "demand_up": "수요↑",
        "unsold_down": "미분양↓",
        "subscription_hot": "청약경쟁",
        "price_up": "가격↑",
        "total_score": "종합점수",
        "is_hotspot": "활황예상",
    }
    tbl = df_filtered[list(display_cols.keys())].rename(columns=display_cols).copy()
    tbl["활황예상"] = tbl["활황예상"].map({1: "🔥", 0: ""})
    tbl["수요↑"] = tbl["수요↑"].map({1: "✅", 0: "—"})
    tbl["미분양↓"] = tbl["미분양↓"].map({1: "✅", 0: "—"})
    tbl["청약경쟁"] = tbl["청약경쟁"].map({1: "✅", 0: "—"})
    tbl["가격↑"] = tbl["가격↑"].map({1: "✅", 0: "—"})
    tbl["인구"] = tbl["인구"].apply(lambda x: f"{x:,}" if x else "—")
    tbl["종합점수"] = tbl["종합점수"].apply(lambda x: "★" * x)

    st.dataframe(
        tbl,
        use_container_width=True,
        hide_index=True,
        column_config={
            "종합점수": st.column_config.TextColumn("종합점수", width="small"),
        },
    )

st.divider()
with st.expander("🔍 전국 분석 데이터 공식 출처 및 수집 근거 안내", expanded=False):
    st.markdown(
        """
        본 대시보드는 **대한민국 정부 공공기관 공식 OpenAPI**를 통해 100% 실시간 수집·검증된 공공데이터만을 기반으로 작동합니다.

        | 구분 | 지표 항목 | 제공 기관 및 공식 시스템 | 원천 통계표 / API 명 | 공식 확인 링크 |
        | :--- | :--- | :--- | :--- | :--- |
        | **수요** | 인구수 / 세대수 | 통계청 · 행정안전부 (KOSIS) | `DT_1B040A3` (주민등록 총인구) / `DT_1B040B3` (세대수) | [KOSIS 국가통계포털](https://kosis.kr) |
        | **수요** | 개발·기업유치 뉴스 | 네이버 뉴스 검색 API | 최근 12개월 경제/부동산 섹션 핵심 키워드 | [네이버 뉴스](https://news.naver.com) |
        | **공급** | 미분양 주택 현황 | 국토교통부 · 한국부동산원 | R-One 부동산통계정보시스템 `T237973129847263` | [부동산원 R-One](https://www.reb.or.kr/r-one/main.do) · [국토부 통계누리](https://stat.molit.go.kr) |
        | **공급** | 연도별 분양/입주물량 | 한국부동산원 청약홈 | 공공데이터포털 `getAPTLttotPblancDetail` | [청약홈](https://www.applyhome.co.kr) |
        | **시장** | 아파트 청약 경쟁률 | 한국부동산원 청약홈 | 공공데이터포털 `getAPTLttotPblancCmpet` | [청약홈 분양정보](https://www.applyhome.co.kr) |
        | **가격** | 아파트 매매·전세 가격지수 | 한국부동산원 전국주택가격동향 | R-One `A_2024_00045` (매매) / `A_2024_00050` (전세) | [부동산원 R-One](https://www.reb.or.kr/r-one/main.do) |

        > 💡 각 도시의 상세 화면([도시별 상세])으로 이동하시면 도시별 **원천 코드(행정코드, CLS_ID), 실제 수집된 로우 데이터(Raw Data) 표, 직접 방문 가능한 통계청/부동산원 링크**를 바로 확인하실 수 있습니다.
        """
    )
