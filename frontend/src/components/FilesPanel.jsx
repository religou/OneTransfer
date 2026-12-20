import { useCallback, useEffect, useMemo, useState } from 'react';
import { App as AntdApp, Button, Checkbox, Input, Modal, Space, Table, Tag, Typography, Upload } from 'antd';
import { DownloadOutlined, UploadOutlined } from '@ant-design/icons';
import { api, downloadVersion, uploadFile } from '../api';
import { formatBytes, formatTime } from '../labels';

export default function FilesPanel({ studyId, channel, onChanged }) {
  const { message } = AntdApp.useApp();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [fileList, setFileList] = useState([]);
  const [remarks, setRemarks] = useState({});
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api(`/api/studies/${studyId}/channels/${channel}/files`);
      setData(res);
      setSelectedIds([]);
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setLoading(false);
    }
  }, [studyId, channel]);

  useEffect(() => {
    load();
  }, [load]);

  const files = data?.files || [];
  const canUpload = !!data?.can_upload;
  const canDownload = !!data?.can_download;
  const locked = data?.study?.status === 'locked';

  const toggleVersion = (id) =>
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const latestIds = files.map((f) => f.latest.id);
  const rowSelection = {
    selectedRowKeys: files.filter((f) => selectedIds.includes(f.latest.id)).map((f) => f.id),
    onSelect: (record) => toggleVersion(record.latest.id),
    onSelectAll: (checked) => {
      if (checked) {
        setSelectedIds((prev) => Array.from(new Set([...prev, ...latestIds])));
      } else {
        setSelectedIds((prev) => prev.filter((id) => !latestIds.includes(id)));
      }
    },
  };

  const lookup = useMemo(() => {
    const map = {};
    files.forEach((f) =>
      f.versions.forEach((v) => {
        map[v.id] = { filename: f.name, versionNo: v.version_no };
      }),
    );
    return map;
  }, [files]);

  const handleDownload = async (versionId, filename) => {
    try {
      await downloadVersion(versionId, filename);
      message.success('下载完成');
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
    load();
    if (onChanged) onChanged();
  };

  const handleBatchDownload = async () => {
    if (!selectedIds.length) return;
    let success = 0;
    const failures = [];
    for (const id of selectedIds) {
      const info = lookup[id] || { filename: 'file', versionNo: '' };
      try {
        await downloadVersion(id, info.filename);
        success += 1;
      } catch (e) {
        if (!e.silent) {
          failures.push(`${info.filename}${info.versionNo ? ` v${info.versionNo}` : ''}：${e.message}`);
        }
      }
    }
    if (success > 0) message.success(`成功下载 ${success} 个文件`);
    failures.forEach((text) => message.error(text));
    load();
    if (onChanged) onChanged();
  };

  const handleUpload = async () => {
    if (!fileList.length) {
      message.warning('请先选择文件');
      return;
    }
    setUploading(true);
    let success = 0;
    const failedList = [];
    for (const item of fileList) {
      const raw = item.originFileObj || item;
      try {
        await uploadFile(studyId, channel, raw, (remarks[item.uid] || '').trim());
        success += 1;
        message.success(`${item.name} 上传成功`);
      } catch (e) {
        if (!e.silent) {
          failedList.push(item);
          message.error(`${item.name} 上传失败：${e.message}`);
        }
      }
    }
    setUploading(false);
    if (success > 0) await load();
    if (failedList.length === 0) {
      setUploadOpen(false);
      setFileList([]);
      setRemarks({});
    } else {
      setFileList(failedList);
    }
    if (success > 0 && onChanged) onChanged();
  };

  const versionColumns = (fileName) => [
    {
      title: '',
      width: 44,
      render: (_, v) => (
        <Checkbox
          checked={selectedIds.includes(v.id)}
          disabled={!canDownload}
          onChange={() => toggleVersion(v.id)}
        />
      ),
    },
    { title: '版本', dataIndex: 'version_no', width: 70, render: (v) => `v${v}` },
    { title: '大小', dataIndex: 'size_bytes', width: 100, render: formatBytes },
    { title: '上传人', dataIndex: 'uploader_name', width: 110 },
    { title: '上传时间', dataIndex: 'uploaded_at', width: 180, render: formatTime },
    {
      title: '校验码',
      dataIndex: 'sha256',
      width: 260,
      render: (v) => (
        <Typography.Text copyable style={{ fontSize: 12 }}>
          {v}
        </Typography.Text>
      ),
    },
    { title: '备注', dataIndex: 'remark', render: (v) => v || '-' },
    {
      title: '操作',
      width: 90,
      render: (_, v) =>
        canDownload ? (
          <Button size="small" type="link" onClick={() => handleDownload(v.id, fileName)}>
            下载
          </Button>
        ) : (
          '-'
        ),
    },
  ];

  const columns = [
    {
      title: '文件名',
      dataIndex: 'name',
      render: (v, r) => (
        <Space>
          <span>{v}</span>
          <Tag>v{r.latest.version_no}</Tag>
        </Space>
      ),
    },
    { title: '大小', width: 110, render: (_, r) => formatBytes(r.latest.size_bytes) },
    { title: '上传人', width: 120, render: (_, r) => r.latest.uploader_name },
    { title: '上传时间', width: 180, render: (_, r) => formatTime(r.latest.uploaded_at) },
    {
      title: '校验码',
      width: 260,
      render: (_, r) => (
        <Typography.Text copyable style={{ fontSize: 12 }}>
          {r.latest.sha256}
        </Typography.Text>
      ),
    },
    { title: '备注', render: (_, r) => r.latest.remark || '-' },
    {
      title: '操作',
      width: 90,
      render: (_, r) =>
        canDownload ? (
          <Button size="small" type="link" onClick={() => handleDownload(r.latest.id, r.name)}>
            下载
          </Button>
        ) : (
          '-'
        ),
    },
  ];

  return (
    <div>
      <Space style={{ marginBottom: 16 }} wrap>
        {canUpload && (
          <Button type="primary" icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>
            上传文件
          </Button>
        )}
        {canDownload && (
          <Button
            icon={<DownloadOutlined />}
            disabled={!selectedIds.length}
            onClick={handleBatchDownload}
          >
            批量下载（{selectedIds.length}）
          </Button>
        )}
        {locked && <Tag>研究已锁库，仅可下载</Tag>}
      </Space>
      <Table
        rowKey="id"
        loading={loading}
        dataSource={files}
        columns={columns}
        rowSelection={canDownload ? rowSelection : undefined}
        expandable={{
          expandedRowRender: (record) => (
            <Table
              rowKey="id"
              size="small"
              pagination={false}
              dataSource={record.versions}
              columns={versionColumns(record.name)}
            />
          ),
        }}
      />
      <Modal
        title="上传文件"
        open={uploadOpen}
        onOk={handleUpload}
        confirmLoading={uploading}
        onCancel={() => {
          if (!uploading) setUploadOpen(false);
        }}
        okText="开始上传"
        cancelText="取消"
        destroyOnClose
      >
        <Upload
          multiple
          fileList={fileList}
          beforeUpload={() => false}
          onChange={({ fileList: list }) => setFileList(list)}
        >
          <Button icon={<UploadOutlined />}>选择文件（可多选）</Button>
        </Upload>
        {fileList.length > 0 && (
          <div style={{ marginTop: 16 }}>
            {fileList.map((item) => (
              <Space key={item.uid} style={{ display: 'flex', marginBottom: 8 }} align="center">
                <span
                  style={{
                    display: 'inline-block',
                    width: 180,
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                  title={item.name}
                >
                  {item.name}
                </span>
                <Input
                  placeholder="备注（可选）"
                  maxLength={500}
                  value={remarks[item.uid] || ''}
                  onChange={(e) => setRemarks((prev) => ({ ...prev, [item.uid]: e.target.value }))}
                />
              </Space>
            ))}
          </div>
        )}
        <div style={{ marginTop: 12 }}>
          <Typography.Text type="secondary">
            同名文件将自动生成新版本；已发布版本不可修改或删除；每个文件独立上传、独立判定结果。
          </Typography.Text>
        </div>
      </Modal>
    </div>
  );
}
