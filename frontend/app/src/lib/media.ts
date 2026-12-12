import { Platform } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { File as LocalFile, Paths } from 'expo-file-system';
import type { Media } from './analysis';

export async function chooseFile(audio = false): Promise<Media | null> {
  const result = await DocumentPicker.getDocumentAsync({ type: audio ? ['audio/wav', 'audio/x-wav', 'audio/mpeg'] : ['image/png', 'image/jpeg'],
    multiple: false, copyToCacheDirectory: true });
  if (result.canceled) return null;
  const asset = result.assets[0];
  const mime = asset.mimeType || (audio ? (/\.mp3$/i.test(asset.name) ? 'audio/mpeg' : /\.wav$/i.test(asset.name) ? 'audio/wav' : '') : '');
  const size = asset.size ?? (Platform.OS !== 'web' ? new LocalFile(asset.uri).size : 0);
  return { uri: asset.uri, name: asset.name, mime, size, file: asset.file };
}
export async function takePhoto(): Promise<Media | null> {
  if (Platform.OS !== 'web') {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) throw new Error('Cần cho phép camera để chụp ảnh. Bạn vẫn có thể chọn ảnh có sẵn.');
  }
  const result = await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.85, exif: false });
  if (result.canceled) return null;
  const asset = result.assets[0];
  return { uri: asset.uri, name: asset.fileName || 'anh-kiem-tra.jpg', mime: asset.mimeType || 'image/jpeg',
    size: asset.fileSize ?? (Platform.OS !== 'web' ? new LocalFile(asset.uri).size : 0), file: asset.file };
}
export function releaseMedia(media: Media | null) {
  if (!media || media.owned === false) return;
  if (Platform.OS === 'web') {
    if (media.uri.startsWith('blob:')) URL.revokeObjectURL(media.uri);
    return;
  }
  try {
    if (media.uri.startsWith(Paths.cache.uri)) { const file = new LocalFile(media.uri); if (file.exists) file.delete(); }
  } catch { /* A revoked picker URI is already inaccessible. Never delete source-library files. */ }
}
