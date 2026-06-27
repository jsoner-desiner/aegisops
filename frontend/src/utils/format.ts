import dayjs from 'dayjs';

/** Format ISO datetime to readable string */
export function formatDateTime(iso: string | undefined): string {
  if (!iso) return '-';
  return dayjs(iso).format('YYYY-MM-DD HH:mm:ss');
}

/** Format relative time */
export function formatRelativeTime(iso: string | undefined): string {
  if (!iso) return '-';
  return dayjs(iso).fromNow();
}

/** Format confidence as percentage */
export function formatConfidence(value: number | undefined): string {
  if (value === undefined || value === null) return '-';
  return `${(value * 100).toFixed(0)}%`;
}

/** Severity to color map */
export function severityColor(severity: string): string {
  const map: Record<string, string> = {
    P0: '#ff4d4f',
    P1: '#faad14',
    P2: '#1890ff',
    P3: '#52c41a',
  };
  return map[severity] || '#999';
}

/** Severity badge text */
export function severityLabel(severity: string): string {
  const map: Record<string, string> = {
    P0: '紧急',
    P1: '重要',
    P2: '一般',
    P3: '提示',
  };
  return map[severity] || severity;
}

/** Action to display label */
export function actionLabel(action: string): string {
  const map: Record<string, string> = {
    rerun: '自动重跑',
    rerun_with_approval: '按钮重跑',
    fix_code: '代码修复',
    investigate: '排查建议',
    escalate: '升级人工',
  };
  return map[action] || action;
}

/** Status to display label */
export function statusLabel(status: string): string {
  const map: Record<string, string> = {
    open: '未处理',
    diagnosing: '诊断中',
    resolved: '已恢复',
    escalated: '已升级',
    pending: '待审批',
    success: '成功',
    failed: '失败',
    cancelled: '已取消',
  };
  return map[status] || status;
}
