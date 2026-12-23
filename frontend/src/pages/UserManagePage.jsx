import { useCallback, useEffect, useState } from 'react';
import {
  App as AntdApp,
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import { api } from '../api';
import { formatTime } from '../labels';

export default function UserManagePage({ user: currentUser }) {
  const { message } = AntdApp.useApp();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState(null);
  const [resetUser, setResetUser] = useState(null);
  const [createForm] = Form.useForm();
  const [editForm] = Form.useForm();
  const [resetForm] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api('/api/admin/users');
      setUsers(data.items || []);
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const submitCreate = async () => {
    let values;
    try {
      values = await createForm.validateFields();
    } catch {
      return;
    }
    try {
      await api('/api/admin/users', { method: 'POST', body: values });
      message.success('账号已创建');
      setCreateOpen(false);
      createForm.resetFields();
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const submitEdit = async () => {
    let values;
    try {
      values = await editForm.validateFields();
    } catch {
      return;
    }
    try {
      await api(`/api/admin/users/${editUser.id}`, { method: 'PATCH', body: values });
      message.success('姓名已修改');
      setEditUser(null);
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const submitReset = async () => {
    let values;
    try {
      values = await resetForm.validateFields();
    } catch {
      return;
    }
    try {
      await api(`/api/admin/users/${resetUser.id}/reset-password`, {
        method: 'POST',
        body: values,
      });
      message.success('密码已重置');
      setResetUser(null);
      resetForm.resetFields();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const toggleActive = async (record) => {
    try {
      await api(`/api/admin/users/${record.id}`, {
        method: 'PATCH',
        body: { is_active: !record.is_active },
      });
      message.success(record.is_active ? '账号已禁用' : '账号已启用');
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const toggleAdmin = async (record) => {
    try {
      await api(`/api/admin/users/${record.id}/admin-role`, {
        method: 'POST',
        body: { is_admin: !record.is_admin },
      });
      message.success(record.is_admin ? '已撤销管理员' : '已授予管理员');
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const columns = [
    { title: '用户名', dataIndex: 'username', width: 130 },
    { title: '姓名', dataIndex: 'display_name', width: 130 },
    {
      title: '状态',
      dataIndex: 'is_active',
      width: 90,
      render: (v) => <Tag color={v ? 'success' : 'default'}>{v ? '启用' : '禁用'}</Tag>,
    },
    {
      title: '管理员',
      dataIndex: 'is_admin',
      width: 90,
      render: (v) => (v ? <Tag color="blue">管理员</Tag> : '-'),
    },
    {
      title: '所属研究角色',
      render: (_, record) =>
        record.studies && record.studies.length ? (
          <Space wrap size={4}>
            {record.studies.map((s) => (
              <Tag key={s.study_id}>
                {s.study_code} / {s.role_name}
              </Tag>
            ))}
          </Space>
        ) : (
          '-'
        ),
    },
    { title: '创建时间', dataIndex: 'created_at', width: 170, render: formatTime },
    {
      title: '操作',
      width: 320,
      render: (_, record) => {
        const isSelf = record.id === currentUser.id;
        return (
          <Space wrap size={0}>
            <Button
              size="small"
              type="link"
              onClick={() => {
                setEditUser(record);
                editForm.setFieldsValue({ display_name: record.display_name });
              }}
            >
              编辑姓名
            </Button>
            <Button
              size="small"
              type="link"
              onClick={() => {
                setResetUser(record);
                resetForm.resetFields();
              }}
            >
              重置密码
            </Button>
            <Popconfirm
              title={record.is_active ? '确认禁用该账号？' : '确认启用该账号？'}
              description={record.is_active ? '禁用后立即失效其会话且无法登录，历史记录保留。' : undefined}
              okText="确认"
              cancelText="取消"
              disabled={isSelf}
              onConfirm={() => toggleActive(record)}
            >
              <Button size="small" type="link" danger={record.is_active} disabled={isSelf}>
                {record.is_active ? '禁用' : '启用'}
              </Button>
            </Popconfirm>
            <Popconfirm
              title={record.is_admin ? '确认撤销管理员身份？' : '确认授予管理员身份？'}
              okText="确认"
              cancelText="取消"
              disabled={isSelf}
              onConfirm={() => toggleAdmin(record)}
            >
              <Button size="small" type="link" disabled={isSelf}>
                {record.is_admin ? '撤销管理员' : '授予管理员'}
              </Button>
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16, width: '100%', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          用户管理
        </Typography.Title>
        <Button type="primary" onClick={() => setCreateOpen(true)}>
          新建账号
        </Button>
      </Space>
      <Table rowKey="id" loading={loading} dataSource={users} columns={columns} pagination={false} />

      <Modal
        title="新建账号"
        open={createOpen}
        onOk={submitCreate}
        onCancel={() => setCreateOpen(false)}
        okText="创建"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={createForm} layout="vertical">
          <Form.Item
            name="username"
            label="用户名"
            rules={[{ required: true, message: '请输入用户名' }]}
          >
            <Input maxLength={64} />
          </Form.Item>
          <Form.Item
            name="display_name"
            label="姓名"
            rules={[{ required: true, message: '请输入姓名' }]}
          >
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item
            name="password"
            label="初始密码"
            rules={[
              { required: true, message: '请输入初始密码' },
              { min: 8, message: '密码长度至少 8 位' },
            ]}
          >
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`编辑姓名 - ${editUser?.username || ''}`}
        open={!!editUser}
        onOk={submitEdit}
        onCancel={() => setEditUser(null)}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={editForm} layout="vertical">
          <Form.Item
            name="display_name"
            label="姓名"
            rules={[{ required: true, message: '请输入姓名' }]}
          >
            <Input maxLength={128} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`重置密码 - ${resetUser?.username || ''}`}
        open={!!resetUser}
        onOk={submitReset}
        onCancel={() => setResetUser(null)}
        okText="重置"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={resetForm} layout="vertical">
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: '请输入新密码' },
              { min: 8, message: '密码长度至少 8 位' },
            ]}
          >
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
