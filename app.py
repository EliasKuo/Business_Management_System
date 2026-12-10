import streamlit as st
from database import initialize_db

initialize_db()
# 網頁基本設定
st.set_page_config(
    page_title="營運管理系統",
    page_icon="📊",
    layout="wide"
)

# 系統標題
st.title("📊 營運管理系統")
st.write("歡迎使用營運管理平台")

# 側邊欄
st.sidebar.title("功能選單")
st.sidebar.write("營運管理")

# 首頁
st.header("營運總覽")

col1, col2, col3, col4 = st.columns(4)

col1.metric("今日營業額", "NT$ 0")
col2.metric("今日支出", "NT$ 0")
col3.metric("今日利潤", "NT$ 0")
col4.metric("庫存品項", "0")

st.info("系統已建立，後續將逐步加入庫存、盤點、報表及帳號管理功能。")