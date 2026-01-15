import streamlit as st
import pandas as pd
import plotly.express as px
import os

# 1. 페이지 설정
st.set_page_config(page_title="연소기 자산 현황 요약", layout="wide")

st.title("📊 연소기 자산 현재 현황 리포트")
st.markdown(f"**배경호 대리님**, 전사 연소기 자산의 핵심 보유 현황입니다.")

# 2. 데이터 로드 및 전처리
# 배포 환경을 고려한 상대 경로 설정
BASE_PATH = "data"

@st.cache_data
def get_processed_data():
    try:
        # 데이터 파일 경로 설정
        install_file = os.path.join(BASE_PATH, "연소기_설치.csv")
        
        # 데이터 존재 여부 확인 후 로드
        if not os.path.exists(install_file):
            st.error(f"데이터 파일을 찾을 수 없습니다: {install_file}")
            return pd.DataFrame()
            
        df_i = pd.read_csv(install_file, encoding='cp949')

        # '자체업종분류' 및 '연소기구분' 데이터 정제
        # (기존 코드의 df_r 관련 루프를 삭제하여 에러를 방지했습니다)
        target_col = '자체업종분류'
        
        if target_col in df_i.columns:
            df_i['분류기준'] = df_i[target_col].fillna('기타/미분류').astype(str)
        else:
            df_i['분류기준'] = '미분류'
        
        if '연소기구분' in df_i.columns:
            df_i['연소기구분'] = df_i['연소기구분'].astype(str)

        # 필요한 컬럼만 추출 (철거 데이터 없이 설치 데이터만 활용)
        all_data = df_i[['분류기준', '연소기구분']].copy()
        all_data['변동'] = 1 # 한 줄당 1대로 계산
        
        return all_data.reset_index(drop=True)
        
    except Exception as e:
        st.error(f"데이터 로드 중 에러 발생: {e}")
        return pd.DataFrame()

all_data = get_processed_data()

if not all_data.empty:
    # --- 데이터 집계 (설치 데이터 기준 총합) ---
    summary_now = all_data.groupby(['연소기구분', '분류기준'])['변동'].sum().reset_index()
    summary_now.columns = ['기종', '업종분류', '현재대수']
    
    # 보유 대수가 0보다 큰 데이터만 추출
    summary_now = summary_now[summary_now['현재대수'] > 0]

    # ---------------- [1. 기종별 현재 보유대수] ----------------
    st.subheader("📋 1. 기종별 현재 보유대수")
    
    type_table = summary_now.groupby('기종')['현재대수'].sum().reset_index()
    total_val = type_table['현재대수'].sum()
    
    # 가독성을 위한 표 출력
    st.dataframe(
        type_table.sort_values('현재대수', ascending=False).style.format({'현재대수': '{:,} 대'}),
        use_container_width=True, 
        hide_index=True
    )
    st.info(f"💡 **전사 총 보유 대수:** {total_val:,} 대")

    st.divider()

    # ---------------- [2. 업종분류별 연소기 비중] ----------------
    st.subheader("🍕 2. 업종분류별 연소기 비중")
    
    # 업종별 총합 계산
    sector_pie = summary_now.groupby('업종분류')['현재대수'].sum().reset_index()
    
    # 도넛 차트 시각화
    fig_pie = px.pie(
        sector_pie, 
        values='현재대수', 
        names='업종분류',
        hole=0.4,
        color_discrete_sequence=px.colors.qualitative.Pastel,
        title="전체 업종별 자산 분포 비중"
    )
    
    fig_pie.update_layout(
        height=500,
        legend=dict(
            orientation="v", 
            yanchor="middle", 
            y=0.5, 
            xanchor="left", 
            x=1.05
        )
    )
    
    st.plotly_chart(fig_pie, use_container_width=True)

else:
    st.warning("데이터가 비어있거나 경로에 문제가 있습니다. 'data' 폴더와 파일을 확인해 주세요.")