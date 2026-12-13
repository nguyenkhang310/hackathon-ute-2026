import { z } from 'zod';
import { analysisClient, baseUrl } from '@/lib/client';
import { RISK_LABEL, analysisSchema, type Analysis } from '@/lib/analysis';
import type { ApiResponse, AssistantAction, AssistantCheck, ChatData, ConversationDetail } from './types';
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

/** SENTINAL Live relay. The Gemini key stays on the backend; the app only streams audio. */
export function openSellerLiveSocket(_id: string, preferences: LivePreferences): WebSocket {
  const absolute = /^https?:\/\//i.test(baseUrl) ? baseUrl : `${globalThis.location?.origin ?? ''}${baseUrl}`;
  if (!/^https?:\/\//i.test(absolute)) throw new ApiError(503, 'Chưa xác định được địa chỉ máy chủ cho SENTINAL Live.');
  const socket = new WebSocket(absolute.replace(/\/$/, '').replace(/^http/i, 'ws') + '/assistant/live');
  socket.addEventListener('open', () => {
    socket.send(JSON.stringify({ type: 'start', language: preferences.language, voice: preferences.voice }));
  }, { once: true });
  return socket;
}

export type ApiRequestOptions = RequestInit & { timeoutMs?: number };
const conversations = new Map<string, ConversationDetail>();
const completed = new Map<string, ApiResponse<ChatData>>();
const active = new Map<string, AbortController>();
const listeners = new Set<(analysis: Analysis, kind: AssistantCheck['kind']) => void>();
export function subscribeAnalyses(listener: (analysis: Analysis, kind: AssistantCheck['kind']) => void) {
  listeners.add(listener); return () => { listeners.delete(listener); };
}
let sequence = 0;

const checkSchema = z.object({
  id: z.string().max(80), tool: z.enum(['check_message', 'check_link', 'check_job']),
  kind: z.enum(['message', 'link', 'job']), subject: z.string().max(400),
  status: z.enum(['done', 'error']), result: z.unknown().nullable(), error_vi: z.string().max(600).nullable(),
});
const replySchema = z.object({
  answer: z.string().max(4000),
  checks: z.array(checkSchema).max(6),
  actions: z.array(z.object({ type: z.literal('open_check'), kind: z.enum(['message', 'link', 'job', 'voice']), variant: z.string().max(20).optional() })).max(4),
  suggestions: z.array(z.string().max(120)).max(4),
  mode: z.enum(['ai', 'fallback']),
});

/** Short, deterministic reading of a backend result: verdict, ≤3 reasons, next step. */
export function checkSummary(result: Analysis): string {
  return [`SENTINAL đánh giá: ${RISK_LABEL[result.risk_level]}.`, ...result.reasons_vi.slice(0, 3).map(reason => `• ${reason}`),
    result.recommendations_vi[0] ? `Nên làm: ${result.recommendations_vi[0]}` : ''].filter(Boolean).join('\n');
}

function validChecks(raw: z.infer<typeof checkSchema>[]): AssistantCheck[] {
  return raw.map(check => {
    if (check.status !== 'done') return { ...check, result: null };
    const parsed = analysisSchema.safeParse(check.result);
    // Never show an unvalidated verdict; an unreadable result is reported as not checked.
    return parsed.success ? { ...check, result: parsed.data }
      : { ...check, status: 'error', result: null, error_vi: 'Chưa đọc được kết quả kiểm tra. Bạn thử lại nhé.' };
  });
}

function historyText(response: ChatData): string {
  const notes = (response.checks ?? []).map(check => check.result
    ? `[Kết quả SENTINAL cho "${check.subject}": ${RISK_LABEL[check.result.risk_level]}. ${check.result.reasons_vi.slice(0, 2).join(' ')}]`
    : `[Chưa kiểm tra được "${check.subject}"]`);
  return [response.answer, ...notes].filter(Boolean).join('\n').slice(0, 3900) || '(Đã trả lời)';
}

function chatHistory(conversation: ConversationDetail | undefined, message: string) {
  const turns = conversation?.turns.slice(-7) ?? [];
  const messages = turns.flatMap(turn => [
    { role: 'user' as const, text: turn.message.slice(0, 3900) || '(Tin nhắn)' },
    { role: 'assistant' as const, text: historyText(turn.response) },
  ]);
  messages.push({ role: 'user', text: message.slice(0, 3900) });
  while (messages.length > 1 && messages.reduce((total, item) => total + item.text.length, 0) > 22_000) messages.splice(0, 2);
  return messages;
}

async function askAssistant(message: string, conversation: ConversationDetail | undefined, signal: AbortSignal) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  signal.addEventListener('abort', cancel, { once: true });
  const timer = setTimeout(cancel, 120_000);
  try {
    const response = await fetch(`${baseUrl.replace(/\/$/, '')}/assistant/chat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store', signal: controller.signal,
      body: JSON.stringify({ messages: chatHistory(conversation, message) }),
    });
    if (response.status === 404) return null; // Older backend: keep the direct check below.
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { error?: { message_vi?: string; code?: string } } | null;
      throw new ApiError(response.status, body?.error?.message_vi || 'Trợ lý chưa trả lời được. Bạn thử lại nhé.', body?.error?.code);
    }
    const parsed = replySchema.safeParse(await response.json());
    if (!parsed.success) throw new ApiError(502, 'Chưa đọc được câu trả lời. Bạn thử lại nhé.');
    return { ...parsed.data, checks: validChecks(parsed.data.checks) };
  } catch (error) {
    if (signal.aborted) throw new ApiError(409, 'Đã hủy yêu cầu.', 'chat_cancelled');
    if (error instanceof ApiError) throw error;
    throw new ApiError(503, 'Chưa kết nối được SENTINAL. Kiểm tra mạng và máy chủ rồi thử lại.');
  } finally {
    clearTimeout(timer);
    signal.removeEventListener('abort', cancel);
  }
}

function emptyChat(id: string, answer: string): ChatData {
  return { run_id: ++sequence, conversation_id: id, answer, intent: 'unknown', mode: 'ai', provider: 'gemini', model: null,
    fallback_reason: null, tool: null, facts: {}, proposal: null, product_draft: null, integration_mode: 'local_store', suggestions: [] };
}

function saveTurn(id: string, message: string, response: ChatData) {
  const conversation: ConversationDetail = conversations.get(id) || { id, turns: [] };
  conversation.turns.push({ message, response, created_at: new Date().toISOString() });
  conversations.set(id, conversation);
}

function publish(checks: AssistantCheck[] | undefined) {
  for (const check of checks ?? []) if (check.result) listeners.forEach(listener => listener(check.result!, check.kind));
}

/** Record a check finished outside chat (image, QR, recording) so follow-up questions have context. */
export function recordCheckTurn(conversationId: string, message: string, check: AssistantCheck,
  actions: AssistantAction[] = []): ChatData {
  const response: ChatData = { ...emptyChat(conversationId, check.result ? checkSummary(check.result) : check.error_vi ?? ''),
    checks: [check], actions, suggestions: check.result && ['DANGEROUS', 'SUSPICIOUS'].includes(check.result.risk_level)
      ? ['Tôi lỡ làm theo rồi thì sao?', 'Báo cáo lừa đảo ở đâu?', 'Giải thích kỹ hơn giúp tôi'] : ['Giải thích kỹ hơn giúp tôi', 'Các chiêu lừa đảo hay gặp'] };
  saveTurn(conversationId, message, response);
  return response;
}

/** Keep spoken turns in the same history so typed follow-ups understand them. */
export function recordLiveTurn(conversationId: string, turn: ConversationDetail['turns'][number]) {
  const conversation: ConversationDetail = conversations.get(conversationId) || { id: conversationId, turns: [] };
  if (!conversation.turns.some(item => item.response.run_id === turn.response.run_id)) conversation.turns.push(turn);
  conversations.set(conversationId, conversation);
  publish(turn.response.checks);
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<ApiResponse<T>> {
  if (options.signal?.aborted) throw new ApiError(409, 'Đã hủy yêu cầu.', 'chat_cancelled');
  let data: unknown;
  if (path === '/chat') {
    const input = JSON.parse(String(options.body));
    if (completed.has(input.request_id)) return completed.get(input.request_id)! as ApiResponse<T>;
    const controller = new AbortController(); active.set(input.request_id, controller);
    const cancel = () => controller.abort(); options.signal?.addEventListener('abort', cancel, { once: true });
    try {
      const id = input.conversation_id || `sentinal-${++sequence}`;
      const reply = await askAssistant(input.message, conversations.get(id), controller.signal);
      let response: ChatData;
      if (reply) {
        response = { ...emptyChat(id, reply.answer), mode: reply.mode, fallback_reason: reply.mode === 'fallback' ? 'provider_unavailable' : null,
          suggestions: reply.suggestions, checks: reply.checks, actions: reply.actions };
      } else {
        const result = await analysisClient.analyze({ kind: 'message', text: input.message, media: null, linkMode: 'url', externalAudio: false }, controller.signal);
        if (result.status === 'ERROR') throw new ApiError(503, 'Chưa phân tích được. Bạn thử lại nhé.');
        response = { ...emptyChat(id, checkSummary(result)), checks: [{ id: result.case_id, tool: 'check_message', kind: 'message',
          subject: input.message.slice(0, 120), status: 'done', result, error_vi: null }] };
      }
      saveTurn(id, input.message, response);
      publish(response.checks);
      const envelope = { data: response }; completed.set(input.request_id, envelope);
      return envelope as ApiResponse<T>;
    } finally { active.delete(input.request_id); options.signal?.removeEventListener('abort', cancel); }
  } else if (path.startsWith('/chat/requests/')) {
    const id = path.split('/')[3];
    if (path.endsWith('/cancel')) { active.get(id)?.abort(); data = { request_id: id, status: 'cancelled', response: null, error: null }; }
    else if (completed.has(id)) data = { request_id: id, status: 'completed', response: completed.get(id), error: null };
    else throw new ApiError(404, 'Chưa có phản hồi cho yêu cầu này.');
  } else if (path === '/conversations') {
    data = { items: [...conversations.values()].map(c => ({ id: c.id, title: c.turns[0]?.message.slice(0, 60) || 'Cuộc trò chuyện', updated_at: c.turns.at(-1)?.created_at, turns: c.turns.length })) };
  } else if (path.startsWith('/conversations/')) {
    const id = decodeURIComponent(path.slice('/conversations/'.length));
    if (options.method === 'DELETE') { conversations.delete(id); data = { id, deleted: true }; }
    else if (options.method === 'PATCH') throw new ApiError(501, 'Chưa hỗ trợ ghim cuộc trò chuyện.');
    else { data = conversations.get(id); if (!data) throw new ApiError(404, 'Cuộc trò chuyện không còn trong phiên.'); }
  } else throw new ApiError(501, 'Thao tác này chưa được nối vào SENTINAL.');
  return { data } as ApiResponse<T>;
}
