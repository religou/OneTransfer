MENU_STUDY_LIST = "menu:study_list"
MENU_DM = "menu:dm"
MENU_RANDOM = "menu:random"

ACTION_UPLOAD_DM = "action:upload:dm"
ACTION_DOWNLOAD_DM = "action:download:dm"
ACTION_UPLOAD_RANDOM = "action:upload:random"
ACTION_DOWNLOAD_RANDOM = "action:download:random"

MENU_OPTIONS = {
    MENU_STUDY_LIST: "研究列表",
    MENU_DM: "数据管理传输",
    MENU_RANDOM: "随机数据传输",
}

ACTION_OPTIONS = {
    ACTION_UPLOAD_DM: "数据管理通道 - 上传",
    ACTION_DOWNLOAD_DM: "数据管理通道 - 下载",
    ACTION_UPLOAD_RANDOM: "随机数据通道 - 上传",
    ACTION_DOWNLOAD_RANDOM: "随机数据通道 - 下载",
}

ALL_PERMS = set(MENU_OPTIONS) | set(ACTION_OPTIONS)

CHANNELS = ("dm", "random")

CHANNEL_LABELS = {
    "dm": "数据管理通道",
    "random": "随机数据通道",
}

CHANNEL_MENU = {
    "dm": MENU_DM,
    "random": MENU_RANDOM,
}

CHANNEL_UPLOAD = {
    "dm": ACTION_UPLOAD_DM,
    "random": ACTION_UPLOAD_RANDOM,
}

CHANNEL_DOWNLOAD = {
    "dm": ACTION_DOWNLOAD_DM,
    "random": ACTION_DOWNLOAD_RANDOM,
}

DEFAULT_ROLE_PERMISSIONS = {
    "数据管理人员": {MENU_STUDY_LIST, MENU_DM, ACTION_UPLOAD_DM, ACTION_DOWNLOAD_DM},
    "随机人员": {MENU_STUDY_LIST, MENU_RANDOM, ACTION_UPLOAD_RANDOM, ACTION_DOWNLOAD_RANDOM},
    "编程人员": {MENU_STUDY_LIST, MENU_DM, ACTION_DOWNLOAD_DM},
    "统计人员": {MENU_STUDY_LIST, MENU_DM, MENU_RANDOM, ACTION_DOWNLOAD_DM, ACTION_DOWNLOAD_RANDOM},
}

TRANSFER_EVENT_TYPES = (
    "upload_success",
    "upload_failed",
    "download_success",
    "download_failed",
)

STUDY_STATUS_LABELS = {
    "active": "进行中",
    "locked": "已锁库",
}


def normalize_perm_keys(values):
    if not isinstance(values, (list, tuple, set)):
        raise ValueError("权限列表格式错误")
    result = []
    for value in values:
        if not isinstance(value, str) or value not in ALL_PERMS:
            raise ValueError(f"未知权限项：{value}")
        if value not in result:
            result.append(value)
    return sorted(result)
