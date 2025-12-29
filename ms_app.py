import os
import streamlit as st
import streamlit.components.v1 as components
import base64
import yaml
import json
import io
import firebase_admin
import pandas as pd

from gemini_ctrl import make_answer_dataframe, FoodMenuModel
from stnotification import LoginNotification
from udb_ctrl import FirebaseUserData, credentials, firestore
import msg_ctrl as mdb
from common_ui import hide_streamlit_style, render_sidebar, vertex_text2json, parse_check_check_date, has_check_check_date

from const import *
import uuid

with open('./settings/settings.yaml', 'r') as file:
    settings = yaml.safe_load(file)

if not firebase_admin._apps:
    # Firebase Admin SDKの初期化
    cred = credentials.Certificate(settings["FIREBASE_CRED"])
    firebase_admin.initialize_app(cred)

## ページ設定

def is_user_request(text):
    """
    ユーザーの入力が要望・リクエストかどうかを判定する関数
    """
    request_keywords = [
        "要望"
    ]

    text_lower = text.lower()
    return any(keyword in text_lower for keyword in request_keywords)

def display_error_summary(data):
    """
    処理結果にエラーが含まれている場合、表の下にエラーサマリーを表示する

    Args:
        data: メニュー処理結果のリスト
    """
    error_items = []

    # エラータイプ別のメッセージマッピング
    error_type_messages = {
        "API_ERROR": "APIエラーが発生しました",
        "QUOTA_EXCEEDED": "API利用上限に達しました",
        "TIMEOUT": "処理がタイムアウトしました",
        "INVALID_INPUT": "入力内容に問題があります",
        "PERMISSION_DENIED": "API権限エラーが発生しました",
        "PARSE_ERROR": "応答の解析に失敗しました",
        "INVALID_RESPONSE": "有効なデータを取得できませんでした",
        "UNKNOWN_ERROR": "予期しないエラーが発生しました"
    }

    # エラーアクションメッセージ
    error_actions = {
        "API_ERROR": "管理者にお問い合わせください",
        "QUOTA_EXCEEDED": "しばらく時間をおいてから再度お試しください",
        "TIMEOUT": "再度お試しいただくか、メニュー名を短くしてください",
        "INVALID_INPUT": "メニュー名を確認して再度入力してください",
        "PERMISSION_DENIED": "管理者にお問い合わせください",
        "PARSE_ERROR": "再度お試しください",
        "INVALID_RESPONSE": "再度お試しください",
        "UNKNOWN_ERROR": "再度お試しいただくか、管理者にお問い合わせください"
    }

    # エラー情報を収集
    for item in data:
        if "error_type" in item:
            error_type = item.get("error_type", "UNKNOWN_ERROR")
            menu_name = item.get("menuname", "不明なメニュー")
            error_message = error_type_messages.get(error_type, "エラーが発生しました")
            action_message = error_actions.get(error_type, "再度お試しください")

            error_items.append({
                "menu": menu_name,
                "error": error_message,
                "action": action_message,
                "type": error_type
            })

    # エラーがある場合は表示
    if error_items:
        st.markdown("---")
        st.warning("以下のメニューで情報を取得できませんでした")

        # エラータイプごとにグルーピング
        error_groups = {}
        for item in error_items:
            error_type = item["type"]
            if error_type not in error_groups:
                error_groups[error_type] = []
            error_groups[error_type].append(item["menu"])

        # グループごとに表示
        for error_type, menus in error_groups.items():
            error_msg = error_type_messages.get(error_type, "エラーが発生しました")
            action_msg = error_actions.get(error_type, "再度お試しください")

            st.markdown(f"**{error_msg}**")
            for menu in menus:
                st.markdown(f"- {menu}")
            st.markdown(f"→ {action_msg}")
            st.markdown("")

