import { useCallback, useEffect, useState } from 'react';
import {
  App as AntdApp,
  Button,
  Drawer,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import { api } from '../api';
import { STUDY_STATUS, formatTime } from '../labels';

function MembersDrawer({ study, open, onClose, roles, users, onChanged }) {
  const { message } = AntdApp.useApp();
  const [members, setMembers] = useState([]);
  const [currentStudy, setCurrentStudy] = useState(study);
  const [loading, setLoading] = useState(false);
  const [userId, setUserId] = useState();
  const [roleId, setRoleId] = useState();

  const load = async () => {
    if (!study) return;
    setLoading(true);
    try {
      const data = await api(`/api/admin/studies/${study.id}/members`);
      setMembers(data.items || []);
      setCurrentStudy(data.study);
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && study) {
      setUserId(undefined);
      setRoleId(undefined);
      load();
    }
  }, [open, study?.id]);

  const locked = currentStudy?.status === 'locked';

  const addMember = async () => {
    if (!userId || !roleId) {
      message.warning('请选择用户和角色');
      return;
    }
    try {
      await api(`/api/admin/studies/${study.id}/members`, {
        method: 'POST',
        body: { user_id: userId, role_id: roleId },
      });
      message.success('成员已添加');
      setUserId(undefined);
      setRoleId(undefined);
      load();
      if (onChanged) onChanged();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const changeRole = async (record, nextRoleId) => {
    try {
      await api(`/api/admin/studies/${study.id}/members/${record.user_id}`, {
        method: 'PATCH',
        body: { role_id: nextRoleId },
      });
      message.success('角色已变更');
      load();
      if (onChanged) onChanged();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const removeMember = async (record) => {
    try {
      await api(`/api/admin/studies/${study.id}/members/${record.user_id}`, { method: 'DELETE' });
      message.success('成员已移除');
      load();
      if (onChanged) onChanged();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const memberIds = new Set(members.map((m) => m.user_id));
  const candidates = users.filter((u) => u.is_active && !memberIds.has(u.id));

  const columns = [
    { title: '用户名', dataIndex: 'username', width: 130 },
    { title: '姓名', dataIndex: 'display_name', width: 130 },
    {
      title: '角色',
      width: 200,
      render: (_, record) => (
        <Select
          style={{ width: 180 }}
          value={record.role_id}
          disabled={locked}
          options={roles.map((r) => ({ value: r.id, label: r.name }))}
          onChange={(value) => changeRole(record, value)}
        />
      ),
    },
    {
      title: '账号状态',
      dataIndex: 'is_active',
      width: 100,
      render: (v) => <Tag color={v ? 'success' : 'default'}>{v ? '启用' : '禁用'}</Tag>,
    },
    { title: '加入时间', dataIndex: 'added_at', width: 170, render: formatTime },
    {
      title: '操作',
      width: 90,
      render: (_, record) => (
        <Popconfirm
          title="确认移除该成员？"
          description="移除后其立即失去该研究访问权限，历史记录保留。"
          okText="移除"
          cancelText="取消"
          disabled={locked}
          onConfirm={() => removeMember(record)}
        >
          <Button size="small" type="link" danger disabled={locked}>
            移除
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <Drawer
      title={study ? `成员管理 - ${study.code} ${study.name}` : '成员管理'}
      width={760}
      open={open}
      onClose={onClose}
      destroyOnHidden
    >
      {locked ? (
        <Typography.Paragraph type="secondary">研究已锁库，成员与角色已冻结。</Typography.Paragraph>
      ) : (
        <Space style={{ marginBottom: 16 }} wrap>
          <Select
            showSearch
            optionFilterProp="label"
            placeholder="选择启用中的用户"
            style={{ width: 220 }}
            value={userId}
            onChange={setUserId}
            options={candidates.map((u) => ({
              value: u.id,
              label: `${u.display_name}（${u.username}）`,
            }))}
          />
          <Select
            placeholder="选择研究内角色"
            style={{ width: 180 }}
            value={roleId}
            onChange={setRoleId}
            options={roles.map((r) => ({ value: r.id, label: r.name }))}
          />
          <Button type="primary" onClick={addMember}>
            添加成员
          </Button>
        </Space>
      )}
      <Table rowKey="user_id" size="small" loading={loading} dataSource={members} columns={columns} pagination={false} />
    </Drawer>
  );
}

export default function StudyManagePage() {
  const { message, modal } = AntdApp.useApp();
  const [studies, setStudies] = useState([]);
  const [roles, setRoles] = useState([]);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [editStudy, setEditStudy] = useState(null);
  const [membersStudy, setMembersStudy] = useState(null);
  const [form] = Form.useForm();
  const [editForm] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [studyRes, roleRes, userRes] = await Promise.all([
        api('/api/admin/studies'),
        api('/api/admin/roles'),
        api('/api/admin/users'),
      ]);
      setStudies(studyRes.items || []);
      setRoles((roleRes.items || []).filter((r) => !r.is_admin));
      setUsers(userRes.items || []);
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
      values = await form.validateFields();
    } catch {
      return;
    }
    try {
      await api('/api/admin/studies', { method: 'POST', body: values });
      message.success('研究已创建');
      setCreateOpen(false);
      form.resetFields();
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const openEdit = (record) => {
    setEditStudy(record);
    editForm.setFieldsValue({ name: record.name });
  };

  const submitEdit = async () => {
    let values;
    try {
      values = await editForm.validateFields();
    } catch {
      return;
    }
    try {
      await api(`/api/admin/studies/${editStudy.id}`, { method: 'PATCH', body: values });
      message.success('研究名称已修改');
      setEditStudy(null);
      load();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
  };

  const confirmLock = (record) => {
    modal.confirm({
      title: '确认锁库？',
      content: `研究「${record.code} ${record.name}」锁库后不可逆：将冻结成员与角色、禁止上传，仍允许下载。`,
      okText: '确认锁库',
      cancelText: '取消',
      onOk: async () => {
        try {
          await api(`/api/admin/studies/${record.id}/lock`, { method: 'POST' });
          message.success('研究已锁库');
          load();
        } catch (e) {
          if (!e.silent) message.error(e.message);
        }
      },
    });
  };

  const columns = [
    { title: '研究代码', dataIndex: 'code', width: 160 },
    { title: '研究名称', dataIndex: 'name' },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (v) => <Tag color={v === 'locked' ? 'default' : 'processing'}>{STUDY_STATUS[v] || v}</Tag>,
    },
    { title: '成员数', dataIndex: 'member_count', width: 80 },
    { title: '文件数', dataIndex: 'file_count', width: 80 },
    { title: '创建时间', dataIndex: 'created_at', width: 170, render: formatTime },
    { title: '锁库时间', dataIndex: 'locked_at', width: 170, render: formatTime },
    {
      title: '操作',
      width: 240,
      render: (_, record) => (
        <Space>
          <Button size="small" type="link" onClick={() => setMembersStudy(record)}>
            成员管理
          </Button>
          <Button
            size="small"
            type="link"
            disabled={record.status === 'locked'}
            onClick={() => openEdit(record)}
          >
            编辑名称
          </Button>
          <Button
            size="small"
            type="link"
            danger
            disabled={record.status === 'locked'}
            onClick={() => confirmLock(record)}
          >
            锁库
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16, width: '100%', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          研究管理
        </Typography.Title>
        <Button type="primary" onClick={() => setCreateOpen(true)}>
          新建研究
        </Button>
      </Space>
      <Table rowKey="id" loading={loading} dataSource={studies} columns={columns} pagination={false} />

      <Modal
        title="新建研究"
        open={createOpen}
        onOk={submitCreate}
        onCancel={() => setCreateOpen(false)}
        okText="创建"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="code" label="研究代码" rules={[{ required: true, message: '请输入研究代码' }]}>
            <Input maxLength={64} />
          </Form.Item>
          <Form.Item name="name" label="研究名称" rules={[{ required: true, message: '请输入研究名称' }]}>
            <Input maxLength={128} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="编辑研究名称"
        open={!!editStudy}
        onOk={submitEdit}
        onCancel={() => setEditStudy(null)}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={editForm} layout="vertical">
          <Form.Item name="name" label="研究名称" rules={[{ required: true, message: '请输入研究名称' }]}>
            <Input maxLength={128} />
          </Form.Item>
        </Form>
      </Modal>

      <MembersDrawer
        study={membersStudy}
        open={!!membersStudy}
        onClose={() => setMembersStudy(null)}
        roles={roles}
        users={users}
        onChanged={load}
      />
    </div>
  );
}
