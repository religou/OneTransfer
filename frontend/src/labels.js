export const STUDY_STATUS = {
  active: '进行中',
  locked: '已锁库',
};

export const CHANNEL_LABELS = {
  dm: '数据管理通道',
  random: '随机数据通道',
};

export const EVENT_LABELS = {
  login_success: '登录成功',
  login_failed: '登录失败',
  logout: '退出登录',
  account_created: '创建账号',
  account_updated: '修改账号信息',
  account_disabled: '禁用账号',
  account_enabled: '启用账号',
  password_reset: '重置密码',
  password_changed: '修改密码',
  admin_role_changed: '管理员角色变更',
  role_created: '新增角色',
  role_renamed: '角色改名',
  role_deleted: '删除角色',
  role_permissions_changed: '角色权限变更',
  study_created: '创建研究',
  study_updated: '修改研究',
  study_locked: '研究锁库',
  study_member_added: '添加研究成员',
  study_member_role_changed: '成员角色变更',
  study_member_removed: '移除研究成员',
  upload_success: '上传成功',
  upload_failed: '上传失败',
  download_success: '下载成功',
  download_failed: '下载失败',
};

export const REASON_LABELS = {
  invalid_credentials: '用户名或密码错误',
  account_disabled: '账号已禁用',
  study_locked: '研究已锁库',
  too_large: '超过大小上限',
  checksum_mismatch: '校验码不一致',
  missing_file: '未提供文件',
  invalid_filename: '文件名无效',
  invalid_remark: '备注无效',
  io_error: '写入失败',
  server_error: '服务器错误',
};

export const PERM_LABELS = {
  'menu:study_list': '研究列表',
  'menu:dm': '数据管理传输',
  'menu:random': '随机数据传输',
  'action:upload:dm': '数据管理通道 - 上传',
  'action:download:dm': '数据管理通道 - 下载',
  'action:upload:random': '随机数据通道 - 上传',
  'action:download:random': '随机数据通道 - 下载',
};

export function formatTime(iso) {
  if (!iso) return '-';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('zh-CN', { hour12: false });
}

export function formatBytes(size) {
  if (size === null || size === undefined) return '-';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  if (size < 1024 * 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`;
  return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`;
}