def user_answer_and_response(user_info, store_info, user_prompt, model, extracted_menus=None):
    if user_prompt:
        # ユーザー入力が要望かどうかを事前に判定
        is_request = is_user_request(user_prompt)
        
        # Add user's message to chat and display it
        with st.chat_message("user"):
            # メニューを「、」で区切って表示（半角スペース、改行、全角カンマを統一）
            display_prompt = user_prompt.replace(" ", "、").replace("\n", "、").replace("，", "、")
            st.markdown(display_prompt)
            st.session_state.history.append({"role": "user", "content": display_prompt})

        if len(user_prompt) < SHORT_INPUT_LENGTH:
            with st.chat_message("assistant"):
                short_msg = INPUT_SHORT_MSG
                st.markdown(short_msg)
                st.session_state.history.append({"role": "assistant", "content": short_msg})
        # 要望検出処理
        elif is_request:
            # 要望をFirestoreに保存
            request_result = mdb.save_request(
                user_info["uid"], 
                store_info["restaurant_id"], 
                user_prompt
            )
            # お礼メッセージを表示
            with st.chat_message("assistant"):
                if request_result["success"]:
                    thanks_msg = "ご要望をお受けいたしました。今後のサービス向上に役立てさせていただきます。"
                else:
                    thanks_msg = "要望の送信に失敗しました。しばらく経ってから再度お試しください。"
                st.markdown(thanks_msg)
                st.session_state.history.append({"role": "assistant", "content": thanks_msg})
            return
        else:
            # 入力されな内容をDBへ
            mdb.send_message(user_info["uid"], "System_"+MODEL_VER, store_info["restaurant_id"], user_prompt)
            with st.chat_message("assistant"):
                # 抽出されたメニューリストを表示
                if extracted_menus:
                    menu_count = len(extracted_menus)
                    with st.expander(f"抽出されたメニュー ({menu_count}個)", expanded=False):
                        for i, menu in enumerate(extracted_menus, 1):
                            st.write(f"{i}. {menu}")
                
                # メニュー評価処理
                processing_msg = MENU_PROCESSING_MSG.format(count=len(extracted_menus)) if extracted_menus else "メニュー名を評価中..."
                with st.spinner(processing_msg):
                    try:
                        # メニューを個別に処理（抽出されたリストを使用）
                        data, response = model.process_menus_individually(user_prompt, menu_list=extracted_menus)

                        # 共通のテーブル表示関数を使用
                        table_df = make_answer_table_display(data)

                        # エラーサマリーを表の下に表示
                        display_error_summary(data)
                        
                        # 単品メニューの場合のみ参考情報を表示
                        support_texts = []
                        check_check_date_data = []
                        
                        if response and len(data) < 2 and hasattr(response, 'candidates') and response.candidates:
                            try:
                                grounding_metadata = response.candidates[0].grounding_metadata
                                
                                if grounding_metadata and grounding_metadata.grounding_chunks:
                                    
                                    # grounding_chunksがあれば常に補足情報を表示（制限的条件を削除）
                                    grounding_chunks = grounding_metadata.grounding_chunks
                                    for chunk in grounding_chunks[:5]:  # 最大5つまで
                                        chunk_text = chunk.retrieved_context.text
                                        
                                        # check_check_dateが含まれているかチェック
                                        if has_check_check_date(chunk_text):
                                            # 過去証跡データの場合
                                            check_data = parse_check_check_date(chunk_text)
                                            if check_data:
                                                check_check_date_data.append(check_data)
                                        else:
                                            # ガイドライン・法律基準データの場合
                                            support_text_data = vertex_text2json(chunk_text)
                                            if support_text_data:
                                                support_text = (support_text_data["id"] + "." + support_text_data["title"] + "\n" + support_text_data["content"].replace("\\n", "  \n")).replace("\n", "  \n")
                                                support_texts.append(support_text)
                                    
                                    # 補足情報の表示
                                    if support_texts or check_check_date_data:
                                        with st.expander("補足情報", expanded=False):
                                            # ガイドライン・法律基準（テキスト表示）
                                            if support_texts:
                                                st.markdown("**ガイドライン・基準情報**")
                                                for i, support_text in enumerate(support_texts, 1):
                                                    if len(support_texts) > 1:
                                                        st.markdown(f"**参考 {i}**")
                                                    st.markdown(support_text, unsafe_allow_html=True)
                                                    if i < len(support_texts):
                                                        st.markdown("---")
                                            # 過去証跡データ（表形式表示）
                                            if check_check_date_data:
                                                if support_texts:  # 上にガイドライン情報がある場合は区切り線
                                                    st.markdown("---")
                                                st.markdown("**過去の証跡情報**")
                                                
                                                # DataFrame用のデータを準備
                                                df_data = []
                                                for data_item in check_check_date_data:
                                                    row = {
                                                        "チェック日": data_item.get("check_date", "-"),
                                                        "ホテル名": data_item.get("hotelname", "-"),
                                                        "メニュー名": data_item.get("manuname", "-"),
                                                        "食材": data_item.get("sozai", "-"),
                                                        "証跡書類": data_item.get("document", "-")
                                                    }
                                                    df_data.append(row)
                                                if df_data:
                                                    import pandas as pd
                                                    df = pd.DataFrame(df_data)
                                                    st.dataframe(df, use_container_width=True)
                                        mdb.send_message("Support_"+MODEL_VER, user_info["uid"], store_info["restaurant_id"], support_texts + check_check_date_data)
                            except Exception as e:
                                # エラーが発生しても処理を継続
                                pass
                        
                        # 外部DBにメッセージを送信
                        mdb.send_message("System_"+MODEL_VER, user_info["uid"], store_info["restaurant_id"], data)           
                        # 履歴用のダミー文字を挟んで追加（ガイドライン情報と過去証跡情報を分けて保存）
                        combined_support_text = "\n---\n".join(support_texts) if support_texts else ""
                        # 過去証跡情報をJSON形式で保存
                        past_evidence_json = json.dumps(check_check_date_data, ensure_ascii=False) if check_check_date_data else ""
                        history_content = json.dumps(data, ensure_ascii=False) + ".split." + combined_support_text + ".split." + past_evidence_json
                        
                        
                        st.session_state.history.append({"role": "assistant", "content": history_content})

                    except json.JSONDecodeError as json_error:
                        st.error("応答の解析中にエラーが発生しました。もう一度メッセージを入力してください。")
                    except Exception as e:
                        st.error(f"エラーが発生しました。時間をおいてお試しください。: {e}")

