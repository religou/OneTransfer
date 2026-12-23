import { useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { App as AntdApp, Avatar, Dropdown, Form, Input, Layout, Menu, Modal, Space, Spin } from 'antd';
import { KeyOutlined, LogoutOutlined, UserOutlined } from '@ant-design/icons';
import { api, setCsrfToken } from './api';
import LoginPage from './pages/LoginPage';
import StudyListPage from './pages/StudyListPage';
import StudyPage from './pages/StudyPage';
import StudyManagePage from './pages/StudyManagePage';
import UserManagePage from './pages/UserManagePage';
import RoleManagePage from './pages/RoleManagePage';
import AuditLogPage from './pages/AuditLogPage';
import AlertsPage from './pages/AlertsPage';

const { Header, Sider, Content } = Layout;

function Shell({ user, onLogout }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { message } = AntdApp.useApp();
  const [pwdOpen, setPwdOpen] = useState(false);
  const [pwdLoading, setPwdLoading] = useState(false);
  const [pwdForm] = Form.useForm();

  const menuItems = [
    { key: '/', label: '研究列表' },
    ...(user.is_admin
      ? [
          { key: '/admin/studies', label: '研究管理' },
          { key: '/admin/users', label: '用户管理' },
          { key: '/admin/roles', label: '角色管理' },
          { key: '/admin/audit', label: '审计日志' },
          { key: '/admin/alerts', label: '异常告警' },
        ]
      : []),
  ];
  const selectedKey = location.pathname.startsWith('/admin/')
    ? location.pathname
    : location.pathname.startsWith('/studies/')
      ? '/'
      : location.pathname;

  const handleLogout = async () => {
    try {
      await api('/api/auth/logout', { method: 'POST' });
    } catch (e) {
      if (!e.silent) message.error(e.message);
    }
    setCsrfToken('');
    onLogout();
    navigate('/login', { replace: true });
  };

  const submitPassword = async () => {
    let values;
    try {
      values = await pwdForm.validateFields();
    } catch {
      return;
    }
    setPwdLoading(true);
    try {
      await api('/api/auth/change-password', { method: 'POST', body: values });
      message.success('密码已修改');
      setPwdOpen(false);
      pwdForm.resetFields();
    } catch (e) {
      if (!e.silent) message.error(e.message);
    } finally {
      setPwdLoading(false);
    }
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: '#fff',
          borderBottom: '1px solid #f0f0f0',
          paddingInline: 24,
        }}
      >
        <span style={{ fontSize: 18, fontWeight: 600 }}>OneTransfer 临床试验数据传输平台</span>
        <Dropdown
          menu={{
            items: [
              { key: 'password', icon: <KeyOutlined />, label: '修改密码' },
              { type: 'divider' },
              { key: 'logout', icon: <LogoutOutlined />, label: '退出登录' },
            ],
            onClick: ({ key }) => {
              if (key === 'logout') handleLogout();
              if (key === 'password') {
                pwdForm.resetFields();
                setPwdOpen(true);
              }
            },
          }}
        >
          <Space style={{ cursor: 'pointer' }}>
            <Avatar size="small" icon={<UserOutlined />} />
            <span>
              {user.display_name}（{user.username}）{user.is_admin ? ' · 管理员' : ''}
            </span>
          </Space>
        </Dropdown>
      </Header>
      <Layout>
        <Sider width={200} theme="light" style={{ borderRight: '1px solid #f0f0f0' }}>
          <Menu
            mode="inline"
            selectedKeys={[selectedKey]}
            items={menuItems}
            onClick={({ key }) => navigate(key)}
            style={{ borderInlineEnd: 'none' }}
          />
        </Sider>
        <Content style={{ padding: 24 }}>
          <Outlet />
        </Content>
      </Layout>
      <Modal
        title="修改密码"
        open={pwdOpen}
        onOk={submitPassword}
        confirmLoading={pwdLoading}
        onCancel={() => setPwdOpen(false)}
        destroyOnHidden
      >
        <Form form={pwdForm} layout="vertical">
          <Form.Item name="old_password" label="原密码" rules={[{ required: true, message: '请输入原密码' }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: '请输入新密码' },
              { min: 8, message: '新密码长度至少 8 位' },
            ]}
          >
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api('/api/auth/me')
      .then((data) => {
        setCsrfToken(data.csrf_token);
        setUser(data.user);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
      </div>
    );
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/" replace /> : <LoginPage onLogin={setUser} />} />
        <Route
          path="/"
          element={user ? <Shell user={user} onLogout={() => setUser(null)} /> : <Navigate to="/login" replace />}
        >
          <Route index element={<StudyListPage user={user} />} />
          <Route path="studies/:studyId" element={<StudyPage />} />
          <Route
            path="admin/studies"
            element={user && user.is_admin ? <StudyManagePage /> : <Navigate to="/" replace />}
          />
          <Route
            path="admin/users"
            element={user && user.is_admin ? <UserManagePage user={user} /> : <Navigate to="/" replace />}
          />
          <Route
            path="admin/roles"
            element={user && user.is_admin ? <RoleManagePage /> : <Navigate to="/" replace />}
          />
          <Route
            path="admin/audit"
            element={user && user.is_admin ? <AuditLogPage /> : <Navigate to="/" replace />}
          />
          <Route
            path="admin/alerts"
            element={user && user.is_admin ? <AlertsPage /> : <Navigate to="/" replace />}
          />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
