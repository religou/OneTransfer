import { useCallback, useEffect, useMemo, useState } from 'react';
import { App as AntdApp, Button, Input, Modal, Space, Table, Tag, Typography, Upload } from 'antd';
import { DownloadOutlined, UploadOutlined } from '@ant-design/icons';
import { api, downloadFile, uploadFile } from '../api';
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

  const toggleFile = (id) =>
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const rowSelection = {
    selectedRowKeys: selectedIds,
    onSelect: (record) => toggleFile(record.id),
    onSelectAll: (checked) => {
      setSelectedIds(checked ? files.map((f) => f.id) : []);
    },
  };

  const filenameById = useMemo(() => {
    const map = {};
    files.forEach((f) => {
      map[f.id] = f.name;
    });
    return map;
  }, [files]);

  const handleDownload = async (fileId, filename) => {
    try {
      await downloadFile(fileId, filename);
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
      const filename = filenameById[id] || 'file';
      try {
        await downloadFile(id, filename);
        success += 1;
      } catch (e) {
        if (!e.silent) {
          failures.push(`${filename}：${e.message}`);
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

  const columns = [
    { title: '文件名', dataIndex: 'name' },
    { title: '大小', width: 110, render: (_, r) => formatBytes(r.size_bytes) },
    { title: '上传人', width: 120, render: (_, r) => r.uploader_name },
    { title: '上传时间', width: 180, render: (_, r) => formatTime(r.uploaded_at) },
    {
      title: '校验码',
      width: 260,
      render: (_, r) => (
        <Typography.Text copyable style={{ fontSize: 12 }}>
          {r.sha256}
        </Typography.Text>
      ),
    },
    { title: '备注', render: (_, r) => r.remark || '-' },
    {
      title: '操作',
      width: 90,
      render: (_, r) =>
        canDownload ? (
          <Button size="small" type="link" onClick={() => handleDownload(r.id, r.name)}>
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
        destroyOnHidden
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
            每次上传生成一条独立文件记录，同名文件可同时存在；上传后不可修改或删除；每个文件独立上传、独立判定结果。
          </Typography.Text>
        </div>
      </Modal>
    </div>
  );
}
