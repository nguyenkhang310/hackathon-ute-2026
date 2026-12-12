import { analysisSchema, buildRequest, type Analysis, type Submission } from './analysis';

export type ErrorKind = 'network' | 'timeout' | 'cancelled' | 'unsupported' | 'too_large' | 'invalid' | 'rate_limited' | 'server' | 'response';
export const ERROR_MESSAGE: Record<ErrorKind, string> = {
  network: 'Chưa kết nối được dịch vụ. Kiểm tra mạng rồi thử lại.',
  timeout: 'Kiểm tra lâu hơn dự kiến. Bạn có thể thử lại.', cancelled: 'Đã hủy kiểm tra.',
  unsupported: 'Dịch vụ chưa hỗ trợ nội dung này. Hãy thử tin nhắn hoặc ảnh PNG/JPEG.',
  too_large: 'Tệp vượt giới hạn. Dùng tệp tối đa 10 MB, ảnh 20 MP hoặc bản ghi 60 giây.',
  invalid: 'Nội dung chưa hợp lệ. Kiểm tra lại rồi gửi.',
  rate_limited: 'Bạn kiểm tra hơi nhanh. Chờ một phút rồi thử lại.',
  server: 'Dịch vụ đang gián đoạn. Nội dung của bạn vẫn được giữ để thử lại.',
  response: 'Chưa đọc được kết quả. Hãy thử lại sau.',
};
export class ApiError extends Error {
  constructor(public kind: ErrorKind) { super(ERROR_MESSAGE[kind]); this.name = 'ApiError'; }
}
export function createAnalysisClient(baseUrl: string, native: boolean, fetcher: typeof fetch = fetch, timeoutMs = 65000) {
  const base = baseUrl.replace(/\/$/, '');
  return {
    async analyze(draft: Submission, callerSignal: AbortSignal): Promise<Analysis> {
      if (callerSignal.aborted) throw new ApiError('cancelled');
      const request = buildRequest(draft, native);
      const controller = new AbortController();
      let timedOut = false;
      const cancel = () => controller.abort();
      callerSignal.addEventListener('abort', cancel, { once: true });
      const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs);
      try {
        const response = await fetcher(`${base}/analyze`, { method: 'POST', ...request, signal: controller.signal, cache: 'no-store' });
        if (!response.ok) {
          const kind: ErrorKind = response.status === 415 ? 'unsupported' : response.status === 413 ? 'too_large'
            : [400, 422].includes(response.status) ? 'invalid' : response.status === 429 ? 'rate_limited'
              : response.status === 504 ? 'timeout' : 'server';
          throw new ApiError(kind);
        }
        try {
          const parsed = analysisSchema.parse(await response.json());
          if (controller.signal.aborted) throw new Error('aborted');
          return parsed;
        }
        catch { throw new ApiError('response'); }
      } catch (error) {
        if (callerSignal.aborted) throw new ApiError('cancelled');
        if (timedOut) throw new ApiError('timeout');
        if (error instanceof ApiError) throw error;
        throw new ApiError('network');
      } finally {
        clearTimeout(timer); callerSignal.removeEventListener('abort', cancel);
      }
    },
  };
}
