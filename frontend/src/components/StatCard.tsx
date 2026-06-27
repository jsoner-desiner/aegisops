import React from 'react';
import { Card, Statistic } from 'antd';
import { ArrowUpOutlined, ArrowDownOutlined } from '@ant-design/icons';
import type { ReactNode } from 'react';

interface StatCardProps {
  title: string;
  value: number | string;
  suffix?: string;
  icon?: ReactNode;
  color?: string;
  trend?: number;
}

const StatCard: React.FC<StatCardProps> = ({
  title,
  value,
  suffix,
  icon,
  color,
  trend,
}) => {
  const trendElement =
    typeof trend === 'number' ? (
      <span
        style={{
          color: trend > 0 ? '#52c41a' : '#ff4d4f',
          fontSize: 14,
          marginLeft: 8,
        }}
      >
        {trend > 0 ? <ArrowUpOutlined /> : <ArrowDownOutlined />}
        {Math.abs(trend)}%
      </span>
    ) : null;

  return (
    <Card className="stat-card" bodyStyle={{ padding: 20 }}>
      <Statistic
        title={
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {icon}
            {title}
          </span>
        }
        value={value}
        suffix={suffix}
        valueStyle={{ color }}
      />
      {trendElement}
    </Card>
  );
};

export default StatCard;
