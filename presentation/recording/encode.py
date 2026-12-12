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
 'gateway': ('c7-gateway', [(3.4, None)], None, 1600),
 'agents':  ('c8-agents',  [(2.6, None)], None, 1600),
}
def dur(f):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]).decode().strip())
meta = {}
for name,(d,segs,crop,w) in CLIPS.items():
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
json.dump(meta, open(f'{OUT}/clips.json','w'), indent=1)
