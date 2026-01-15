import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import os
from datetime import datetime

# 1. 페이지 설정
st.set_page_config(page_title="자체업종분류별 자산 현황", layout="wide")

st.title("🏭 연도별/자체업종분류별 연소기 자산 현황")
st.markdown(f"**배경호 대리님**, 업종별로 설치 및 철거 이력을 반영한 실시간 자산 보유 현황입니다.")

# 2. 데이터 로드 및 전처리
BASE_PATH = "data"

@st.cache_data
def get_processed_data():
    try:
        # 단일 파일 로드
        file_path = os.path.join(BASE_PATH, "연소기_설치.csv")
        if not os.path.exists(file_path):
            st.error(f"파일을 찾을 수 없습니다: {file_path}")
            return pd.DataFrame()

        df = pd.read_csv(file_path, encoding='cp949')
        
        # 날짜 데이터 변환
        df['설치일자_dt'] = pd.to_datetime(df['설치일자'], errors='coerce')
        df['철거일자_dt'] = pd.to_datetime(df['철거일자'], errors='coerce')
        
        # 업종 분류 기준 설정
        target_col = '자체업종분류'
        df['분류기준'] = df[target_col].fillna('기타/미분류').astype(str)

        # --- 이벤트 데이터 분리 (설치 vs 철거) ---
        
        # 1. 설치 이벤트 생성
        installs = df.copy()
        installs['변동일자'] = installs['설치일자_dt']
        installs['연도'] = installs['변동일자'].dt.year
        installs['변동'] = 1
        installs['작업구분'] = '🟢 설치'
        
        # 2. 철거 이벤트 생성 (철거일자가 있는 행만 추출)
        removals = df.dropna(subset=['철거일자_dt']).copy()
        removals['변동일자'] = removals['철거일자_dt']
        removals['연도'] = removals['변동일자'].dt.year
        removals['변동'] = -1
        removals['작업구분'] = '🔴 철거'
        
        # 3. 데이터 통합 및 정제
        all_events = pd.concat([installs, removals], ignore_index=True)
        all_events = all_events.dropna(subset=['연도', '분류기준', '연소기구분'])
        all_events['연도'] = all_events['연도'].astype(int)
        
        return all_events
    except Exception as e:
        st.error(f"데이터 로드 에러: {e}")
        return pd.DataFrame()

df_events = get_processed_data()

