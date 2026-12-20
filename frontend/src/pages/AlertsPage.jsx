import { Card, Typography } from 'antd';
import RecordsPanel from '../components/RecordsPanel';

export default function AlertsPage() {
  return (
    <Card title="异常告警">
      <Typography.Paragraph type="secondary">
        仅展示下载前校验码不一致事件（只读，无处理流程）。
      </Typography.Paragraph>
      <RecordsPanel mode="alerts" />
    </Card>
  );
}
