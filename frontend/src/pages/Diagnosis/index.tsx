import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Card,
  Tag,
  List,
  Descriptions,
  Spin,
  Empty,
  Typography,
  Row,
  Col,
  message,
} from 'antd';
import ReactMarkdown from 'react-markdown';
import { diagnosisApi } from '@/services/api';
import type { Diagnosis } from '@/models/types';

const { Title, Text } = Typography;

const severityColorMap: Record<string, string> = {
  critical: 'red',
  high: 'orange',
  medium: 'gold',
  low: 'green',
  info: 'blue',
  P0: 'red',
  P1: 'orange',
  P2: 'gold',
  P3: 'green',
};

/** Evidence item type */
interface EvidenceItem {
  confidence?: number;
  content?: string;
  [key: string]: unknown;
}

const DiagnosisPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [loading, setLoading] = useState(true);
  const [detail, setDetail] = useState<Diagnosis | null>(null);
  const [reportMarkdown, setReportMarkdown] = useState<string | null>(null);
  const [reportLoading, setReportLoading] = useState(false);

  useEffect(() => {
    if (!id) return;

    const fetchDetail = async () => {
      try {
        setLoading(true);
        const response = await diagnosisApi.get(Number(id));
        setDetail(response.data);
      } catch (err) {
        message.error('获取诊断详情失败');
      } finally {
        setLoading(false);
      }
    };

    fetchDetail();
  }, [id]);

  useEffect(() => {
    if (!id) return;

    const fetchReport = async () => {
      try {
        setReportLoading(true);
        const response = await diagnosisApi.getReport(Number(id));
        setReportMarkdown(response.data.report_markdown || null);
      } catch {
        // 报告可能不存在，静默处理
        setReportMarkdown(null);
      } finally {
        setReportLoading(false);
      }
    };

    fetchReport();
  }, [id]);

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '80px 0' }}>
        <Spin size="large" />
      </div>
    );
  }

  if (!detail) {
    return (
      <div style={{ padding: '40px 0' }}>
        <Empty description="未找到诊断详情" />
      </div>
    );
  }

  const {
    id: diagnosisId,
    alert_id,
    error_pattern,
    error_category,
    severity,
    confidence,
    root_cause_summary,
    evidence,
    conclusion_json,
  } = detail;

  return (
    <div style={{ padding: 24 }}>
      <Title level={3}>诊断详情</Title>

      {/* 顶部信息卡片 */}
      <Card title="基本信息" style={{ marginBottom: 24 }}>
        <Descriptions column={{ xs: 1, sm: 2, md: 3 }}>
          <Descriptions.Item label="诊断ID">{diagnosisId}</Descriptions.Item>
          <Descriptions.Item label="告警ID">{alert_id}</Descriptions.Item>
          <Descriptions.Item label="错误模式">{error_pattern}</Descriptions.Item>
          <Descriptions.Item label="错误分类">{error_category}</Descriptions.Item>
          <Descriptions.Item label="严重级别">
            <Tag color={severityColorMap[severity] || 'default'}>{severity}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="置信度">
            {typeof confidence === 'number' ? `${(confidence * 100).toFixed(1)}%` : confidence || '-'}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Row gutter={[24, 24]}>
        <Col xs={24} lg={12}>
          {/* 根因分析区域 */}
          <Card title="根因分析" style={{ marginBottom: 24 }}>
            <Text>{root_cause_summary || '暂无根因分析'}</Text>
          </Card>

          {/* 证据列表 */}
          {evidence && Array.isArray(evidence) && evidence.length > 0 && (
            <Card title="证据列表" style={{ marginBottom: 24 }}>
              <List
                dataSource={evidence as EvidenceItem[]}
                renderItem={(item: EvidenceItem, index: number) => (
                  <List.Item>
                    <List.Item.Meta
                      title={`证据 ${index + 1}${
                        item.confidence != null
                          ? `（置信度: ${typeof item.confidence === 'number' ? `${(item.confidence * 100).toFixed(1)}%` : item.confidence}）`
                          : ''
                      }`}
                      description={item.content || JSON.stringify(item)}
                    />
                  </List.Item>
                )}
              />
            </Card>
          )}
        </Col>

        <Col xs={24} lg={12}>
          {/* 诊断报告区域 */}
          <Card
            title="诊断报告"
            style={{ marginBottom: 24 }}
            extra={reportLoading && <Spin size="small" />}
          >
            {reportLoading ? (
              <div style={{ textAlign: 'center', padding: 40 }}>
                <Spin />
              </div>
            ) : reportMarkdown ? (
              <ReactMarkdown>{reportMarkdown}</ReactMarkdown>
            ) : (
              <Empty description="暂无诊断报告" />
            )}
          </Card>

          {/* 决策结果区域 */}
          {conclusion_json && typeof conclusion_json === 'object' && Object.keys(conclusion_json).length > 0 && (
            <Card title="决策结果">
              <Descriptions column={1} bordered size="small">
                {Object.entries(conclusion_json).map(([key, value]) => (
                  <Descriptions.Item key={key} label={key}>
                    {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                  </Descriptions.Item>
                ))}
              </Descriptions>
            </Card>
          )}
        </Col>
      </Row>
    </div>
  );
};

export default DiagnosisPage;
