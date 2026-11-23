#!/bin/sh
# 시험용: git p2s log <낱말...>  지난 기록에서 관련 높은 줄만 보여 준다. 그 밖의 명령은 진짜 p2s-snap.sh 로 넘긴다
# P2S_MODE: e1 = 맞는 줄 가운데 뒤 20줄 / e2 = 드문 낱말이 맞은 줄부터 8줄, 없으면 주제 목록 / e3 = e2 + 늘 주제 목록 / raw = 대화 원문에서 앞뒤 3줄까지
d=$(git rev-parse --git-common-dir)
if [ "$1" != log ]; then exec sh "$d/p2s-snap.sh" "$@"; fi
shift
f="$d/p2s-log.md"
mode=$(cat "$d/p2s-mode")
if [ $# = 0 ]; then echo "찾을 낱말을 적는다: git p2s log <낱말> <낱말>"; exit 0; fi
q=$(printf '%s ' "$@" | tr '_/,.()' '      ')
awk -v q="$q" -v mode="$mode" '
BEGIN { n = split(tolower(q), w, " ") }
{ line[NR] = $0; low = tolower($0); p = index($0, ": "); t = substr($0, 14, p - 14)
  if (p > 14 && !(t in seen)) { seen[t] = 1; topics = topics (topics ? ", " : "") t }
  for (i = 1; i <= n; i++) if (index(low, w[i])) { hit[NR, i] = 1; df[i]++ } }
END {
  for (r = 1; r <= NR; r++) { s = 0; for (i = 1; i <= n; i++) if ((r, i) in hit) s += 1 / df[i]; if (s > 0) { m++; sc[r] = s } }
  if (!m) { print "맞는 기록 없음." (mode != "e1" && mode != "raw" ? " 기록에 있는 주제: " topics : ""); exit }
  if (mode == "e1") { skip = m - 20; if (skip > 0) print "(" m "줄 가운데 뒤 20줄. 낱말을 좁힌다)"
    for (r = 1; r <= NR; r++) if (r in sc) if (skip-- <= 0) print line[r]; exit }
  top = (mode == "raw") ? 4 : 8
  for (k = 0; k < top && k < m; k++) { b = 0; for (r = 1; r <= NR; r++) if ((r in sc) && !(r in use) && (!b || sc[r] >= sc[b])) b = r; use[b] = 1 }
  if (m > top) print "(" m "줄 가운데 관련 높은 " top "줄)"
  if (mode == "raw") { for (r in use) for (j = r - 3; j <= r + 3; j++) if (j in line) show[j] = 1
    for (r = 1; r <= NR; r++) if (r in show) { if (last && r > last + 1) print "..."; print line[r]; last = r } }
  else for (r = 1; r <= NR; r++) if (r in use) print line[r]
  if (mode == "e3") print "기록에 있는 주제: " topics
}' "$f"
