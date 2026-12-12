import { Platform } from 'react-native';
import { createAnalysisClient } from './api';

export const baseUrl = (Platform.OS === 'web' && __DEV__ ? '/api/v1' : process.env.EXPO_PUBLIC_API_URL)
  ?? (Platform.OS === 'web' ? '/api/v1' : Platform.OS === 'android'
    ? 'http://10.0.2.2:8000/api/v1' : 'http://127.0.0.1:8000/api/v1');

export const analysisClient = createAnalysisClient(baseUrl, Platform.OS !== 'web');
