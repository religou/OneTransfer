import { Card } from 'antd';
import RecordsPanel from '../components/RecordsPanel';

export default function AuditLogPage() {
  return (
    <Card title="审计日志">
      <RecordsPanel mode="admin" />
    </Card>
  );
}
