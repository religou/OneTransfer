import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { App as AntdApp, Button, Card, Space, Table, Tag, Typography } from 'antd';
import { api } from '../api';
import { STUDY_STATUS, formatTime } from '../labels';

export default function StudyListPage({ user }) {
  const navigate = useNavigate();
  const { message } = AntdApp.useApp();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [isAdmin, setIsAdmin] = useState(user.is_admin);

  useEffect(() => {
    setLoading(true);
    api('/api/studies')
      .then((data) => {
        setItems(data.items || []);
        setIsAdmin(!!data.is_admin);
      })
      .catch((e) => {
        if (!e.silent) message.error(e.message);
      })
      .finally(() => setLoading(false));
  }, []);

  const columns = [
    { title: '研究代码', dataIndex: 'code', width: 180 },
    { title: '研究名称', dataIndex: 'name' },
    {
      title: '状态',
      dataIndex: 'status',
      width: 120,
      render: (v) => <Tag color={v === 'locked' ? 'default' : 'processing'}>{STUDY_STATUS[v] || v}</Tag>,
    },
    {
      title: '我的角色',
      width: 160,
      render: (_, r) => (r.role ? r.role.name : '管理员'),
    },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatTime },
    {
      title: '操作',
      width: 120,
      render: (_, r) =>
        !isAdmin && r.can_enter ? (
          <Button type="link" onClick={() => navigate(`/studies/${r.id}`)}>
            进入
          </Button>
        ) : (
          '-'
        ),
    },
  ];

  return (
    <Card title="研究列表">
      <Typography.Paragraph type="secondary">
        {isAdmin
          ? '管理员可查看全部研究，研究创建、成员维护与锁库请前往「研究管理」。'
          : '仅展示您参与的研究；进入研究后可访问您角色被授权的传输通道。'}
      </Typography.Paragraph>
      <Table rowKey="id" loading={loading} dataSource={items} columns={columns} pagination={false} />
    </Card>
  );
}
