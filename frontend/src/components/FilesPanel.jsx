import { useCallback, useEffect, useState } from 'react';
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

  const rowSelection = {
    selectedRowKeys: selectedIds,
    onChange: (keys) => setSelectedIds(keys),
  };

  // 同名文件可以并存，提示信息里附上上传时间以便区分
  const describe = (file) => `${file.name}（${formatTime(file.uploaded_at)}）`;

  const handleDownload = async (file) => {
    try {
      await downloadFile(file.id, file.name);
      message.success('下载完成');
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
    load();
    if (onChanged) onChanged();
  };

  const handleBatchDownload = async () => {
    const targets = files.filter((f) => selectedIds.includes(f.id));
    if (!targets.length) return;
    let success = 0;
    const failures = [];
    for (const file of targets) {
      try {
        await downloadFile(file.id, file.name);
        success += 1;
      } catch (e) {
        if (!e.silent) failures.push(`${describe(file)}：${e.message}`);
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
    { title: '大小', dataIndex: 'size_bytes', width: 110, render: formatBytes },
    { title: '上传人', dataIndex: 'uploader_name', width: 120 },
    { title: '上传时间', dataIndex: 'uploaded_at', width: 180, render: formatTime },
    {
      title: '校验码（SHA-256）',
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
      render: (_, r) =>
        canDownload ? (
          <Button size="small" type="link" onClick={() => handleDownload(r)}>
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
            同名文件不会覆盖，每次上传都单独保留为一条文件记录；文件上传后不可修改或删除；每个文件独立上传、独立判定结果。
          </Typography.Text>
        </div>
      </Modal>
    </div>
  );
}
