import React, { useState, useEffect } from 'react';
import { ProLayout } from '@ant-design/pro-components';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Badge, Space, Tooltip } from 'antd';

/**
 * 基础布局组件
 * 包含左侧导航栏、顶部栏（Logo + WebSocket 状态）、右侧内容区域、底部版权信息
 */
const BasicLayout: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();

  // WebSocket 连接状态：true=连接中，false=断开
  const [wsConnected, setWsConnected] = useState<boolean>(true);

  useEffect(() => {
    // 模拟 WebSocket 连接状态监听
    // 实际项目中应替换为真实的 WebSocket 实例监听
    const timer = setInterval(() => {
      // 此处仅做演示，实际应根据 ws.readyState 判断
      setWsConnected((prev) => prev);
    }, 5000);

    return () => {
      clearInterval(timer);
    };
  }, []);

  // 左侧导航菜单配置
  const menuData = [
    {
      path: '/dashboard',
      name: '仪表盘',
    },
    {
      path: '/alerts',
      name: '告警列表',
    },
    {
      path: '/decisions',
      name: '决策审批',
    },
  ];

  return (
    <ProLayout
      title="AegisOps"
      logo=""
      layout="mix"
      fixSiderbar
      fixedHeader
      location={{
        pathname: location.pathname,
      }}
      route={{
        path: '/',
        routes: menuData,
      }}
      menuItemRender={(item, dom) => (
        <a
          onClick={() => {
            navigate(item.path || '/dashboard');
          }}
        >
          {dom}
        </a>
      )}
      headerContentRender={() => (
        <Space size={16} style={{ marginLeft: 16 }}>
          <span style={{ fontSize: 16, fontWeight: 600 }}>AegisOps 智能运维平台</span>
        </Space>
      )}
      rightContentRender={() => (
        <Space size={16} style={{ marginRight: 16 }}>
          <Tooltip title={wsConnected ? 'WebSocket 已连接' : 'WebSocket 已断开'}>
            <Space>
              <span>实时连接：</span>
              <Badge
                status={wsConnected ? 'success' : 'error'}
                text={wsConnected ? '连接中' : '已断开'}
              />
            </Space>
          </Tooltip>
        </Space>
      )}
      footerRender={() => (
        <div
          style={{
            textAlign: 'center',
            padding: '16px 0',
            color: 'rgba(0, 0, 0, 0.45)',
          }}
        >
          Copyright {new Date().getFullYear()} AegisOps. All Rights Reserved.
        </div>
      )}
    >
      <Outlet />
    </ProLayout>
  );
};

export default BasicLayout;
