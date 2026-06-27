import React, { useEffect, useState } from 'react';
import { Table, Tag, Button, Space, Popconfirm, Card, Row, Col, Statistic, message } from 'antd';
import { CheckOutlined, CloseOutlined } from '@ant-design/icons';
import { decisionApi } from '@/services/api';
import type { Decision } from '@/models/types';
import { formatDateTime } from '@/utils/format';

/**
 * action 中文映射
 * @param action 决策动作类型
 */
const actionLabel = (action: string): string => {
  const map: Record<string, string> = {
    rerun: '自动重跑',
    rerun_with_approval: '审批重跑',
    fix_code: '代码修复',
    investigate: '排查建议',
    escalate: '升级告警',
  };
  return map[action] || action;
};

/**
 * result Tag 颜色映射
 * @param result 决策结果
 */
const resultColor = (result: string): string => {
  const map: Record<string, string> = {
    success: 'green',
    failed: 'red',
    pending: 'gold',
    approved: 'blue',
    cancelled: 'default',
    executed: 'green',
  };
  return map[result] || 'default';
};

/**
 * result 中文映射
 */
const resultLabel = (result: string): string => {
  const map: Record<string, string> = {
    success: '成功',
    failed: '失败',
    pending: '待审批',
    approved: '已审批',
    cancelled: '已取消',
    executed: '已执行',
  };
  return map[result] || result;
};

/**
 * 决策审批页面
 * 展示决策列表、审批/拒绝操作、顶部统计
 */
const DecisionsPage: React.FC = () => {
  // 决策列表数据
  const [decisions, setDecisions] = useState<Decision[]>([]);
  // 加载状态
  const [loading, setLoading] = useState<boolean>(false);
  // 顶部统计数据
  const [stats, setStats] = useState({
    pending: 0,
    todayApproved: 0,
    todayRejected: 0,
  });

  // 当前用户信息（实际项目中应从全局状态或登录信息获取）
  const currentUsername = 'admin';

  useEffect(() => {
    fetchDecisions();
  }, []);

  /**
   * 获取决策列表数据
   */
  const fetchDecisions = async () => {
    setLoading(true);
    try {
      const response = await decisionApi.list();
      const data = response.data;
      const items = data.items || [];
      setDecisions(items);

      // 计算顶部统计数据
      const todayStr = new Date().toISOString().slice(0, 10);
      const pending = items.filter((d: Decision) => d.result === 'pending' || d.result === 'approved').length;
      const todayApproved = items.filter(
        (d: Decision) =>
          (d.result === 'success' || d.result === 'executed') && d.executed_at?.startsWith(todayStr)
      ).length;
      const todayRejected = items.filter(
        (d: Decision) =>
          d.result === 'failed' && d.executed_at?.startsWith(todayStr)
      ).length;

      setStats({ pending, todayApproved, todayRejected });
    } catch (error) {
      console.error('获取决策列表失败:', error);
      message.error('获取决策列表失败');
    } finally {
      setLoading(false);
    }
  };

  /**
   * 审批决策
   * @param id 决策 ID
   * @param approved 是否批准
   */
  const handleApprove = async (id: number, approved: boolean) => {
    try {
      await decisionApi.approve(id, approved, currentUsername);
      message.success(approved ? '审批已通过' : '已拒绝该决策');
      // 刷新列表
      fetchDecisions();
    } catch (error) {
      console.error('审批操作失败:', error);
      message.error('审批操作失败，请重试');
    }
  };

  // 表格列定义
  const columns = [
    {
      title: '决策 ID',
      dataIndex: 'id',
      key: 'id',
      copyable: true,
      ellipsis: true,
      width: 100,
    },
    {
      title: '动作',
      dataIndex: 'action',
      key: 'action',
      render: (action: string) => actionLabel(action),
    },
    {
      title: '调整置信度',
      dataIndex: 'adjusted_confidence',
      key: 'adjusted_confidence',
      render: (value: number | undefined) =>
        value != null ? `${(value * 100).toFixed(1)}%` : '-',
    },
    {
      title: '匹配规则',
      dataIndex: 'matched_rule',
      key: 'matched_rule',
      ellipsis: true,
    },
    {
      title: '结果',
      dataIndex: 'result',
      key: 'result',
      render: (result: string) => (
        <Tag color={resultColor(result)}>{resultLabel(result)}</Tag>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (text: string) => formatDateTime(text),
      sorter: (a: Decision, b: Decision) =>
        new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
    },
    {
      title: '操作',
      key: 'action',
      width: 180,
      render: (_: any, record: Decision) => {
        if (record.result !== 'pending' && record.result !== 'approved') {
          return <span style={{ color: '#999' }}>--</span>;
        }
        return (
          <Space size="small">
            <Popconfirm
              title="确认审批通过？"
              description="通过后系统将执行该决策动作"
              onConfirm={() => handleApprove(record.id, true)}
              okText="确认"
              cancelText="取消"
            >
              <Button type="primary" size="small" icon={<CheckOutlined />}>
                审批
              </Button>
            </Popconfirm>
            <Popconfirm
              title="确认拒绝该决策？"
              description="拒绝后该决策将被标记为失败"
              onConfirm={() => handleApprove(record.id, false)}
              okText="确认"
              cancelText="取消"
            >
              <Button danger size="small" icon={<CloseOutlined />}>
                拒绝
              </Button>
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      {/* 顶部统计卡片 */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic
              title="待审批数"
              value={stats.pending}
              valueStyle={{ color: '#faad14' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic
              title="今日已通过"
              value={stats.todayApproved}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic
              title="今日已拒绝"
              value={stats.todayRejected}
              valueStyle={{ color: '#f5222d' }}
            />
          </Card>
        </Col>
      </Row>

      {/* 决策列表表格 */}
      <Card title="决策审批列表">
        <Table
          columns={columns}
          dataSource={decisions}
          rowKey="id"
          loading={loading}
          pagination={{
            showQuickJumper: true,
            showSizeChanger: true,
            defaultPageSize: 20,
          }}
        />
      </Card>
    </div>
  );
};

export default DecisionsPage;
