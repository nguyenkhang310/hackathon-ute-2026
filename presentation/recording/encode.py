import glob, json, subprocess, sys, os
ROOT = 'd:/hackathon/hackathon-ute-2026'
VID = ROOT + '/.playwright-mcp/vid'
OUT = ROOT + '/presentation/public/demo'
# name: (segments [(a,b)], crop or None, scale_w)
CLIPS = {
 'ext':     ('c0-ext',     [(1.5, None)], (630, 1140), 630),
 'link':    ('c1-link',    [(2.0, None)], None, 1600),
 'message': ('c2-message', [(2.0, 13.4), (23.6, None)], None, 1600),
 'job':     ('c3-job',     [(2.0, 9.6), (13.1, None)], None, 1600),
 'jobok':   ('c4-jobok',   [(2.3, 11.5), (16.5, None)], None, 1600),
 'voice':   ('c5-voice',   [(2.0, 9.3), (13.4, None)], None, 1600),
 'mobile':  ('c6-mobile',  [(3.4, 9.0), (17.6, 28.4), (32.4, None)], (584, 1266), 584),
 'qr':      ('c9-qr',      [(2.2, None)], None, 1600),
 'satext':  ('c10-satext', [(2.0, 9.0), (37.4, None)], None, 1600),
 'saimage': ('c11-saimage', [(2.2, 9.0), (48.9, None)], None, 1600),
 'jobt5':   ('c12-jobt5',  [(2.0, None)], None, 1600),
 'jobt1':   ('c13-jobt1',  [(2.0, None)], None, 1600),
 'voice2':  ('c14-voice',  [(2.0, 22.5), (32.6, None)], None, 1600),
 'defense': ('c16-defense', [(2.7, 8.3), (18.9, None)], None, 1600),
 'app':     ('c18-app',    [(11.0, None)], (588, 1186), 588),
 'expo':    ('c15-expo',   [(11.9, None)], (588, 1188), 588),
 'gateway': ('c7-gateway', [(3.4, None)], None, 1600),
 'agents':  ('c8-agents',  [(2.6, None)], None, 1600),
}
def dur(f):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]).decode().strip())
AUDIO = {'voice2': ('d:/hackathon/hackathon-ute-2026/docs-nghia/voice-data/scenarios/bao_tai_nan.wav', 6.38 - 2.0)}
ONLY = set(sys.argv[1:])
meta = {}
for name,(d,segs,crop,w) in CLIPS.items():
    if ONLY and name not in ONLY: continue
    src = glob.glob(f'{VID}/{d}/*.webm'); assert len(src)==1, (d, src); src=src[0]
    D = dur(src) - 0.2
    parts=[]; fc=[]; kept=[]
    for i,(a,b) in enumerate(segs):
        b = D if b is None else b
        pre = f'crop={crop[0]}:{crop[1]}:0:0,' if crop else ''
        fc.append(f'[0:v]trim={a}:{b},setpts=PTS-STARTPTS,{pre}scale={w}:-2:flags=lanczos[v{i}]')
        kept.append((a,b))
    n=len(segs)
    fc.append(''.join(f'[v{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0,format=yuv420p[out]')
    out=f'{OUT}/{name}.mp4'
    if name in AUDIO:
        wav, at = AUDIO[name]
        fc.append(f'[1:a]adelay={int(at*1000)}|{int(at*1000)},apad[aout]')
        subprocess.check_call(['ffmpeg','-y','-v','error','-i',src,'-i',wav,'-filter_complex',';'.join(fc),'-map','[out]','-map','[aout]','-shortest','-c:v','libx264','-preset','slow','-crf','23','-r','25','-c:a','aac','-b:a','128k','-movflags','+faststart',out])
    else:
        subprocess.check_call(['ffmpeg','-y','-v','error','-i',src,'-filter_complex',';'.join(fc),'-map','[out]','-c:v','libx264','-preset','slow','-crf','23','-r','25','-movflags','+faststart','-an',out])
    cut = sum(kept[i+1][0]-kept[i][1] for i in range(n-1))
    # boundaries of cuts in output timeline
    t=0; joins=[]
    for i,(a,b) in enumerate(kept):
        t += b-a
        if i<n-1: joins.append(round(t,2))
    total = dur(out)
    subprocess.check_call(['ffmpeg','-y','-v','error','-sseof','-0.3','-i',out,'-frames:v','1','-q:v','3',f'{OUT}/{name}.jpg'])
    meta[name]={'src':d,'segments':kept,'cut_seconds':round(cut,1),'joins':joins,'duration':round(total,2),'bytes':os.path.getsize(out)}
    print(name, meta[name])
old = json.load(open(f'{OUT}/clips.json')) if os.path.exists(f'{OUT}/clips.json') else {}
old.update(meta)
json.dump(old, open(f'{OUT}/clips.json','w'), indent=1)