if not df_events.empty:
    # ---------------- [데이터 집계: 전체 연도/업종 그리드] ----------------
    all_years = sorted(df_events['연도'].unique())
    all_sectors = sorted(df_events['분류기준'].unique())
    
    # 마스터 그리드 생성
    master_grid = pd.MultiIndex.from_product([all_years, all_sectors], names=['연도', '분류기준']).to_frame(index=False)
    
    # 실제 변동 데이터 집계
    summary_raw = df_events.groupby(['연도', '분류기준'])['변동'].agg([
        ('설치', lambda x: (x > 0).sum()),
        ('철거', lambda x: (x < 0).sum()),
        ('순증감', 'sum')
    ]).reset_index()
    
    # 시계열 보정 및 누적 보유대수 계산
    summary_full = pd.merge(master_grid, summary_raw, on=['연도', '분류기준'], how='left').fillna(0)
    summary_full = summary_full.sort_values(['분류기준', '연도'])
    summary_full['현재대수'] = summary_full.groupby('분류기준')['순증감'].cumsum()

    # ---------------- [1. 사이드바 필터 설정] ----------------
    st.sidebar.header("🎯 분석 필터")
    selected_year = st.sidebar.selectbox("📅 분석 연도를 선택하세요", sorted(all_years, reverse=True))
    
    # 해당 연도 보유대수 상위 순으로 업종 정렬
    year_rank = summary_full[summary_full['연도'] == selected_year].sort_values('현재대수', ascending=False)
    sorted_sector_list = year_rank['분류기준'].tolist()
    selected_sector = st.sidebar.selectbox("🏢 분석할 업종분류를 선택하세요", sorted_sector_list)

    # ---------------- [2. 상단: 선택 연도 업종별 현황표] ----------------
    st.subheader(f"📅 {selected_year}년 자체업종분류별 자산 현황")
    year_display = summary_full[summary_full['연도'] == selected_year][['분류기준', '설치', '철거', '순증감', '현재대수']].sort_values('현재대수', ascending=False)
    st.dataframe(year_display.style.format({'설치': '{:,.0f}', '철거': '{:,.0f}', '순증감': '{:,.0f}', '현재대수': '{:,.0f}'}), 
                 use_container_width=True, hide_index=True, height=300)

    st.divider()

    # ---------------- [3. 중단: 선택 업종 계단식 차트] ----------------
    st.subheader(f"📊 {selected_sector} 보유 추이 비교")
    sector_events = df_events[df_events['분류기준'] == selected_sector]
    
    if not sector_events.empty:
        main_types = ["GHP", "냉온수기"]
        type_sum = sector_events.groupby(['연도', '연소기구분'])['변동'].sum().reset_index()
        
        # 기종별 마스터 그리드 생성
        type_grid = pd.MultiIndex.from_product([all_years, main_types], names=['연도', '연소기구분']).to_frame(index=False)
        type_sum = pd.merge(type_grid, type_sum, on=['연도', '연소기구분'], how='left').fillna(0)
        type_sum = type_sum.sort_values(['연소기구분', '연도'])
        type_sum['현재대수'] = type_sum.groupby('연소기구분')['변동'].cumsum()
        
        total_sum = type_sum.groupby('연도')['현재대수'].sum().reset_index()

        fig = go.Figure()
        # 업종 전체 합계
        fig.add_trace(go.Scatter(x=total_sum['연도'], y=total_sum['현재대수'], name='분류 전체', 
                                 line=dict(color='#333', width=4, dash='dot'), line_shape='hv'))
        
        # 기종별 추이
        for t, c in zip(["GHP", "냉온수기"], ["#ff7f0e", "#1f77b4"]):
            d_t = type_sum[type_sum['연소기구분']==t]
            fig.add_trace(go.Scatter(x=d_t['연도'], y=d_t['현재대수'], name=t, line_shape='hv', 
                                     line=dict(color=c), mode='lines+markers'))
        
        fig.update_layout(xaxis=dict(dtick=1, title="연도"), yaxis=dict(title="보유 대수"),
                          template="plotly_white", hovermode="x unified", height=450)
        st.plotly_chart(fig, use_container_width=True)

        # ---------------- [4. 하단: 업종별 상세 설치/철거 이력] ----------------
        st.divider()
        st.subheader(f"📜 {selected_sector} 내 연소기 상세 변동 이력")
        view_cols = ['변동일자', '작업구분', '고객명', '연소기구분', '가스소비량', '설치위치', '계량기명칭', '주소']
        st.dataframe(sector_events.sort_values('변동일자', ascending=False)[view_cols], 
                     use_container_width=True, hide_index=True)

    # ---------------- [5. 최하단: 전체 데이터 확인 및 다운로드] ----------------
    st.divider()
    with st.expander("📥 전체 업종별 집계 데이터 확인 및 다운로드"):
        download_df = summary_full[['연도', '분류기준', '설치', '철거', '순증감', '현재대수']].copy()
        download_df.columns = ['연도', '업종분류', '설치', '철거', '순증감', '현재대수']
        download_df = download_df.sort_values(['연도', '현재대수'], ascending=[False, False])
        
        for col in ['설치', '철거', '순증감', '현재대수']:
            download_df[col] = download_df[col].astype(int)

        st.dataframe(download_df, use_container_width=True, hide_index=True)
        
        csv = download_df.to_csv(index=False, encoding='cp949')
        st.download_button(
            label="엑셀용 CSV 파일 다운로드",
            data=csv,
            file_name=f"대성에너지_업종별_자산현황_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )
else:
    st.info("데이터를 로드할 수 없습니다.")