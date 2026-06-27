import axios from 'axios';
import type { Alert, Diagnosis, Decision, DashboardMetrics, PaginatedResponse } from '@/models/types';

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor
api.interceptors.request.use((config) => {
  // Add auth token if available
  const token = localStorage.getItem('aegisops_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Handle auth error
      localStorage.removeItem('aegisops_token');
    }
    return Promise.reject(error);
  }
);

/** Alert APIs */
export const alertApi = {
  list: (params?: { source?: string; status?: string; severity?: string; limit?: number; offset?: number }) =>
    api.get<PaginatedResponse<Alert>>('/alerts', { params }),
  get: (alertId: string) => api.get<Alert>(`/alerts/${alertId}`),
  create: (data: Partial<Alert>) => api.post('/alerts', data),
};

/** Diagnosis APIs */
export const diagnosisApi = {
  get: (id: number) => api.get<Diagnosis>(`/diagnoses/${id}`),
  getReport: (id: number) => api.get<{ report_markdown: string }>(`/diagnoses/${id}/report`),
};

/** Decision APIs */
export const decisionApi = {
  list: (params?: { limit?: number; offset?: number }) =>
    api.get<PaginatedResponse<Decision>>('/decisions', { params }),
  approve: (id: number, approved: boolean, approver?: string) =>
    api.post(`/decisions/${id}/approve`, { approved, approver }),
  execute: (id: number) => api.post(`/decisions/${id}/execute`),
};

/** Dashboard APIs */
export const dashboardApi = {
  metrics: () => api.get<DashboardMetrics>('/dashboard/metrics'),
};

export default api;
