import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import os
from datetime import datetime

# 1. 페이지 설정
st.set_page_config(page_title="연소기 자산 통합 관리 시스템", layout="wide")

st.title("📈 연소기 자산 통합 관리 시스템")
st.markdown(f"**배경호 대리님**, 설치 데이터 내 '철거일자'를 반영한 고객별 통합 자산 관리 화면입니다.")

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
        
        # --- 이벤트 데이터 분리 (설치 vs 철거) ---
        
        # 1. 설치 이벤트
        installs = df.copy()
        installs['변동일자'] = installs['설치일자_dt']
        installs['연도'] = installs['변동일자'].dt.year
        installs['변동'] = 1
        installs['작업구분'] = '🟢 설치'
        
        # 2. 철거 이벤트 (철거일자가 있는 데이터만 추출)
        removals = df.dropna(subset=['철거일자_dt']).copy()
        removals['변동일자'] = removals['철거일자_dt']
        removals['연도'] = removals['변동일자'].dt.year
        removals['변동'] = -1
        removals['작업구분'] = '🔴 철거'
        
        # 3. 데이터 통합
        all_events = pd.concat([installs, removals], ignore_index=True)
        all_events = all_events.dropna(subset=['연도', '고객명', '연소기구분'])
        all_events['연도'] = all_events['연도'].astype(int)
        
        return all_events
    except Exception as e:
        st.error(f"데이터 로드 에러: {e}")
        return pd.DataFrame()

df_events = get_processed_data()

