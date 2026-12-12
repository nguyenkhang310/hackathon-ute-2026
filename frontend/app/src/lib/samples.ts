import { Asset } from 'expo-asset';
import { File as LocalFile } from 'expo-file-system';
import { Platform } from 'react-native';
import type { Media } from './analysis';
const samples = {
  image: { module: require('../../assets/samples/message-otp.png'), name: 'tin-nhan-otp-mau.png', mime: 'image/png' },
  qr: { module: require('../../assets/samples/qr-invalid.png'), name: 'qr-mau.invalid.png', mime: 'image/png' },
  audio: { module: require('../../assets/samples/silence.wav'), name: 'im-lang-2.5-giay.wav', mime: 'audio/wav' },
};
export async function sampleMedia(kind: keyof typeof samples): Promise<Media> {
  const sample = samples[kind]; const asset = Asset.fromModule(sample.module); await asset.downloadAsync();
  const uri = asset.localUri ?? asset.uri;
  if (Platform.OS !== 'web') return { uri, name: sample.name, mime: sample.mime, size: new LocalFile(uri).size, owned: false };
  const response = await fetch(uri); if (!response.ok) throw new Error('Sample unavailable');
  const blob = await response.blob(); const file = new File([blob], sample.name, { type: sample.mime });
  return { uri, name: sample.name, mime: sample.mime, size: file.size, file, owned: false };
}
