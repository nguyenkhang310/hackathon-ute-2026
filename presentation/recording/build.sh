#!/bin/bash
# usage: build.sh name W H [ctxkind]
name=$1; W=${2:-1600}; H=${3:-842}; kind=${4:-normal}
dir="d:/hackathon/hackathon-ute-2026/.playwright-mcp/vid/$name"
if [ "$kind" = normal ]; then
 CTX="await page.context().browser().newContext({ viewport:{width:VW,height:VH}, deviceScaleFactor:1, locale:'vi-VN', recordVideo:{ dir:'$dir', size:{width:VW,height:VH} } })"
else
 CTX="$kind"
fi
sed -e "s|__VW__|$W|; s|__VH__|$H|; s|__CTX__|$CTX|" head.js > "$name.js"
cat "body-$name.js" tail.js >> "$name.js"
echo built "$name.js"
