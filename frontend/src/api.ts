export type User = { id: number; email: string; full_name: string; role: 'client' | 'employee' | 'admin' };
export type EquipmentType = { id: number; category_id: number; name: string; description: string | null; hourly_rate: string; daily_rate: string; late_fee_per_hour: string; deposit: string };
export type Category = { id: number; name: string; description: string | null };
export const token = () => localStorage.getItem('token');
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...(token() ? { Authorization: `Bearer ${token()}` } : {}), ...options.headers } });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail?.error?.message ?? 'Ошибка запроса');
  return data;
}
