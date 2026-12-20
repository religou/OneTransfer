import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { App as AntdApp, Button, Empty, Space, Tabs, Tag, Typography } from 'antd';
import { api } from '../api';
import { CHANNEL_LABELS, STUDY_STATUS } from '../labels';
import FilesPanel from '../components/FilesPanel';
import RecordsPanel from '../components/RecordsPanel';

const CHANNEL_KEYS = ['dm', 'random'];

export default function StudyPage() {
  const { studyId } = useParams();
  const navigate = useNavigate();
  const { message } = AntdApp.useApp();
  const [study, setStudy] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    api(`/api/studies/${studyId}`)
      .then((data) => {
        if (mounted) setStudy(data.item);
      })
      .catch((e) => {
        if (mounted && !e.silent) message.error(e.message);
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [studyId]);

  if (loading) return null;
  if (!study) {
    return (
      <Empty description="无法访问该研究">
        <Button onClick={() => navigate('/')}>返回研究列表</Button>
      </Empty>
    );
  }

  const menus = study.menus || [];
  const channels = CHANNEL_KEYS.filter((c) => menus.includes(`menu:${c}`));
  const items = channels.map((ch) => ({
    key: ch,
    label: CHANNEL_LABELS[ch],
    children: (
      <Tabs
        destroyInactiveTabPane
        items={[
          {
            key: 'files',
            label: '文件传输',
            children: <FilesPanel studyId={study.id} channel={ch} />,
          },
          {
            key: 'records',
            label: '传输记录',
            children: <RecordsPanel mode="channel" studyId={study.id} channel={ch} />,
          },
        ]}
      />
    ),
  }));

  return (
    <div>
      <Space style={{ marginBottom: 16 }} align="center" wrap>
        <Button onClick={() => navigate('/')}>返回研究列表</Button>
        <Typography.Title level={4} style={{ margin: 0 }}>
          {study.code} {study.name}
        </Typography.Title>
        <Tag color={study.status === 'locked' ? 'default' : 'processing'}>
          {STUDY_STATUS[study.status] || study.status}
        </Tag>
        <Tag>{study.role?.name || '-'}</Tag>
      </Space>
      {channels.length === 0 ? (
        <Empty description="当前角色未配置任何传输通道权限" />
      ) : (
        <Tabs items={items} />
      )}
    </div>
  );
}