if not df_events.empty:
    # ---------------- [전체 고객 및 연도 마스터 생성] ----------------
    all_years = sorted(df_events['연도'].unique())
    all_customers = sorted(df_events['고객명'].unique())
    
    # 마스터 그리드 (누락된 연도/고객 보정용)
    master_grid = pd.MultiIndex.from_product([all_years, all_customers], names=['연도', '고객명']).to_frame(index=False)
    
    # 실제 변동 데이터 집계
    summary_raw = df_events.groupby(['연도', '고객명'])['변동'].agg([
        ('설치', lambda x: (x > 0).sum()),
        ('철거', lambda x: (x < 0).sum()),
        ('순증감', 'sum')
    ]).reset_index()
    
    # 마스터 그리드와 병합하여 전체 기간 시계열 확보
    summary_full = pd.merge(master_grid, summary_raw, on=['연도', '고객명'], how='left').fillna(0)
    summary_full = summary_full.sort_values(['고객명', '연도'])
    summary_full['현재대수'] = summary_full.groupby('고객명')['순증감'].cumsum()

    # ---------------- [1. 사이드바 필터 설정] ----------------
    st.sidebar.header("🎯 분석 필터")
    selected_year = st.sidebar.selectbox("📅 분석 연도를 선택하세요", sorted(all_years, reverse=True))
    
    # 선택 연도 기준 보유대수 상위 고객 리스트업
    year_rank = summary_full[summary_full['연도'] == selected_year].sort_values('현재대수', ascending=False)
    sorted_customer_list = year_rank['고객명'].tolist()
    selected_cust = st.sidebar.selectbox("🏢 대상 고객사를 선택하세요", sorted_customer_list)

    # ---------------- [2. 상단: 선택 연도 전체 고객 현황표] ----------------
    st.subheader(f"📅 {selected_year}년 고객별 자산 현황 (전체 {len(all_customers)}개사)")
    year_display = summary_full[summary_full['연도'] == selected_year][['고객명', '설치', '철거', '순증감', '현재대수']].sort_values('현재대수', ascending=False)
    st.dataframe(year_display.style.format({'설치': '{:,.0f}', '철거': '{:,.0f}', '순증감': '{:,.0f}', '현재대수': '{:,.0f}'}), 
                 use_container_width=True, hide_index=True, height=300)

    st.divider()

    # ---------------- [3. 중단: 선택 고객 계단식 차트] ----------------
    st.subheader(f"📊 {selected_cust} 자산 보유 추이 (전체 기간)")
    cust_events = df_events[df_events['고객명'] == selected_cust]
    
    if not cust_events.empty:
        # 기종별/연도별 누적 계산
        main_types = ["GHP", "냉온수기"]
        type_sum = cust_events.groupby(['연도', '연소기구분'])['변동'].sum().reset_index()
        
        # 기종별 마스터 그리드
        type_grid = pd.MultiIndex.from_product([all_years, main_types], names=['연도', '연소기구분']).to_frame(index=False)
        type_sum = pd.merge(type_grid, type_sum, on=['연도', '연소기구분'], how='left').fillna(0)
        type_sum = type_sum.sort_values(['연소기구분', '연도'])
        type_sum['현재대수'] = type_sum.groupby('연소기구분')['변동'].cumsum()
        
        total_sum = type_sum.groupby('연도')['현재대수'].sum().reset_index()

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=total_sum['연도'], y=total_sum['현재대수'], name='전체 합계', 
                                 line=dict(color='#333', width=4, dash='dot'), line_shape='hv'))
        
        for t, c in zip(["GHP", "냉온수기"], ["#ff7f0e", "#1f77b4"]):
            d_t = type_sum[type_sum['연소기구분']==t]
            fig.add_trace(go.Scatter(x=d_t['연도'], y=d_t['현재대수'], name=t, line_shape='hv', 
                                     line=dict(color=c), mode='lines+markers'))
        
        fig.update_layout(xaxis=dict(dtick=1, title="연도"), yaxis=dict(title="보유 대수"), 
                          template="plotly_white", hovermode="x unified")
        st.plotly_chart(fig, use_container_width=True)

        # ---------------- [4. 하단: 상세 이력 및 Metric] ----------------
        st.divider()
        st.subheader(f"📜 {selected_cust} 상세 설치/철거 이력")
        view_cols = ['변동일자', '작업구분', '연소기구분', '가스소비량', '설치위치', '계량기명칭', '기물번호', '주소']
        # 변동일자 기준 최신순 정렬
        st.dataframe(cust_events.sort_values('변동일자', ascending=False)[view_cols], 
                     use_container_width=True, hide_index=True)
        
        # 최종 수치 계산
        last_total = int(total_sum['현재대수'].iloc[-1])
        ghp_val = type_sum[type_sum['연소기구분']=='GHP']['현재대수'].iloc[-1]
        cold_val = type_sum[type_sum['연소기구분']=='냉온수기']['현재대수'].iloc[-1]
        
        m1, m2, m3 = st.columns(3)
        m1.metric("현재 총 보유", f"{last_total:,} 대")
        m2.metric("GHP", f"{int(ghp_val):,} 대")
        m3.metric("냉온수기", f"{int(cold_val):,} 대")
    else:
        st.warning("선택한 고객의 변동 데이터가 없습니다.")

    # ---------------- [5. 최하단: 전체 데이터 다운로드 섹션] ----------------
    st.divider()
    with st.expander("📥 전체 고객별 집계 데이터 확인 및 다운로드"):
        download_df = summary_full[['연도', '고객명', '설치', '철거', '순증감', '현재대수']].copy()
        download_df = download_df.sort_values(['연도', '현재대수'], ascending=[False, False])
        
        # 정수형 변환
        for col in ['설치', '철거', '순증감', '현재대수']:
            download_df[col] = download_df[col].astype(int)

        st.dataframe(download_df, use_container_width=True, hide_index=True)
        
        csv = download_df.to_csv(index=False, encoding='cp949')
        st.download_button(
            label="엑셀용 CSV 파일 다운로드",
            data=csv,
            file_name=f"대성에너지_고객별_자산현황_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )
else:
    st.info("데이터를 불러올 수 없습니다. 'data' 폴더와 파일을 확인해 주세요.")