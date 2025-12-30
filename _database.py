import firebase_admin
from stnotification import LoginNotification
from udb_ctrl import FirebaseUserData, credentials, firestore


def firebase_init(settings):
    if not firebase_admin._apps:
        # Firebase Admin SDKの初期化
        cred = credentials.Certificate(settings["FIREBASE_CRED"])
        firebase_admin.initialize_app(cred)
    # Firebaseの初期化
    db = firestore.client()
    ft = FirebaseUserData(db, settings["USER_DATABASE"], settings["RESTAURANT_DATABASE"])
    return ft





def check_modal_open(firebase_user_data):
    login_notification = LoginNotification()
    if login_notification.getModalOpenState(): # モーダルが開いている場合
        firebase_user_data.deleteUid()
        login_notification.notifyNotLogin()
        login_notification.endModal()