import { analysisClient } from '@/lib/client';
import { RISK_LABEL, type Analysis } from '@/lib/analysis';
import type { ApiResponse, ChatData, ConversationDetail } from './types';
import type { LivePreferences } from '../features/assistant/live/locale';

export const API_URL = 'sentinal-local-ui';
export const API_ORIGIN = '';
export const STORE_URL = '';
export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly code?: string) { super(message); }
}
export const productImageUrl = (value: string | null) => value || undefined;
export const privateMediaHeaders = (_uri: string): Record<string, string> => ({});
export function setAccessToken(_token: string | null) { /* Template auth is not mounted. */ }
export function onUnauthorized(_handler?: () => void) { /* SENTINAL keeps its existing authentication boundary. */ }
export function openSellerLiveSocket(_id: string, _preferences: LivePreferences): WebSocket { throw new ApiError(501, 'Chưa nối hội thoại Live cho SENTINAL.'); }
export type ApiRequestOptions = RequestInit & { timeoutMs?: number };
const conversations = new Map<string, ConversationDetail>();
const completed = new Map<string, ApiResponse<ChatData>>();
const active = new Map<string, AbortController>();
const listeners = new Set<(analysis: Analysis) => void>();
export function subscribeAnalyses(listener: (analysis: Analysis) => void) { listeners.add(listener); return () => { listeners.delete(listener); }; }
let sequence = 0;
export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<ApiResponse<T>> {
  if (options.signal?.aborted) throw new ApiError(409, 'Đã hủy yêu cầu.', 'chat_cancelled');
  let data: unknown;
  if (path === '/chat') {
    const input = JSON.parse(String(options.body));
    if (completed.has(input.request_id)) return completed.get(input.request_id)! as ApiResponse<T>;
    const controller = new AbortController(); active.set(input.request_id, controller);
    const cancel = () => controller.abort(); options.signal?.addEventListener('abort', cancel, { once: true });
    try {
      const result = await analysisClient.analyze({ kind: 'message', text: input.message, media: null, linkMode: 'url', externalAudio: false }, controller.signal);
      if (result.status === 'ERROR') throw new ApiError(503, 'Chưa phân tích được. Bạn thử lại nhé.');
      const id = input.conversation_id || `sentinal-${++sequence}`;
      const answer = [RISK_LABEL[result.risk_level], result.analysis_mode === 'MOCK' ? 'Dữ liệu giả lập.' : result.analysis_mode === 'RULES_ONLY' ? 'Đối chiếu bằng quy tắc.' : '',
        result.status !== 'ANALYZED' ? 'Cần xác minh thêm.' : '', ...result.reasons_vi,
        ...result.signals.filter(s => s.evidence).slice(0, 2).map(s => `“${s.evidence}”`), ...result.recommendations_vi,
        ...result.limitations_vi].filter(Boolean).join('\n\n');
      const response: ChatData = { run_id: ++sequence, conversation_id: id, answer, intent: 'unknown', mode: result.analysis_mode === 'REAL' ? 'ai' : 'fallback',
        provider: result.analysis_mode === 'REAL' ? 'gemini' : 'deterministic_parser', model: null, fallback_reason: null, tool: null, facts: {}, proposal: null,
        product_draft: null, integration_mode: 'local_store', suggestions: [] };
      const conversation: ConversationDetail = conversations.get(id) || { id, turns: [] };
      conversation.turns.push({ message: input.message, response, created_at: new Date().toISOString() }); conversations.set(id, conversation);
      listeners.forEach(listener => listener(result));
      const envelope = { data: response }; completed.set(input.request_id, envelope);
      return envelope as ApiResponse<T>;
    } finally { active.delete(input.request_id); options.signal?.removeEventListener('abort', cancel); }
  } else if (path.startsWith('/chat/requests/')) {
    const id = path.split('/')[3];
    if (path.endsWith('/cancel')) { active.get(id)?.abort(); data = { request_id: id, status: 'cancelled', response: null, error: null }; }
    else if (completed.has(id)) data = { request_id: id, status: 'completed', response: completed.get(id), error: null };
    else throw new ApiError(404, 'Chưa có phản hồi cho yêu cầu này.');
  } else if (path === '/conversations') {
    data = { items: [...conversations.values()].map(c => ({ id: c.id, title: c.turns[0]?.message.slice(0, 60) || 'Cuộc kiểm tra', updated_at: c.turns.at(-1)?.created_at, turns: c.turns.length })) };
  } else if (path.startsWith('/conversations/')) {
    const id = decodeURIComponent(path.slice('/conversations/'.length));
    if (options.method === 'DELETE') { conversations.delete(id); data = { id, deleted: true }; }
    else if (options.method === 'PATCH') throw new ApiError(501, 'Chưa hỗ trợ ghim cuộc kiểm tra.');
    else { data = conversations.get(id); if (!data) throw new ApiError(404, 'Cuộc kiểm tra không còn trong phiên.'); }
  } else throw new ApiError(501, 'Thao tác này chưa được nối vào SENTINAL.');
  return { data } as ApiResponse<T>;
}
