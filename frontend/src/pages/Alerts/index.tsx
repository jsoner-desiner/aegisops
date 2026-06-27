import React, { useRef, useState } from 'react';
import ProTable from '@ant-design/pro-table';
import { Button, Tag, Tooltip } from 'antd';
import { ReloadOutlined, EyeOutlined } from '@ant-design/icons';
import { JsonView } from 'react-json-view-lite';
import 'react-json-view-lite/dist/index.css';
import { alertApi } from '@/services/api';
import type { AlertItem } from '@/models/types';
import { formatDateTime } from '@/utils/format';

/**
 * severity 颜色映射函数
 * @param severity 告警级别
 */
const severityColor = (severity: string): string => {
  const map: Record<string, string> = {
    P0: 'red',
    P1: 'volcano',
    P2: 'orange',
    P3: 'green',
  };
  return map[severity] || 'default';
};

/**
 * 告警列表页面
 * 使用 ProTable 展示告警，支持筛选、展开 JSON 详情、刷新
 */
const AlertsPage: React.FC = () => {
  // ProTable actionRef，用于手动刷新表格
  const actionRef = useRef<any>();
  // 当前选中的告警详情（用于查看弹窗或跳转）
  const [currentAlert, setCurrentAlert] = useState<AlertItem | null>(null);

  /**
   * 表格列定义
   */
  const columns: any[] = [
    {
      title: '告警 ID',
      dataIndex: 'alert_id',
      key: 'alert_id',
      copyable: true,
      ellipsis: true,
      width: 180,
    },
    {
      title: '来源',
      dataIndex: 'source',
      key: 'source',
      valueType: 'select',
      valueEnum: {
        DataWorks: { text: 'DataWorks' },
        Airflow: { text: 'Airflow' },
        Prometheus: { text: 'Prometheus' },
        Custom: { text: 'Custom' },
      },
    },
    {
      title: '实例 ID',
      dataIndex: 'instance_id',
      key: 'instance_id',
      ellipsis: true,
      width: 200,
    },
    {
      title: '级别',
      dataIndex: 'severity',
      key: 'severity',
      valueType: 'select',
      valueEnum: {
        P0: { text: 'P0 - 紧急' },
        P1: { text: 'P1 - 重要' },
        P2: { text: 'P2 - 一般' },
        P3: { text: 'P3 - 提示' },
      },
      render: (_: any, record: AlertItem) => (
        <Tag color={severityColor(record.severity)}>{record.severity?.toUpperCase()}</Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      valueType: 'select',
      valueEnum: {
        open: { text: '未处理', status: 'Warning' },
        diagnosing: { text: '诊断中', status: 'Processing' },
        resolved: { text: '已恢复', status: 'Success' },
        escalated: { text: '已升级', status: 'Default' },
      },
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      valueType: 'dateTime',
      render: (_: any, record: AlertItem) => formatDateTime(record.created_at),
      sorter: (a: AlertItem, b: AlertItem) =>
        new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
    },
    {
      title: '操作',
      key: 'action',
      width: 100,
      render: (_: any, record: AlertItem) => (
        <Tooltip title="查看详情">
          <Button
            type="link"
            icon={<EyeOutlined />}
            onClick={() => setCurrentAlert(record)}
          >
            查看
          </Button>
        </Tooltip>
      ),
    },
  ];

  /**
   * 获取告警列表数据
   * @param params 查询参数
   */
  const fetchAlertList = async (params: any) => {
    try {
      const response = await alertApi.list({
        source: params.source,
        severity: params.severity,
        status: params.status,
        limit: params.pageSize,
        offset: ((params.current || 1) - 1) * (params.pageSize || 20),
      });
      const data = response.data;
      return {
        data: data.items || [],
        success: true,
        total: data.total || 0,
      };
    } catch (error) {
      console.error('获取告警列表失败:', error);
      return {
        data: [],
        success: false,
        total: 0,
      };
    }
  };

  return (
    <div style={{ padding: 24 }}>
      <ProTable<AlertItem>
        headerTitle="告警列表"
        actionRef={actionRef}
        rowKey="alert_id"
        columns={columns}
        request={fetchAlertList}
        pagination={{
          showQuickJumper: true,
          showSizeChanger: true,
          defaultPageSize: 20,
        }}
        toolBarRender={() => [
          <Button
            key="refresh"
            icon={<ReloadOutlined />}
            onClick={() => actionRef.current?.reload()}
          >
            刷新
          </Button>,
        ]}
        expandable={{
          expandedRowRender: (record: AlertItem) => (
            <div style={{ padding: '8px 16px', backgroundColor: '#fafafa' }}>
              <p style={{ fontWeight: 600, marginBottom: 8 }}>原始 Payload：</p>
              <JsonView data={record.raw_payload || {}} shouldExpandNode={() => true} />
            </div>
          ),
          rowExpandable: (record: AlertItem) => !!record.raw_payload,
        }}
        search={{
          labelWidth: 'auto',
        }}
      />

      {/* 简单展示当前查看的告警 ID（实际项目可扩展为详情弹窗） */}
      {currentAlert && (
        <div style={{ marginTop: 16, color: '#888' }}>
          当前选中告警：{currentAlert.alert_id}
        </div>
      )}
    </div>
  );
};

export default AlertsPage;
