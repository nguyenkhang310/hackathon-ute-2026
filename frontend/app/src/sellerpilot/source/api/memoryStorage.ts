const values = new Map<string, string>();
export default {
  async getItem(key: string) { return values.get(key) ?? null; },
  async setItem(key: string, value: string) { values.set(key, value); },
  async removeItem(key: string) { values.delete(key); },
  async multiGet(keys: string[]) { return keys.map(key => [key, values.get(key) ?? null] as const); },
  async multiSet(entries: string[][]) { entries.forEach(([key, value]) => values.set(key, value)); },
  async multiRemove(keys: string[]) { keys.forEach(key => values.delete(key)); },
};
