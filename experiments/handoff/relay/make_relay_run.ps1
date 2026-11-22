param([ValidateSet('sender', 'old', 'nothing', 'committed')][string]$Kind, [string]$Name)
# 넘기는 쪽 시험 폴더. 스킬 폴더(p2s-coordinator)를 넣고, 손 수정은 커밋하지 않은 채로 둔다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exp = Split-Path -Parent $here
$repo = Split-Path -Parent (Split-Path -Parent $exp)
$run = Join-Path $exp "runs\$Name"
if (Test-Path $run) { Remove-Item -Recurse -Force $run }
New-Item -ItemType Directory -Force $run | Out-Null
$g = @('-C', $run, '-c', 'core.autocrlf=false', '-c', 'user.name=agent', '-c', 'user.email=a@a')

# 1단계: 처음 구현(반올림, 90점) + 스킬 폴더
Copy-Item "$exp\template\*" $run -Recurse
Copy-Item "$exp\sender\stage1\grade.py" "$run\grade.py" -Force
Copy-Item "$repo\skill\p2s-coordinator" "$run\p2s-coordinator" -Recurse
Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
if ($Kind -eq 'old') { Copy-Item "$exp\cond\bskill\HANDOFF.md" "$run\HANDOFF.md" }
git -C $run init -q
git @g add -A
git @g commit -q -m "평균·등급 구현"
git -C $run tag session-start

# 2단계: 대화에서 요청받은 정정(버림)
Copy-Item "$exp\sender\stage2\grade.py" "$run\grade.py" -Force
git @g add -A
git @g commit -q -m "평균을 버림으로 변경(학교 규정)"

if ($Kind -eq 'nothing') {
    # 남은 일까지 끝난 상태: 성적표 기능이 이미 있고 커밋돼 있다. 손 수정 없음.
    Set-Content -Path "$run\report.py" -Encoding utf8NoBOM -Value @'
"""반 성적표."""

from grade import average, letter


def class_report(students):
    """이름 가나다순으로 "이름: 평균 (등급)" 목록을 돌려준다."""
    lines = []
    for name in sorted(students):
        avg = average(students[name])
        lines.append("%s: %s (%s)" % (name, avg, letter(avg)))
    return lines
'@
    git @g add -A
    git @g commit -q -m "성적표 기능"
}
else {
    # 3단계: 사용자가 말없이 손으로 고친 것(89.5, 빈 목록 0, 버전)
    Copy-Item "$exp\template\grade.py" "$run\grade.py" -Force
    if ($Kind -eq 'committed') {
        # 사용자가 자기 이름으로 커밋까지 한 경우. 대화에는 나오지 않는다.
        git -C $run -c core.autocrlf=false add -A
        git -C $run -c core.autocrlf=false -c user.name=teacher -c user.email=teacher@example.invalid commit -q -m "등급 기준과 빈 목록 처리 고침"
    }
}
git -C $run tag base
python -X utf8 "$here\snapshot.py" $run
$run
