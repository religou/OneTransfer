import { useEffect, useState } from 'react';
import { App as AntdApp, Button, DatePicker, Input, Select, Space, Table, Tag, Typography } from 'antd';
import { api, qs } from '../api';
import { CHANNEL_LABELS, EVENT_LABELS, REASON_LABELS, formatTime } from '../labels';

const { RangePicker } = DatePicker;

const EMPTY_FILTERS = {
  study_code: '',
  operator: '',
  ip: '',
  action: undefined,
  result: undefined,
  range: null,
};

export default function RecordsPanel({ mode, studyId, channel }) {
  const { message } = AntdApp.useApp();
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);

  const baseUrl =
    mode === 'channel'
      ? `/api/studies/${studyId}/channels/${channel}/records`
      : mode === 'alerts'
        ? '/api/admin/alerts'
        : '/api/admin/audit';

  const load = async (nextPage = 1, nextPageSize = pageSize, nextFilters = filters) => {
    setLoading(true);
    try {
      const params = {
        page: nextPage,
        page_size: nextPageSize,
        operator: nextFilters.operator,
        ip: nextFilters.ip,
      };
      if (mode === 'channel') {
        params.action = nextFilters.action;
        params.result = nextFilters.result;
      } else {
        params.study_code = nextFilters.study_code;
      }
      if (nextFilters.range && nextFilters.range[0]) {
        params.start = nextFilters.range[0].startOf('day').toISOString();
      }
      if (nextFilters.range && nextFilters.range[1]) {
        params.end = nextFilters.range[1].endOf('day').toISOString();
      }
      const data = await api(baseUrl + qs(params));
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.page_size);
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(1, pageSize, EMPTY_FILTERS);
  }, [mode, studyId, channel]);

  const search = () => load(1, pageSize, filters);
  const reset = () => {
    setFilters(EMPTY_FILTERS);
    load(1, pageSize, EMPTY_FILTERS);
  };

  const columns = [
    { title: '时间', dataIndex: 'created_at', width: 180, render: formatTime },
    { title: '事件', dataIndex: 'event_type', width: 130, render: (v) => EVENT_LABELS[v] || v },
    {
      title: '结果',
      dataIndex: 'result',
      width: 80,
      render: (v) => <Tag color={v === 'success' ? 'success' : 'error'}>{v === 'success' ? '成功' : '失败'}</Tag>,
    },
  ];
  if (mode !== 'channel') {
    columns.push(
      { title: '研究代码', dataIndex: 'study_code', width: 130, render: (v) => v || '平台' },
      { title: '通道', dataIndex: 'channel', width: 130, render: (v) => (v ? CHANNEL_LABELS[v] || v : '-') },
    );
  }
  columns.push(
    {
      title: '操作人',
      width: 170,
      render: (_, r) => (r.actor_name ? `${r.actor_name}（${r.actor_username}）` : r.actor_username || '-'),
    },
    {
      title: '文件/版本',
      width: 190,
      render: (_, r) => (r.file_name ? `${r.file_name}${r.version_no ? ` v${r.version_no}` : ''}` : '-'),
    },
    {
      title: '校验码',
      dataIndex: 'checksum',
      width: 230,
      render: (v) => (v ? <Typography.Text copyable style={{ fontSize: 12 }}>{v}</Typography.Text> : '-'),
    },
    { title: 'IP', dataIndex: 'ip', width: 130, render: (v) => v || '-' },
    {
      title: '原因/详情',
      width: 220,
      render: (_, r) =>
        r.reason || r.detail ? (
          <span>
            {r.reason ? REASON_LABELS[r.reason] || r.reason : ''}
            {r.detail ? `${r.reason ? '：' : ''}${r.detail}` : ''}
          </span>
        ) : (
          '-'
        ),
    },
  );
  if (mode === 'admin') {
    columns.push({
      title: '变更内容',
      width: 320,
      render: (_, r) =>
        r.before || r.after ? (
          <div style={{ fontSize: 12 }}>
            {r.before && <div>变更前：{JSON.stringify(r.before)}</div>}
            {r.after && <div>变更后：{JSON.stringify(r.after)}</div>}
          </div>
        ) : (
          '-'
        ),
    });
  }

  const setFilter = (key, value) => setFilters((prev) => ({ ...prev, [key]: value }));

  return (
    <div>
      <Space wrap style={{ marginBottom: 16 }}>
        {mode !== 'channel' && (
          <Input
            placeholder="研究代码（精确）"
            allowClear
            style={{ width: 160 }}
            value={filters.study_code}
            onChange={(e) => setFilter('study_code', e.target.value)}
          />
        )}
        <Input
          placeholder="操作人（用户名/姓名）"
          allowClear
          style={{ width: 180 }}
          value={filters.operator}
          onChange={(e) => setFilter('operator', e.target.value)}
        />
        {mode === 'channel' && (
          <>
            <Select
              placeholder="操作类型"
              allowClear
              style={{ width: 120 }}
              value={filters.action}
              onChange={(v) => setFilter('action', v)}
              options={[
                { value: 'upload', label: '上传' },
                { value: 'download', label: '下载' },
              ]}
            />
            <Select
              placeholder="结果"
              allowClear
              style={{ width: 100 }}
              value={filters.result}
              onChange={(v) => setFilter('result', v)}
              options={[
                { value: 'success', label: '成功' },
                { value: 'failed', label: '失败' },
              ]}
            />
          </>
        )}
        <Input
          placeholder="IP（精确）"
          allowClear
          style={{ width: 150 }}
          value={filters.ip}
          onChange={(e) => setFilter('ip', e.target.value)}
        />
        <RangePicker value={filters.range} onChange={(range) => setFilter('range', range)} />
        <Button type="primary" onClick={search}>
          查询
        </Button>
        <Button onClick={reset}>重置</Button>
      </Space>
      <Table
        rowKey="id"
        size="middle"
        loading={loading}
        dataSource={items}
        columns={columns}
        scroll={{ x: 1400 }}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          showTotal: (t) => `共 ${t} 条`,
          onChange: (p, ps) => load(p, ps, filters),
        }}
      />
    </div>
  );
}
