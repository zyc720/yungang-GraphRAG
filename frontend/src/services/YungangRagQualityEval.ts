import api from '../API/Index';
import { getEmbeddingModel, getEmbeddingProvider } from '../utils/EmbeddingConfigUtils';

export type YungangRagQualityEvalResponse = {
  dataset_path: string;
  mode: string;
  model: string;
  total_questions: number;
  succeeded: number;
  failed: number;
  elapsed_seconds: number;
  summary: Record<string, number | string>;
  details: Array<Record<string, number | string>>;
};

export type YungangRagQualityEvalTask = {
  task_id: string;
  status: 'running' | 'completed' | 'failed' | 'cancel_requested' | 'canceled';
  phase: string;
  cancel_requested?: boolean;
  completed: number;
  total: number;
  current_qa_id: string;
  started_at: string;
  elapsed_seconds: number;
  result: YungangRagQualityEvalResponse | null;
  error: string;
};

export const runYungangRagQualityEval = async (model: string, mode: string) => {
  const formData = new FormData();
  formData.append('model', model ?? '');
  formData.append('mode', mode ?? 'graph+vector+fulltext');
  formData.append('embedding_provider', getEmbeddingProvider());
  formData.append('embedding_model', getEmbeddingModel());

  return api.post<{
    status: string;
    message?: string;
    error?: string;
    data?: YungangRagQualityEvalTask;
  }>('/yungang/rag_quality_eval', formData);
};

export const getYungangRagQualityEvalTask = async (taskId: string) => {
  return api.get<{
    status: string;
    message?: string;
    error?: string;
    data?: YungangRagQualityEvalTask;
  }>(`/yungang/rag_quality_eval/${taskId}`);
};

export const cancelYungangRagQualityEvalTask = async (taskId: string) => {
  return api.post<{
    status: string;
    message?: string;
    error?: string;
    data?: YungangRagQualityEvalTask;
  }>(`/yungang/rag_quality_eval/${taskId}/cancel`);
};
