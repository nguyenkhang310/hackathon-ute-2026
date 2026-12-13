#!/bin/bash
# Build public/demo/live.mp4 from the rec-live.js outputs (run from .playwright-mcp/live).
# Offsets (ms since page creation) come from the script result: greeting play, mic start + 1 s
# leading silence in mic.wav, assistant tap recorder anchored to the first reply playback.
V=$(ls ../vid/c17-live/*.webm); G=../../frontend/app/src/sellerpilot/assets/live-greetings/vi-female.mp3
ffmpeg -y -f lavfi -t 66 -i anullsrc=r=48000:cl=mono -i "$G" -i user_q1.wav -i assistant.wav -filter_complex \
 "[1]aresample=48000,aformat=channel_layouts=mono,adelay=16439[g];[2]adelay=22871[u];[3]adelay=21871[a];[0][g][u][a]amix=inputs=4:normalize=0:duration=first,alimiter=limit=0.95[mix]" \
 -map "[mix]" -c:a pcm_s16le mix.wav
# Only 2 s of the "checking" wait (33.6 -> 35.6 s) is cut; the reply now plays while it streams.
ffmpeg -y -i "$V" -i mix.wav -filter_complex \
 "[0:v]trim=10.5:33.6,setpts=PTS-STARTPTS,crop=588:1186:0:0[v0];[0:v]trim=35.6:50.2,setpts=PTS-STARTPTS,crop=588:1186:0:0[v1];[1:a]atrim=10.5:33.6,asetpts=PTS-STARTPTS[a0];[1:a]atrim=35.6:50.2,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[vc][a];[vc]format=yuv420p[v]" \
 -map "[v]" -map "[a]" -c:v libx264 -preset slow -crf 22 -r 25 -c:a aac -b:a 128k -movflags +faststart ../../presentation/public/demo/live.mp4
