import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[1]


def module_command(command: str):
    module = ROOT / 'scripts' / 'P2S.Install.psm1'
    return subprocess.run(['pwsh', '-NoProfile', '-Command',
                           f"$ErrorActionPreference='Stop'; Import-Module '{module}'; {command}"],
                          capture_output=True, text=True, encoding='utf-8')


def test_module_version_hash_and_ownership(tmp_path: Path):
    payload = tmp_path / 'payload'
    payload.mkdir()
    (payload / 'hello.txt').write_text('hello', encoding='utf-8')
    result = module_command(f"""
        $version = Get-P2SPackageVersion '{ROOT}';
        $hash = Get-P2SDirectoryHash '{payload}';
        $id = [guid]::NewGuid().ToString();
        Write-P2SOwnerMarker '{payload}' $id $hash;
        Assert-P2SOwnedDirectory '{payload}' $id $hash;
        @{{version=$version; hash=$hash; markedHash=(Get-P2SDirectoryHash '{payload}')}} | ConvertTo-Json -Compress
    """)
    assert result.returncode == 0, result.stderr
    value = json.loads(result.stdout)
    assert value['version'] == '1.0.0'
    assert value['hash'] == value['markedHash']
    assert len(value['hash']) == 64
    marker = json.loads((payload / '.p2s-owner.json').read_text())
    (payload / 'hello.txt').write_text('modified', encoding='utf-8')
    result = module_command(f"Assert-P2SOwnedDirectory '{payload}' '{marker['installationId']}' '{value['hash']}'")
    assert result.returncode != 0
    assert 'modified' in result.stderr


def test_module_rejects_foreign_and_mismatched_ownership(tmp_path: Path):
    result = module_command(f"Assert-P2SOwnedDirectory '{tmp_path}' '00000000-0000-0000-0000-000000000001' ('a' * 64)")
    assert result.returncode != 0
    assert 'owner' in result.stderr.lower()


def test_manifest_round_trip_and_schema_rejection(tmp_path: Path):
    manifest = tmp_path / 'install-manifest.json'
    data = {'schemaVersion': 1, 'packageVersion': '1.0.0',
            'installationId': '00000000-0000-0000-0000-000000000001',
            'components': {key: {'path': str(tmp_path / key), 'payloadHash': 'a' * 64}
                           for key in ('runtime', 'launcher', 'codexPlugin')}}
    data['components']['claudeSkills'] = [{'path': str(tmp_path / 'skill'), 'payloadHash': 'b' * 64}]
    manifest.write_text(json.dumps(data), encoding='utf-8')
    result = module_command(f"$m = Read-P2SManifest '{manifest}'; Write-P2SJsonAtomic '{manifest}' $m; $m.packageVersion")
    assert result.returncode == 0, result.stderr
    assert '1.0.0' in result.stdout
    data['schemaVersion'] = 99
    manifest.write_text(json.dumps(data), encoding='utf-8')
    result = module_command(f"Read-P2SManifest '{manifest}'")
    assert result.returncode != 0
    assert 'manifest' in result.stderr.lower()


def test_hash_is_independent_of_creation_order_and_root(tmp_path: Path):
    first, second = tmp_path / "first", tmp_path / "second"
    for root, names in ((first, ("a", "b")), (second, ("b", "a"))):
        root.mkdir()
        for name in names:
            (root / name).write_text(name)
    result = module_command(f"(Get-P2SDirectoryHash '{first}') -eq (Get-P2SDirectoryHash '{second}')")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_mismatched_owner_marker_is_rejected(tmp_path: Path):
    result = module_command(f"""
        Write-P2SOwnerMarker '{tmp_path}' '00000000-0000-0000-0000-000000000001' ('a' * 64);
        Assert-P2SOwnedDirectory '{tmp_path}' '00000000-0000-0000-0000-000000000002' ('a' * 64)
    """)
    assert result.returncode != 0
    assert "owner marker" in result.stderr


def test_failed_rollback_retains_original_backup(tmp_path: Path):
    stage, target, transaction = tmp_path / "stage", tmp_path / "target", tmp_path / "transaction"
    for path in (stage, target, transaction):
        path.mkdir()
    (stage / "value").write_text("new")
    (target / "value").write_text("original")
    # A real exclusive Windows file handle prevents rollback's directory move.
    result = module_command(f"""
        $ops = [Collections.Generic.List[hashtable]]::new();
        $created = [Collections.Generic.List[string]]::new();
        Add-P2SSwap $ops '{stage}' '{target}' '{target}' '{transaction}';
        Invoke-P2SSwap $ops[0] $created;
        $lock = [IO.File]::Open('{target / "value"}', 'Open', 'ReadWrite', 'None');
        try {{ Undo-P2SSwaps $ops }} finally {{ $lock.Dispose() }}
    """)
    assert result.returncode != 0
    assert (transaction / "backup-0" / "value").read_text() == "original"
    assert (target / "value").read_text() == "new"
