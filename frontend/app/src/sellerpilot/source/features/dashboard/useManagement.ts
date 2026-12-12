import { useCallback, useMemo, useState } from 'react';
import { useApp } from '@/state/app-state';
import { CHECKS } from '@/lib/analysis';
import type { ManagementData } from '../../api/types';
import { shiftDay, todayInShop } from './dates';

// Adapt the existing session to the original SellerPilot dashboard geometry.
// No shop records or sample activity are added to the application.
export function useManagement(_live: boolean) {
  const { history } = useApp();
  const [days, setDays] = useState(1);
  const [selectedDate, setDate] = useState<string | null>(null);
  const today = todayInShop();
  const [revision, setRevision] = useState(0);
  const data = useMemo<ManagementData>(() => {
    const to = selectedDate || today;
    const from = shiftDay(to, -(days - 1));
    const dateOf = (created: number) => new Date(created).toLocaleDateString('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' });
    const rows = history.filter(row => dateOf(row.createdAt) >= from && dateOf(row.createdAt) <= to);
    const count = (risk: string) => rows.filter(row => row.analysis.risk_level === risk).length;
    const allCount = (risk: string) => history.filter(row => row.analysis.risk_level === risk).length;
    return {
      shop: { name: 'Astra.ShipCODE', slug: 'sentinal', rating: 0, followers: 0, location: 'ShipCODE SENTINAL', vacation_mode: false },
      days, from_date: from, to_date: to, selected_date: selectedDate, timezone: 'Asia/Ho_Chi_Minh', updated_at: new Date().toISOString(),
      order_value_vnd: rows.length, order_count: count('DANGEROUS'), delivered_value_vnd: count('SAFE'),
      average_order_vnd: count('SUSPICIOUS'), cancelled_count: count('UNKNOWN'), previous_value_vnd: 0, change_percent: null,
      series: Array.from({ length: days === 1 ? 24 : days }, (_, index) => {
        const date = days === 1 ? to + 'T' + String(index).padStart(2, '0') + ':00' : shiftDay(from, index);
        return { date, value: rows.filter(row => days === 1
          ? Number(new Date(row.createdAt).toLocaleTimeString('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit' })) === index
          : dateOf(row.createdAt) === date).length };
      }),
      order_status_counts: { pending: count('DANGEROUS'), paid: count('SUSPICIOUS'), shipped: count('UNKNOWN'), delivered: count('SAFE'), cancelled: 0, returned: 0 },
      tasks: { pending_orders: allCount('DANGEROUS'), packing_orders: allCount('SUSPICIOUS'), shipping_orders: allCount('UNKNOWN'),
        low_stock_products: history.filter(row => row.analysis.status !== 'ANALYZED').length, unanswered_reviews: 0 },
      active_products: CHECKS.length, top_products: CHECKS.map((check, index) => ({ id: index + 1, name: check.title, sku: check.detail,
        price_vnd: 0, stock: 0, sold_count: 0, image_url: null, rating: 0, status: 'active' })), integration_mode: 'local_store',
    };
  }, [history, days, selectedDate, today, revision]);
  const onDays = useCallback((value: number) => { setDays(value); setDate(null); }, []);
  const onDate = useCallback((date: string) => { setDays(1); setDate(date); }, []);
  const refresh = useCallback(async () => { setRevision(value => value + 1); }, []);
  return { data, days, selectedDate, onDate, onDays, refresh, pullRefresh: refresh, loading: false, refreshing: false, error: '' };
}
