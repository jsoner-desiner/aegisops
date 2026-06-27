import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, Tag, Space, Typography } from 'antd';
import type { AlertItem } from '@/models/types';

interface AlertCardProps {
  alert: AlertItem;
}

const severityColorMap: Record<string, string> = {
  P0: '#ff4d4f',
  P1: '#fa541c',
  P2: '#faad14',
  P3: '#52c41a',
};

const severityTagColorMap: Record<string, string> = {
  P0: 'red',
  P1: 'orange',
  P2: 'gold',
  P3: 'green',
};

const AlertCard: React.FC<AlertCardProps> = ({ alert }) => {
  const navigate = useNavigate();

  const handleClick = () => {
    navigate('/diagnosis/new');
  };

  const severityColor = severityColorMap[alert.severity] || '#999';

  return (
    <div className="alert-card" onClick={handleClick}>
      <div
        className="severity-bar"
        style={{ backgroundColor: severityColor }}
      />
      <Card size="small" className="card-body" style={{ borderRadius: '0 4px 4px 0' }}>
        <Space direction="vertical" size={4} style={{ width: '100%' }}>
          <Space wrap>
            <Tag color={severityTagColorMap[alert.severity] || 'default'}>
              {alert.severity}
            </Tag>
            <Tag>{alert.source}</Tag>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {alert.created_at}
            </Typography.Text>
          </Space>

          <Typography.Text strong style={{ fontSize: 14 }}>
            {alert.instance_id}
          </Typography.Text>

          {alert.project_space && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {alert.project_space}
            </Typography.Text>
          )}
        </Space>
      </Card>
    </div>
  );
};

export default AlertCard;
