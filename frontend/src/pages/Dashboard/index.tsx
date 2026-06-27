import React, { useEffect, useState } from 'react';
import { Card, Row, Col, Statistic, Table, Tag, Progress } from 'antd';
import ReactECharts from 'echarts-for-react';
import { dashboardApi } from '@/services/api';
import type { DashboardMetrics, AlertItem } from '@/models/types';
import { formatDateTime } from '@/utils/format';

/**
 * 仪表盘页面
 * 展示统计卡片、告警趋势图、告警来源分布饼图、最新告警列表
 */
const DashboardPage: React.FC = () => {
  // 仪表盘核心指标数据
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  // 最新告警列表
  const [latestAlerts] = useState<AlertItem[]>([]);
  // 数据加载状态
  const [loading, setLoading] = useState<boolean>(false);

  useEffect(() => {
    fetchDashboardData();
  }, []);

  /**
   * 获取仪表盘数据
   */
  const fetchDashboardData = async () => {
    setLoading(true);
    try {
      const response = await dashboardApi.metrics();
      const data = response.data;
      setMetrics(data);
    } catch (error) {
      console.error('获取仪表盘数据失败:', error);
    } finally {
      setLoading(false);
    }
  };

  // 近7天告警趋势折线图配置（静态 mock 数据）
  const trendOption = {
    title: {
      text: '近7天告警趋势',
      left: 'center',
    },
    tooltip: {
      trigger: 'axis',
    },
    xAxis: {
      type: 'category',
      data: ['周一', '周二', '周三', '周四', '周五', '周六', '周日'],
    },
    yAxis: {
      type: 'value',
      name: '告警数量',
    },
    series: [
      {
        data: [120, 132, 101, 134, 90, 230, 210],
        type: 'line',
        smooth: true,
        areaStyle: {
          opacity: 0.3,
        },
        itemStyle: {
          color: '#1890ff',
        },
      },
    ],
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      containLabel: true,
    },
  };

  // 告警来源分布饼图配置（静态 mock 数据）
  const sourceOption = {
    title: {
      text: '告警来源分布',
      left: 'center',
    },
    tooltip: {
      trigger: 'item',
    },
    legend: {
      orient: 'vertical',
      left: 'left',
    },
    series: [
      {
        name: '告警来源',
        type: 'pie',
        radius: '50%',
        data: [
          { value: 1048, name: 'DataWorks' },
          { value: 735, name: 'Airflow' },
          { value: 580, name: 'Prometheus' },
          { value: 484, name: 'Custom' },
        ],
        emphasis: {
          itemStyle: {
            shadowBlur: 10,
            shadowOffsetX: 0,
            shadowColor: 'rgba(0, 0, 0, 0.5)',
          },
        },
      },
    ],
  };

  // 最新告警列表列定义
  const alertColumns = [
    {
      title: '级别',
      dataIndex: 'severity',
      key: 'severity',
      render: (severity: string) => {
        const colorMap: Record<string, string> = {
          P0: 'red',
          P1: 'orange',
          P2: 'gold',
          P3: 'green',
        };
        return <Tag color={colorMap[severity] || 'default'}>{severity?.toUpperCase()}</Tag>;
      },
    },
    {
      title: '实例 ID',
      dataIndex: 'instance_id',
      key: 'instance_id',
      ellipsis: true,
    },
    {
      title: '来源',
      dataIndex: 'source',
      key: 'source',
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (text: string) => formatDateTime(text),
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      {/* 顶部统计卡片 */}
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading}>
            <Statistic
              title="今日告警数"
              value={metrics?.today.total_alerts || 0}
              valueStyle={{ color: '#cf1322' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading}>
            <Statistic
              title="待处理告警"
              value={metrics?.today.open_alerts || 0}
              valueStyle={{ color: '#fa8c16' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading}>
            <Statistic
              title="已恢复告警"
              value={metrics?.today.resolved_alerts || 0}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading}>
            <div style={{ marginBottom: 8 }}>自动重跑成功率</div>
            <Progress
              percent={metrics?.today.auto_rerun_rate || 0}
              status="active"
              strokeColor={{ from: '#108ee9', to: '#87d068' }}
            />
          </Card>
        </Col>
      </Row>

      {/* 图表区域 */}
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card title="近7天告警趋势" loading={loading}>
            <ReactECharts option={trendOption} style={{ height: 350 }} />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="告警来源分布" loading={loading}>
            <ReactECharts option={sourceOption} style={{ height: 350 }} />
          </Card>
        </Col>
      </Row>

      {/* 最新告警列表 */}
      <Row style={{ marginTop: 16 }}>
        <Col span={24}>
          <Card title="最新告警" loading={loading}>
            <Table
              columns={alertColumns}
              dataSource={latestAlerts}
              rowKey="alert_id"
              pagination={false}
              size="small"
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DashboardPage;
