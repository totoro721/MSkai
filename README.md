# はじめに
このコードはオリジナル ms_app.py に対して、どうすれば可読性や汎用性が向上するのかの観点について書かれています。 

# オリジナルの問題点
### ワンファイル
目的やオブジェクトによりファイル分割する方がよいと思います。
- 初見でファイルに書かれている内容が想像できる
- 機能がまとまっているとメンテしやすい
- 必要ならクラス化できる
とりあえず、オブジェクトで分割してみた。
database.py     データベース
errors.py       エラー関連のリソース
settings.py     コンフィグ関連
streamlit.py    画面表示→私が詳しくないから実際はファイル分割できない？

### コード中にリソースの定義が存在する
settings/resources.yaml に外出しし、main関数で読み込むように修正した。
メリットは、
- 同じ文字列が複数個所で使われている場合、メンテは１か所で済む。
- 多言語対応する場合はリソースだけを変更すれば基本ＯＫ

### 関数に複数の役割(機能を持たせている)
関数の中にリソースの定義とロジックと画面表示が混在してる。
MVC or MVVM の考えを取り入れたらどうでしょうか？


```python
def display_error_summary(data):
    error_items = []
    # エラータイプ別のメッセージマッピング
    error_type_messages = {
        "API_ERROR": "APIエラーが発生しました",
        :
        "UNKNOWN_ERROR": "予期しないエラーが発生しました"
    }

    # エラーアクションメッセージ
    error_actions = {
        "API_ERROR": "管理者にお問い合わせください",
        :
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
```

streamlit, database...と混在
```python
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
```

# 将来的には
WineScanやMenuScanの共通プラットフォーム(フレームワーク)
が作成できればいいんじゃないですかね？


