import { useState } from 'react';
import { Modal, Pressable, ScrollView, Switch, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { CHECKS, RISK_LABEL } from '@/lib/analysis';
import { useApp } from '@/state/app-state';
import { useTheme } from '../../theme/ThemeProvider';
import { dockContentInset } from '../../components/layout/dockGeometry';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { ManagementData } from '../../api/types';
import type { ManagementRoute } from './DashboardScreen';

type Props = { route: ManagementRoute | null; onClose: () => void; onOpen: (route: ManagementRoute) => void;
  onStore: (path: string) => void; darkMode: boolean; onDarkMode: (value: boolean) => void;
  embedded?: boolean; active?: boolean; data?: ManagementData | null; onAsk?: (message: string) => void;
  onRefresh?: () => void; connectionError?: string; refreshing?: boolean; revision?: number };
export function ManagementSheet({ route, onClose, onStore, darkMode, onDarkMode, embedded = false }: Props) {
  const { ui, IOS, BRAND } = useTheme();
  const { history, saveHistory, setSaveHistory } = useApp();
  const [query, setQuery] = useState(''); const [risk, setRisk] = useState('ALL');
  const insets = useSafeAreaInsets();
  if (!route) return null;
  const checks = route.kind === 'products'; const settings = route.kind === 'settings';
  const title = checks ? 'Kiểm tra' : settings ? 'Cài đặt' : route.kind === 'tasks' ? 'Cần chú ý' : 'Lịch sử';
  const rows = history.filter(row => (risk === 'ALL' || row.analysis.risk_level === risk)
    && (row.analysis.reasons_vi.join(' ') + CHECKS.find(check => check.id === row.kind)?.title).toLocaleLowerCase('vi').includes(query.toLocaleLowerCase('vi')));
  const body = <View accessibilityViewIsModal={!embedded} style={embedded ? { flex: 1 } : [ui.sheet, { paddingBottom: Math.max(insets.bottom, 16) }]}>
    {!embedded && <View style={ui.sheetHandle} />}
    <View style={ui.sheetHeader}><Text accessibilityRole="header" style={[embedded ? ui.title : ui.sheetTitle, { flex: 1 }]}>{title}</Text>
      {!embedded && <Pressable accessibilityRole="button" accessibilityLabel="Đóng bảng" onPress={onClose} style={ui.circleButton}><Ionicons name="close" size={23} color={IOS.label} /></Pressable>}
    </View>
    {!settings && <View style={ui.search}><Ionicons name="search" size={20} color={IOS.secondary} /><TextInput accessibilityLabel="Tìm kiếm" placeholder={checks ? 'Tìm loại kiểm tra…' : 'Tìm kết quả…'} value={query} onChangeText={setQuery} placeholderTextColor={IOS.secondary} style={ui.searchInput} /></View>}
    {!checks && !settings && <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, maxHeight: 58 }} contentContainerStyle={{ paddingHorizontal: 22, gap: 8, paddingBottom: 12 }}>
      {['ALL', 'DANGEROUS', 'SUSPICIOUS', 'SAFE', 'UNKNOWN'].map(value => <Pressable accessibilityRole="button" accessibilityState={{ selected: risk === value }} key={value} onPress={() => setRisk(value)} style={[ui.orderChip, risk === value && { borderColor: BRAND.orange, backgroundColor: BRAND.orangeSoft }]}><Text style={ui.orderChipText}>{value === 'ALL' ? 'Tất cả' : RISK_LABEL[value as keyof typeof RISK_LABEL]}</Text></Pressable>)}
    </ScrollView>}
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[ui.sheetScroll, { paddingBottom: embedded ? dockContentInset(insets.bottom) : 24 }]}>
      {checks ? CHECKS.filter(check => (check.title + check.detail).toLowerCase().includes(query.toLowerCase())).map(check => <Pressable key={check.id} accessibilityRole="button" accessibilityLabel={check.title} onPress={() => onStore('/product/' + (CHECKS.findIndex(item => item.id === check.id) + 1))} style={ui.listCard}>
        <View style={ui.row}><View style={[ui.productImage, { alignItems: 'center', justifyContent: 'center' }]}><Ionicons name={check.id === 'message' ? 'chatbubble-outline' : check.id === 'link' ? 'qr-code-outline' : check.id === 'job' ? 'briefcase-outline' : 'mic-outline'} size={26} color={BRAND.navy} /></View><View style={ui.grow}><Text style={ui.productName}>{check.title}</Text><Text style={ui.productMeta}>{check.detail}</Text></View><Ionicons name="chevron-forward" size={18} color={IOS.secondary} /></View>
      </Pressable>) : settings ? <>
        <View style={ui.listCard}><Text style={ui.listTitle}>Astra.ShipCODE</Text><Text style={ui.caption}>ShipCODE SENTINAL</Text></View>
        <View style={[ui.listCard, ui.between]}><View style={ui.row}><Ionicons name="moon-outline" size={21} color={BRAND.navy} /><Text style={ui.productName}>Giao diện tối</Text></View><Switch accessibilityLabel="Giao diện tối" value={darkMode} onValueChange={onDarkMode} /></View>
        <View style={[ui.listCard, ui.between]}><Text style={[ui.productName, ui.grow]}>Giữ lịch sử trong phiên</Text><Switch accessibilityLabel="Giữ lịch sử trong phiên" value={saveHistory} onValueChange={setSaveHistory} /></View>
        <View style={ui.grouped}>{[['Cẩm nang an toàn', '/guide'], ['Đã lỡ chuyển tiền?', '/article?id=transfer'], ['Dữ liệu và tùy chọn', '/settings']].map(([label, path]) => <Pressable key={path} accessibilityRole="button" onPress={() => { onClose(); router.push(path as '/guide'); }} style={ui.task}><Ionicons name="shield-checkmark-outline" size={22} color={BRAND.navy} /><Text style={ui.taskTitle}>{label}</Text><Ionicons name="chevron-forward" size={17} color={IOS.secondary} /></Pressable>)}</View>
      </> : rows.length ? rows.map(row => <Pressable key={row.analysis.case_id} accessibilityRole="button" accessibilityLabel={`Mở kết quả ${row.analysis.case_id}`} onPress={() => { onClose(); router.push({ pathname: '/result', params: { id: row.analysis.case_id } }); }} style={ui.orderCard}>
        <View style={ui.orderSummary}><View style={ui.between}><Text style={[ui.listTitle, ui.grow]}>{CHECKS.find(check => check.id === row.kind)?.title}</Text><View style={[ui.orderStatus, { backgroundColor: BRAND.orangeSoft }]}><Text style={{ color: row.analysis.risk_level === 'DANGEROUS' ? IOS.red : BRAND.orangeInk, fontSize: 12 }}>{RISK_LABEL[row.analysis.risk_level]}</Text></View></View><Text numberOfLines={2} style={ui.productName}>{row.analysis.reasons_vi[0] || 'Chưa đủ dữ liệu'}</Text><View style={ui.between}><Text style={ui.caption}>{new Date(row.createdAt).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}</Text><Text style={ui.productPrice}>{row.analysis.signals.length} dấu hiệu</Text></View>{row.analysis.analysis_mode === 'MOCK' && <Text style={ui.caption}>Dữ liệu giả lập</Text>}</View>
      </Pressable>) : <View style={[ui.center, { paddingVertical: 48 }]}><Ionicons name="time-outline" size={36} color={IOS.secondary} /><Text style={ui.listTitle}>Chưa có kết quả</Text><Text style={ui.caption}>Kết quả kiểm tra sẽ xuất hiện tại đây.</Text></View>}
    </ScrollView>
  </View>;
  return embedded ? body : <Modal visible transparent animationType="slide" onRequestClose={onClose}><View style={ui.modalOverlay}>{body}</View></Modal>;
}
