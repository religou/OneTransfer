import { useCallback, useEffect, useState } from 'react';
import {
  App as AntdApp,
  Button,
  Checkbox,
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
import { PERM_LABELS } from '../labels';

export default function RoleManagePage() {
  const { message } = AntdApp.useApp();
  const [roles, setRoles] = useState([]);
  const [options, setOptions] = useState({ menus: [], actions: [] });
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRole, setEditingRole] = useState(null);
  const [form] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api('/api/admin/roles');
      setRoles(data.items || []);
      setOptions(data.permission_options || { menus: [], actions: [] });
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const openCreate = () => {
    setEditingRole(null);
    form.setFieldsValue({ name: '', menus: [], actions: [] });
    setModalOpen(true);
  };

  const openEdit = (record) => {
    setEditingRole(record);
    form.setFieldsValue({
      name: record.name,
      menus: record.permissions.filter((p) => p.startsWith('menu:')),
      actions: record.permissions.filter((p) => p.startsWith('action:')),
    });
    setModalOpen(true);
  };

  const submit = async () => {
    let values;
    try {
      values = await form.validateFields();
    } catch {
      return;
    }
    const permissions = [...(values.menus || []), ...(values.actions || [])];
    try {
      if (editingRole) {
        await api(`/api/admin/roles/${editingRole.id}`, {
          method: 'PATCH',
          body: { name: values.name, permissions },
        });
        message.success('角色已更新');
      } else {
        await api('/api/admin/roles', {
          method: 'POST',
          body: { name: values.name, permissions },
        });
        message.success('角色已创建');
      }
      setModalOpen(false);
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const removeRole = async (record) => {
    try {
      await api(`/api/admin/roles/${record.id}`, { method: 'DELETE' });
      message.success('角色已删除');
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const menuOptions = options.menus.map((o) => ({ label: o.label, value: o.key }));
  const actionOptions = options.actions.map((o) => ({ label: o.label, value: o.key }));

  const columns = [
    {
      title: '角色名称',
      dataIndex: 'name',
      width: 160,
      render: (v, record) => (
        <Space>
          <span>{v}</span>
          {record.is_admin && <Tag color="blue">内置受保护</Tag>}
        </Space>
      ),
    },
    {
      title: '权限',
      render: (_, record) =>
        record.is_admin ? (
          <Tag>全部管理权限（固定）</Tag>
        ) : (
          <Space wrap size={4}>
            {record.permissions.length ? (
              record.permissions.map((p) => <Tag key={p}>{PERM_LABELS[p] || p}</Tag>)
            ) : (
              '-'
            )}
          </Space>
        ),
    },
    { title: '使用中成员数', dataIndex: 'member_count', width: 120 },
    {
      title: '操作',
      width: 170,
      render: (_, record) =>
        record.is_admin ? (
          <Typography.Text type="secondary">受保护，不可修改</Typography.Text>
        ) : (
          <Space size={0}>
            <Button size="small" type="link" onClick={() => openEdit(record)}>
              编辑
            </Button>
            <Popconfirm
              title="确认删除该角色？"
              description="仍被研究成员使用的角色不能删除。"
              okText="删除"
              cancelText="取消"
              disabled={record.member_count > 0}
              onConfirm={() => removeRole(record)}
            >
              <Button size="small" type="link" danger disabled={record.member_count > 0}>
                删除
              </Button>
            </Popconfirm>
          </Space>
        ),
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16, width: '100%', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          角色管理
        </Typography.Title>
        <Button type="primary" onClick={openCreate}>
          新建角色
        </Button>
      </Space>
      <Table rowKey="id" loading={loading} dataSource={roles} columns={columns} pagination={false} />

      <Modal
        title={editingRole ? `编辑角色 - ${editingRole.name}` : '新建角色'}
        open={modalOpen}
        onOk={submit}
        onCancel={() => setModalOpen(false)}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="角色名称" rules={[{ required: true, message: '请输入角色名称' }]}>
            <Input maxLength={64} />
          </Form.Item>
          <Form.Item name="menus" label="菜单权限">
            <Checkbox.Group options={menuOptions} />
          </Form.Item>
          <Form.Item name="actions" label="操作权限">
            <Checkbox.Group options={actionOptions} style={{ display: 'flex', flexDirection: 'column', gap: 8 }} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