def make_answer_table_display(data, show_download_button=True):
    """共通のテーブル表示関数"""
    table_df = make_answer_dataframe(data)
    make_answer_table(table_df)
    if show_download_button:
        make_download_button(table_df)
    return table_df

def make_answer_table(dataframe):
    # マークダウン表に変換
    header = "| メニュー名 | 特殊表示 | 証跡書類 |"
    separator = "|------------|------------|------------|"
    # 各行をMarkdown形式で構築して表示
    rows = []
    for _, row in dataframe.iterrows():
        menu = row['メニュー名']
        special = row["特殊表示"].replace('\n', '  \n')
        evidence_raw = row["証跡書類"].replace('\n', '  \n')
        rows.append(f"| {menu} | {special} | {evidence_raw} |")

    # 出力
    markdown_table = f"{header}\n{separator}\n" + "\n".join(rows)
    st.markdown(markdown_table)

@st.fragment  # あるいは @st.fragment()
def make_download_button(df: pd.DataFrame, *, key: str = "download_excel_button"):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Sheet1")
    buf.seek(0)
    st.download_button(
        label="表を取得",
        data=buf,
        file_name="menuscan_result_file.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        key=key,
    )

def app_main(user_info, store_info):
    model = FoodMenuModel()

    st.title("MenuScan")
    st.write(f"{store_info['restaurant_name']}の{user_info['user_name']}さん、ようこそ！")
    
    st.write(
        "MenuScanは、日本の食品表示法に準拠したレストランメニュー名称の適切性を確認するための支援ツールです。"
    )

    # 組織のヘッダー情報を表示
    db = firestore.client()
    ft = FirebaseUserData(db, settings["USER_DATABASE"], settings["RESTAURANT_DATABASE"])
    organization_header = ft.getOrganizationHeader(user_info['uid'])
    
    organization_header = organization_header.replace("\\n", "  \n").replace("\n", "  \n")
    
    with st.expander("組織ルール", expanded=False):
        st.markdown(f"{organization_header}")

    with st.expander("**:material/restaurant: 免責事項 :material/event_seat:**", expanded=False):
        st.write(
            """
            **1.	情報の正確性について**  
            本ツールは、日本の食品表示法および関連ガイドラインに基づいて設計されていますが、提供される情報の完全性または正確性を保証するものではありません。法令の解釈や適用は状況に応じて異なる場合があります。  
            **2.	法的助言ではないことの明示**  
            本ツールで提供される内容は、法的助言またはコンサルティングサービスではありません。必要に応じて、専門の法律顧問や規制当局に相談してください。  
            **3.	責任の制限**
            本ツールを使用した結果生じた損害、損失、または法令違反について、開発者または提供者は一切の責任を負いません。利用者ご自身の責任においてご利用ください。  
            **4.	対象範囲の限定**  
            本ツールは、レストランメニューの名称に関する食品表示の確認を目的としており、食品パッケージ表示やその他の分野には対応しておりません。利用目的に応じた適切なツールを併用してください。  
            **5.	更新および変更の可能性**  
            本ツールは、日本の法令やガイドラインの変更に伴い、機能やアルゴリズムが更新される場合があります。  
            **6.	利用者の責任**  
            本ツールの利用者は、提供される情報をもとに適切な判断を行い、必要に応じて追加の確認作業や修正を行う責任があります。  
            """
        )

    # Display the chat history
    if "history" in st.session_state:
        for message in st.session_state.history:
            with st.chat_message(message['role']):
                if message['role'] == "assistant": # アシスタントのメッセージの場合
                    # 要望のお礼メッセージかどうかを判定
                    if "ご要望をお受けいたしました" in message['content'] or "要望の送信に失敗しました" in message['content']:
                        # 要望関連のメッセージはそのまま表示
                        st.markdown(message['content'])
                    elif "メニューを検出できませんでした" in message['content'] or "一度に処理できるメニューは" in message['content']:
                        # エラーメッセージはそのまま表示
                        st.error(message['content'])
                    elif len(message['content']) < SHORT_INPUT_LENGTH or message['content'] == INPUT_SHORT_MSG:
                        # 短いメッセージはそのまま表示
                        st.markdown(message['content'])
                    else:
                        # 通常のAI応答の場合はJSON形式で処理
                        try:
                            
                            contents = message['content'].split(".split.")
                            json_text = contents[0]
                            
                            # JSONが文字列として保存されている場合の処理
                            if json_text.startswith('"[') and json_text.endswith(']"'):
                                json_text = json.loads(json_text)
                            elif json_text.startswith('\"[') and json_text.endswith(']\"'):
                                json_text = json.loads(json_text)
                            elif json_text.startswith('[') or json_text.startswith('{'):
                                pass
                            data = json.loads(json_text) if isinstance(json_text, str) else json_text
                            
                            # 過去証跡データが混入していないかチェック
                            if isinstance(data, dict) and "check_category" in data:
                                # 過去証跡データの場合はエラー表示
                                st.error("履歴データに問題があります。過去証跡データがメニュー分析データとして保存されています。")
                                continue
                            elif isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict) and "check_category" in data[0]:
                                # 過去証跡データの場合はエラー表示
                                st.error("履歴データに問題があります。過去証跡データがメニュー分析データとして保存されています。")
                                continue
                            
                            # 共通のテーブル表示関数を使用（ダウンロードボタンなし）
                            table_df = make_answer_table_display(data, show_download_button=False)
                            # 単品メニューの場合のみ補足情報の復元と表示
                            if len(data) < 2:  # 単品メニューの場合のみ
                                support_texts = []
                                check_check_date_data = []
                                
                                if len(contents) > 1 and contents[1]:
                                    # ガイドライン情報の復元
                                    support_texts = contents[1].split("\n---\n") if contents[1] else []
                                
                                if len(contents) > 2 and contents[2]:
                                    # 過去証跡情報の復元
                                    try:
                                        check_check_date_data = json.loads(contents[2])
                                    except json.JSONDecodeError:
                                        pass
                                
                                # 補足情報の表示
                                if support_texts or check_check_date_data:
                                    with st.expander("補足情報", expanded=False):
                                        # ガイドライン・法律基準（テキスト表示）
                                        if support_texts and support_texts[0]:  # 空文字列チェック
                                            st.markdown("**ガイドライン・基準情報**")
                                            for i, support_text in enumerate(support_texts, 1):
                                                if len(support_texts) > 1:
                                                    st.markdown(f"**参考 {i}**")
                                                st.markdown(support_text)
                                                if i < len(support_texts):
                                                    st.markdown("---")
                                        
                                        # 過去証跡データ（表形式表示）
                                        if check_check_date_data:
                                            if support_texts and support_texts[0]:  # 上にガイドライン情報がある場合は区切り線
                                                st.markdown("---")
                                            st.markdown("**過去の証跡情報**")
                                            
                                            # DataFrame用のデータを準備
                                            df_data = []
                                            for data_item in check_check_date_data:
                                                row = {
                                                    "チェック日": data_item.get("check_date", "-"),
                                                    "ホテル名": data_item.get("hotelname", "-"),
                                                    "メニュー名": data_item.get("manuname", "-"),
                                                    "食材": data_item.get("sozai", "-"),
                                                    "証跡書類": data_item.get("document", "-")
                                                }
                                                df_data.append(row)
                                            
                                            if df_data:
                                                import pandas as pd
                                                df = pd.DataFrame(df_data)
                                                st.dataframe(df, use_container_width=True)
                        except (json.JSONDecodeError, KeyError):
                            # JSONパースエラーの場合はエラーメッセージを表示
                            st.error("履歴データの読み込み中にエラーが発生しました。")
                else:
                    # コンテンツが文字列型 (INPUT_SHORT_MSG や support_text) の場合
                    st.markdown(message['content'])
    else:
        st.session_state.history = []

    # Input field for user's message
    user_prompt = st.chat_input("評価したいメニュー名を書き込んでください。複数ある場合は「、」で区切ってください。（最大10個まで）")
    
    # ユーザーが入力した場合
    if user_prompt:
        # メニューの抽出（Gemini使用）
        with st.spinner(MENU_EXTRACTION_MSG):
            success, extracted_menus, extraction_error = model.extract_menu_list_with_gemini(user_prompt)
        
        # 抽出結果の確認
        if not success and extraction_error:
            st.warning(extraction_error)
        
        # メニュー数の検証
        menu_count = len(extracted_menus)
        
        if menu_count == 0:
            with st.chat_message("user"):
                st.markdown(user_prompt)
            with st.chat_message("assistant"):
                st.error("メニューを検出できませんでした。入力内容を確認してください。")
            
            st.session_state.history.append({
                "role": "user",
                "content": user_prompt
            })
            st.session_state.history.append({
                "role": "assistant",
                "content": "メニューを検出できませんでした。入力内容を確認してください。"
            })
            st.rerun()
        
        if menu_count > MAX_MENU_COUNT:
            error_msg = MENU_LIMIT_ERROR_MSG.format(
                max_count=MAX_MENU_COUNT,
                count=menu_count
            )
            with st.chat_message("user"):
                st.markdown(user_prompt)
            with st.chat_message("assistant"):
                st.error(error_msg)
            
            st.session_state.history.append({
                "role": "user",
                "content": user_prompt
            })
            st.session_state.history.append({
                "role": "assistant",
                "content": error_msg
            })
            st.rerun()
    
    user_answer_and_response(user_info, store_info, user_prompt, model, extracted_menus if user_prompt else None)

