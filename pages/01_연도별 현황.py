import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import os

# 1. 페이지 설정
st.set_page_config(page_title="기종별 연소기 자산 분석", layout="wide")

st.title("📊 연소기 기종별 통합 분석 리포트")
st.markdown(f"**배경호 대리님**, 설치 데이터 내 '철거일자'를 반영한 실시간 자산 변동 현황입니다.")

# 2. 데이터 경로 설정
BASE_PATH = "data"

@st.cache_data
def get_processed_data():
    try:
        # 데이터 로드
        file_path = os.path.join(BASE_PATH, "연소기_설치.csv")
        if not os.path.exists(file_path):
            st.error(f"파일을 찾을 수 없습니다: {file_path}")
            return pd.DataFrame()
            
        df = pd.read_csv(file_path, encoding='cp949')

        # 날짜 데이터 변환 (오류 데이터는 NaT 처리)
        df['설치일'] = pd.to_datetime(df['설치일자'], errors='coerce')
        df['철거일'] = pd.to_datetime(df['철거일자'], errors='coerce')

        # 설치 연도와 철거 연도 추출
        df['설치연도'] = df['설치일'].dt.year
        df['철거연도'] = df['철거일'].dt.year

        return df
    except Exception as e:
        st.error(f"데이터 로드 에러: {e}")
        return pd.DataFrame()

# 그래프 생성 함수
def create_trend_chart(df_summary, title_name, line_color):
    fig = go.Figure()
    
    # 현재대수 (Line) - 왼쪽 Y축
    fig.add_trace(go.Scatter(
        x=df_summary['연도'], y=df_summary['현재대수'],
        name='현재대수', mode='lines+markers',
        line=dict(color=line_color, width=4),
        yaxis='y1'
    ))
    
    # 설치 (Bar) - 오른쪽 Y축
    fig.add_trace(go.Bar(
        x=df_summary['연도'], y=df_summary['설치'],
        name='설치', marker_color='#2ca02c', opacity=0.6, yaxis='y2'
    ))
    
    # 철거 (Bar) - 오른쪽 Y축
    fig.add_trace(go.Bar(
        x=df_summary['연도'], y=df_summary['철거'],
        name='철거', marker_color='#d62728', opacity=0.6, yaxis='y2'
    ))

    fig.update_layout(
        title=f"[{title_name}] 연도별 자산 추이",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(title="현재 보유 대수 (누적)", showgrid=True),
        yaxis2=dict(title="연간 변동량 (설치/철거)", overlaying='y', side='right', showgrid=False),
        barmode='group', 
        template="plotly_white", 
        height=450
    )
    return fig

# 메인 로직
raw_data = get_processed_data()

if not raw_data.empty:
    analysis_configs = [
        {"name": "전체", "color": "#1f77b4"},
        {"name": "GHP", "color": "#9467bd"},
        {"name": "냉온수기", "color": "#ff7f0e"}
    ]

    for config in analysis_configs:
        target_name = config['name']
        line_color = config['color']

        st.divider()
        st.header(f"🔍 {target_name} 현황")

        # 기종 필터링
        if target_name == "전체":
            df_target = raw_data.copy()
        else:
            df_target = raw_data[raw_data['연소기구분'] == target_name].copy()

        if not df_target.empty:
            # --- 연도별 집계 로직 ---
            # 1. 연도별 설치 수
            ins_count = df_target.groupby('설치연도').size().reset_index(name='설치')
            ins_count.columns = ['연도', '설치']
            
            # 2. 연도별 철거 수 (철거일자가 있는 데이터만)
            rem_count = df_target.dropna(subset=['철거연도']).groupby('철거연도').size().reset_index(name='철거')
            rem_count.columns = ['연도', '철거']

            # 3. 설치와 철거 데이터 병합
            summary = pd.merge(ins_count, rem_count, on='연도', how='outer').fillna(0)
            summary['연도'] = summary['연도'].astype(int)
            summary = summary.sort_values('연도')

            # 4. 현재 보유대수 계산 (누적 설치 - 누적 철거)
            summary['순증감'] = summary['설치'] - summary['철거']
            summary['현재대수'] = summary['순증감'].cumsum()

            # 레이아웃 배치
            col1, col2 = st.columns([2, 1])

            with col1:
                st.plotly_chart(create_trend_chart(summary, target_name, line_color), use_container_width=True)

            with col2:
                st.write(f"**[{target_name}] 연도별 상세 데이터**")
                display_df = summary[['연도', '설치', '철거', '현재대수']].sort_values('연도', ascending=False)
                st.dataframe(
                    display_df.style.format({
                        '연도': '{:.0f}', '설치': '{:,.0f}',
                        '철거': '{:,.0f}', '현재대수': '{:,.0f}'
                    }),
                    use_container_width=True, height=350, hide_index=True
                )
                
                # 최종 보유량 표시
                last_stock = summary['현재대수'].iloc[-1]
                st.metric(f"{target_name} 현재 총 보유량", f"{last_stock:,} 대")
        else:
            st.warning(f"'{target_name}' 기종에 해당하는 데이터가 없습니다.")
else:
    st.info("데이터를 로드할 수 없습니다. 'data/연소기_설치.csv' 파일을 확인해주세요.")