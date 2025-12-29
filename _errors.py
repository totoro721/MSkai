import os

def gathering_error_details(data, error_type_messages, error_actions, error_items):
    error_items = []
    # エラー情報を収集
    for item in data:
        if "error_type" in item:
            error_type = item.get("error_type", error_type_messages["UNKNOWN_ERROR"])
            menu_name = item.get("menuname", error_type_messages["UNKNOWN_MENU"])
            error_message = error_type_messages.get(error_type, error_type_messages["UNKNOWN_MENU"])
            action_message = error_actions.get(error_type, error_actions['INVALID_RESPONSE'])

            error_items.append({
                "menu": menu_name,
                "error": error_message,
                "action": action_message,
                "type": error_type
            })
    return error_items

def create_error_summary(error_items, error_type_messages, error_actions):
    # エラーがある場合は表示
    if error_items:
        # エラータイプごとにグルーピング
        error_groups = {}
        for item in error_items:
            error_type = item["type"]
            if error_type in error_groups:
                error_groups[error_type].append(item["menu"])
            else:
                error_groups[error_type] = []

        # グループごとに表示
        for error_type, menus in error_groups.items():
            error_msg = error_type_messages.get(error_type, error_type_messages['HAPPEND_ERROR'])
            action_msg = error_actions.get(error_type, error_actions['INVALID_RESPONSE'])

        return error_groups, error_msg, action_msg
    