def redirect_to_url(url):
    js = f"""
    <meta http-equiv="refresh" content="0; url={url}" />
    """
    components.html(js)


def main():
    # 画面設定
    hide_streamlit_style()
    # Firebaseの初期化
    db = firestore.client()
    ft = FirebaseUserData(db, settings["USER_DATABASE"], settings["RESTAURANT_DATABASE"])
    # login関連通知の初期化
    ln = LoginNotification()
    # 初期タイトル
    # model表示中でない
    if ln.getModalOpenState() == False:
        user_info, store_info = ft.getUserInfromationFromToken()
        if user_info["user_name"] == "stop":
            # modalsettionはTrueにしたらページをリロードしないと戻らない
            ln.execModal() # モーダルを表示

    if ln.getModalOpenState(): # モーダルが開いている場合
        ft.deleteUid()
        ln.notifyNotLogin()
        ln.endModal()
        return

    # サイドバー
    is_logout = render_sidebar(ft, ln)
    if is_logout:
        return
    
    # ログアウト後のモーダル状態チェック
    if ln.getModalOpenState(): # モーダルが開いている場合
        ft.deleteUid()
        ln.notifyNotLogin()
        ln.endModal()
        return
    
    # ログイン済みのユーザー向け処理
    app_main(user_info, store_info)

#if __name__ == "__main__":
#    main()
main()
    