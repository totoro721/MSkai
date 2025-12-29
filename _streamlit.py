import os
import _errors
import streamlit as st
import streamlit.components.v1 as components


## ページ設定

def display_error_summary(data, error_type_messages, error_actions):
    error_items = _errors.gathering_error_details(data, error_type_messages, error_actions)
    if error_items:
        error_groups, error_msg, action_msg = _errors.create_error_summary(data, error_type_messages, error_actions)
        st.markdown("---")
        st.warning("以下のメニューで情報を取得できませんでした")
        st.markdown(f"**{error_msg}**")
        for menu in menus:
            st.markdown(f"- {menu}")
        st.markdown(f"→ {action_msg}")
        st.markdown("")
