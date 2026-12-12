import { StyleSheet } from 'react-native';
import { Glass } from '@/components/ui';
import { DOCK_RADIUS } from './dockGeometry';

export function DockMaterial(_props: { dark: boolean; opaque: boolean }) {
  return <Glass style={[StyleSheet.absoluteFill, { borderRadius: DOCK_RADIUS }]} />;
}
