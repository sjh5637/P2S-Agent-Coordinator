# 저장: .p2s/busy.tsv 표 하나(탭으로 나눈 줄). awk 하나가 읽고 고치고 새 표로 바꿔 놓는다
B=$s/busy.tsv
EACH=
# 잡은 쪽이 바뀌지 않은 채 5초가 지나면 잡은 채 죽은 것으로 보고 걷어 낸다(붐벼서 오래 기다리는 것과 가린다)
lock() {
  i=0; h0=-
  until mkdir "$B.lock" 2>/dev/null; do
    h=
    read -r h 2>/dev/null < "$B.lock/by" || true
    if [ "$h" = "$h0" ]; then i=$((i + 1)); else i=0; h0=$h; fi
    if [ $i -gt 50 ]; then rm -rf "$B.lock"; i=0; fi
    sleep 0.1
  done
  echo "$$ $now" > "$B.lock/by"
}
unlock() { rm -rf "$B.lock"; }
dump() { cat "$B" 2>/dev/null || true; }
# $T.want 의 파일 가운데 남과 안 겹치는 것을 쓰고($T.got), 겹치는 것을 $T.hit·$T.hitby 에 적는다. 바뀐 표는 $T.db
claim() {
  lock
  touch "$B"
  : > "$T.got"; : > "$T.hit"; : > "$T.hitby"; : > "$T.db"
  P2S_T=$1 P2S_W=$who awk -v BINMODE=3 -F '\t' -v me="$mf" -v now="$(date +%s)" -v base="$T" '
    function glob(p, x,   n, z, i, k) {
      if (!index(p, "*")) return 0
      n = split(p, z, "[*]")
      if (substr(x, 1, length(z[1])) != z[1]) return 0
      x = substr(x, length(z[1]) + 1)
      for (i = 2; i < n; i++) if (z[i] != "") { k = index(x, z[i]); if (!k) return 0; x = substr(x, k + length(z[i])) }
      return length(x) >= length(z[n]) && substr(x, length(x) - length(z[n]) + 1) == z[n]
    }
    function same(a, b) { return a == b || index(a, b "/") == 1 || index(b, a "/") == 1 || glob(a, b) || glob(b, a) }
    BEGIN { OFS = "\t" }
    FILENAME == ARGV[1] { row[++n] = $0; p[n] = $1; m[n] = $2; at[n] = $5; st[n] = $6; if ($2 == me && $6 == "work") task = $4; next }
    !dup[$0]++ {
      by = ""
      for (i = 1; i <= n; i++) if (m[i] != me && st[i] == "work" && same($0, p[i])) by = m[i]
      if (by != "") { print $0 > (base ".hit"); print by > (base ".hitby") }
      else { print $0 > (base ".got"); mine[$0] = 1; add[++k] = $0 }
    }
    END {
      if (ENVIRON["P2S_T"] != "") task = ENVIRON["P2S_T"]
      for (i = 1; i <= n; i++) {
        $0 = row[i]
        if (m[i] == me && st[i] == "work" && $4 != task) $4 = task
        if (m[i] == me && (p[i] in mine)) { $0 = p[i] "\t" me "\t" ENVIRON["P2S_W"] "\t" task "\t" (st[i] == "work" ? at[i] : now) "\twork"; delete mine[p[i]] }
        print > (base ".db")
      }
      for (i = 1; i <= k; i++) if (add[i] in mine) print add[i], me, ENVIRON["P2S_W"], task, now, "work" > (base ".db")
    }' "$B" "$T.want"
  cp "$T.db" "$T.new"
  mv -f "$T.new" "$B"
  unlock
}
# del mine|all|some [done]: 지운다(some 은 $T.want 의 파일만). done 이면 done 으로 바꿔 남긴다. 두 시간 지난 done 은 지운다
del() {
  if [ ! -s "$B" ]; then return 0; fi
  lock
  if [ "$1" != some ]; then : > "$T.want"; fi
  awk -v BINMODE=3 -F '\t' -v me="$mf" -v now="$(date +%s)" -v w="$1" -v keep="$2" '
    BEGIN { OFS = "\t" }
    FILENAME == ARGV[1] { want[$0] = 1; next }
    $6 == "done" && now - $5 > 7200 { next }
    $6 == "work" && (w == "all" || $2 == me) && (w != "some" || ($1 in want)) { if (keep == "") next; $6 = "done"; $5 = now }
    { print }' "$T.want" "$B" > "$T.new"
  mv -f "$T.new" "$B"
  unlock
  rm -f "$T.want"
}
tidy() { if grep -q 'done$' "$B" 2>/dev/null; then lock; awk -v BINMODE=3 -F '\t' '$6 != "done"' "$B" > "$T.new"; mv -f "$T.new" "$B"; unlock; fi; }
