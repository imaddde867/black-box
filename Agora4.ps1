# Windows PowerShell 5.1+ or PowerShell 7. Run from a normal user terminal.
[CmdletBinding()]
param(
    [ValidateSet('Qwen4','Qwen3','Install','Stop','Replay','Check','Staged','Sweep','Connect','Finish','RerunD')]
    [string]$Action='Qwen4',
    [ValidateSet('A','B','C','D')][string]$Arm,
    [string]$Replay='latest',
    [ValidateSet(1,2,4)][int]$MaxWorkers=4
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$homeDir=Join-Path $env:LOCALAPPDATA 'Agora\basalt'
$version='0.11.0'
$baseName="basalt-v$version-windows-x64"
$folder=Join-Path $homeDir $baseName
$exe=Join-Path $folder 'bin\basalt.exe'
$pack='Qwen4-35B-A3B-NVFP4.basalt'
$checksum='09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0'
$models=Join-Path $homeDir 'models'
$weight=Join-Path $models $pack
$utf8=New-Object System.Text.UTF8Encoding($false)
$origin='http://127.0.0.1:8784'
function Assert-AgoraExit([string]$Step){
    if ($LASTEXITCODE -ne 0){throw "$Step failed (exit $LASTEXITCODE)"}
}
function Test-AgoraPort([int]$Port) {
    $tcp=New-Object Net.Sockets.TcpClient
    try { $tcp.Connect('127.0.0.1',$Port); return $true }
    catch [Net.Sockets.SocketException] {return $false}
    finally { $tcp.Dispose() }
}
function Stop-AgoraObserver {
    if (Test-AgoraPort 8784) {
        $state=Invoke-RestMethod "$origin/state" -TimeoutSec 5
        if (!$state.four -or $state.status -eq 'running'){throw 'Observer busy or not Agora 004.'}
        Invoke-RestMethod "$origin/shutdown" -Method Post -Headers @{Origin=$origin} -TimeoutSec 5 | Out-Null
        Start-Sleep -Seconds 1
        if (Test-AgoraPort 8784){throw 'Observer still running'}
    }
}
function Stop-AgoraBasalt {
    if (!(Test-AgoraPort 18464)){return}
    $s=Get-Content 'runs\basalt-session.json' -Raw | ConvertFrom-Json
    $owner=Get-Process -Id $s.pid
    if ($owner.Path -ne $exe -or $owner.StartTime.ToUniversalTime().Ticks.ToString() -ne $s.started){throw 'Unmanaged Basalt process. Leaving it alone.'}
    $url='http://127.0.0.1:18464'
    $props=Invoke-RestMethod "$url/props" -TimeoutSec 10
    if ($props.model_alias -ne 'agora-qwen4-nvfp4'){throw 'Different model on port 18464'}
    $active=Invoke-RestMethod "$url/slots" -TimeoutSec 5
    if ($active | Where-Object { $_.is_processing }){throw 'Basalt busy'}
    Invoke-RestMethod "$url/v1/unload" -Method Post -Body '{"model":"agora-qwen4-nvfp4"}' -ContentType 'application/json' -TimeoutSec 90 | Out-Null
    Stop-Process -InputObject $owner
    for ($i=0;$i -lt 30 -and (Test-AgoraPort 18464);$i++){ Start-Sleep -Seconds 1 }
    if(Test-AgoraPort 18464){throw 'Wait for Basalt to exit before switching'}
}
function Stop-AgoraLlama {
    if(Test-AgoraPort 18461){throw 'Single-slot engine active. Stop that separate experiment first.'}
    if (!(Test-AgoraPort 18462)){return}
    foreach($port in 8771,8772,8773,8775,8776){
        if(Test-AgoraPort $port){
            $other=Invoke-RestMethod "http://127.0.0.1:$port/state" -TimeoutSec 5
            if ($other.status -eq 'running'){throw "Active experiment on $port"}
        }
    }
    $props=Invoke-RestMethod 'http://127.0.0.1:18462/props' -TimeoutSec 5
    $slots=Invoke-RestMethod 'http://127.0.0.1:18462/slots' -TimeoutSec 5
    if ($props.total_slots -ne 4 -or $props.model_ftype -ne 'Q6_K' -or ($slots | Where-Object {$_.is_processing})){throw 'llama.cpp busy or unexpected model'}
    $stop='for p in $(pgrep -x llama-server); do if [[ $(readlink /proc/$p/cwd) == "$PWD" ]] && grep -zqx 18462 /proc/$p/cmdline && grep -zqx Qwen3-8B-Q6_K.gguf /proc/$p/cmdline; then kill -TERM "$p"; fi; done'
    $stop | python -c "import subprocess,sys;sys.exit(subprocess.run(['wsl.exe','-d','Ubuntu-24.04','-e','bash','-s'],input=sys.stdin.read().strip().encode('ascii')).returncode)"
    Assert-AgoraExit 'Stopping the project llama.cpp process'
    for ($i=0;$i -lt 40 -and (Test-AgoraPort 18462);$i++){ Start-Sleep -Seconds 1 }
    if(Test-AgoraPort 18462){throw 'llama.cpp is still loaded'}
}
function Connect-AgoraLocal {
    # Run as the Windows owner of Ubuntu. No elevated shell, ACL or registry changes.
    & wsl.exe -d Ubuntu-24.04 -e true
    Assert-AgoraExit 'Ubuntu-24.04 access under this Windows account'
    Write-Host 'Ubuntu-24.04 accessible.'
    $encoder=Join-Path $folder 'serve\models\qwen4_encoding.py'
    if ((Get-FileHash -LiteralPath $encoder).Hash -ne '23472038a0a350f80821e792daffb69695a9558bed0c55d731a947b88a193375'){throw 'Unexpected Basalt encoder'}
    $copy=Join-Path $root 'runs\qwen4_encoding.py'
    if (!(Test-Path -LiteralPath $copy)){Copy-Item -LiteralPath $encoder -Destination $copy}
    if ((Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $encoder).Hash){throw 'Different local encoder copy'}
    if (!(Test-Path -LiteralPath $weight)){
        $part="$weight.part"
        if (Get-Process -Name curl -ErrorAction SilentlyContinue){throw 'A curl transfer is running. Wait for it to finish before retrying Connect.'}
        $valid=(Test-Path -LiteralPath $part) -and ((Get-FileHash -LiteralPath $part).Hash -eq $checksum)
        if (!$valid){
            $present=if(Test-Path -LiteralPath $part){(Get-Item -LiteralPath $part).Length}else{0}
            if (([IO.DriveInfo]::new([IO.Path]::GetPathRoot($homeDir))).AvailableFreeSpace + $present -lt 36GB){throw 'Insufficient space to resume'}
            Write-Host "Resuming from $present bytes."
            & curl.exe -fL -C - --proto '=https' --proto-redir '=https' --retry 20 --retry-all-errors --retry-delay 10 --connect-timeout 30 --speed-limit 1024 --speed-time 90 -o $part "https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/resolve/main/$pack"
            Assert-AgoraExit 'Transfer interrupted. Retry Connect to resume'
            if ((Get-FileHash -LiteralPath $part).Hash -ne $checksum){throw 'Partial file did not match pack digest. Preserved for inspection.'}
        }
        Move-Item -LiteralPath $part -Destination $weight
    }
    Write-Host 'Checking archive, binary and model before switching. Controls only.'
}
function Install-AgoraBasalt {
    foreach ($tool in 'nvidia-smi','uv','curl.exe','python'){Get-Command $tool -ErrorAction Stop | Out-Null}
    $card=& nvidia-smi --query-gpu=name,compute_cap,memory.total,driver_version --format=csv,noheader -i 0
    Assert-AgoraExit 'GPU discovery'
    Write-Host $card
    if($card -notmatch '5060 Ti.*12\.0'){throw 'Expected Blackwell RTX 5060 Ti as device zero'}
    [void][IO.Directory]::CreateDirectory($models)
    $disk=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($homeDir))
    $needed=5GB
    if (!(Test-Path -LiteralPath $weight)){$needed+=35GB}
    if ($disk.AvailableFreeSpace -lt $needed){throw 'Not enough free space on the installation volume'}
    $release=Invoke-RestMethod "https://api.github.com/repos/jesdga95/basalt/releases/tags/v$version" -Headers @{'User-Agent'='Agora004'} -TimeoutSec 45
    $asset=@($release.assets | Where-Object {$_.name -eq "$baseName.zip"})
    if ($release.prerelease -or $release.draft -or $release.tag_name -ne "v$version" -or $asset.Count -ne 1 -or $asset[0].digest -notmatch '^sha256:[0-9a-f]{64}$'){throw 'No pinned stable Windows archive with SHA-256'}
    $zip=Join-Path $homeDir "$baseName.zip"
    $sha=$asset[0].digest.Substring(7)
    if (!(Test-Path -LiteralPath $zip) -or (Get-FileHash $zip).Hash -ne $sha){
        $part="$zip.part"
        & curl.exe --fail --location --proto '=https' --proto-redir '=https' --retry 4 --continue-at - --output $part "https://github.com/jesdga95/basalt/releases/download/v$version/$baseName.zip"
        Assert-AgoraExit 'Release download'
        if((Get-FileHash $part).Hash -ne $sha){throw 'Archive checksum mismatch'}
        if(Test-Path -LiteralPath $zip){throw "Existing archive failed verification. Inspect $zip"}
        Move-Item -LiteralPath $part -Destination $zip
    }
    if (!(Test-Path -LiteralPath $folder)){
        Expand-Archive -LiteralPath $zip -DestinationPath $homeDir
    }
    if (!(Test-Path -LiteralPath $exe)){throw "Unexpected archive layout in $folder"}
    if((Get-FileHash $exe).Hash -ne 'F9607DBF2E8F905BDABA8405BFE109C1B00009E17519738DC77A17F850C22FB6'){throw 'Engine hash differs from the tested Windows binary'}
    Push-Location $folder
    try {
        # The upstream web monitor normally retains 100 complete conversations in RAM.
        $monitor=Join-Path $folder 'serve\monitor.py'
        $source=[IO.File]::ReadAllText($monitor)
        if ($source -notmatch '(?m)^RECORDS = (100|0) +#' -or !$source.Contains('deque(maxlen=RECORDS)')){throw 'Review changed monitor implementation'}
        $private=$source -replace '(?m)^RECORDS = 100 +#','RECORDS = 0  #'
        if($private -ne $source){[IO.File]::WriteAllText($monitor,$private,$utf8)}
        & uv sync --frozen
        Assert-AgoraExit 'Local dependency installation'
        & $exe doctor
        Assert-AgoraExit 'CUDA and Basalt doctor'
        if (!(Test-Path -LiteralPath $weight)){
            & uv tool run --from huggingface-hub hf download jesdga/Qwen4-35B-A3B-Basalt $pack --local-dir $models
            Assert-AgoraExit 'Resumable model download'
        }
        Write-Host 'Verifying model SHA-256...'
        if ((Get-FileHash -LiteralPath $weight).Hash -ne $checksum){throw 'Model checksum mismatch. No model was started.'}
        $script:archiveSha=$sha
        $script:exeSha=(Get-FileHash $exe).Hash
    } finally {Pop-Location}
}
function Start-AgoraBasalt([int]$Width,[int]$Reserve,[string]$Kv='int8',[int]$Spec=0){
    if ((Test-AgoraPort 18464) -or (Test-AgoraPort 18462) -or (Test-AgoraPort 18461)){throw 'Another runtime is active'}
    $entry=@{model=$weight;alias='agora-qwen4-nvfp4';gpu=0;kv=$Kv;'max-context'=8192;'max-running'=$Width;'ple-io'='direct';spec=$Spec;'answer-room'=256;'reasoning-wrap-up'='bare';'prompt-cache'=0;'conversation-cache-mib'=0;'vram-reserve-mib'=$Reserve}
    if ($Spec -gt 1){$entry['drafter']='dflash2'}
    $cfg=@{version=2;models=@($entry);server=@{host='127.0.0.1';port=18464}}
    $file=Join-Path $root 'runs\basalt-config.json'
    [IO.File]::WriteAllText($file,($cfg|ConvertTo-Json -Depth 6),$utf8)
    & $exe config check $file
    Assert-AgoraExit 'Basalt configuration validation'
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $proc=Start-Process -FilePath $exe -WorkingDirectory $folder -WindowStyle Hidden -ArgumentList ('serve --config "' + $file + '"') -PassThru -RedirectStandardOutput (Join-Path $root 'runs\basalt-out.log') -RedirectStandardError (Join-Path $root 'runs\basalt-err.log')
    try {
        $stamp=$proc.StartTime.ToUniversalTime().Ticks.ToString()
        do {
            if ($proc.HasExited){throw "Basalt exited. Inspect runs\basalt-err.log"}
            if ($timer.Elapsed.TotalSeconds -gt 480){throw 'Model load timeout'}
            Start-Sleep -Seconds 2
            try {$health=Invoke-RestMethod 'http://127.0.0.1:18464/health' -TimeoutSec 4} catch {$health=$null}
        } until ($health.loaded)
        $props=Invoke-RestMethod 'http://127.0.0.1:18464/props' -TimeoutSec 10
        $session=@{pid=$proc.Id;started=$stamp;version=$version;workers=$Width;sha256=$checksum;context=8192;kv=$Kv;spec=$Spec;answer_room=256;wrap='bare';reserve=$Reserve;archive=$archiveSha;binary=$exeSha;load_seconds=$timer.Elapsed.TotalSeconds;granted=$props.total_slots}
        [IO.File]::WriteAllText((Join-Path $root 'runs\basalt-session.json'),($session|ConvertTo-Json),$utf8)
        Write-Host "Loaded in $([int]$timer.Elapsed.TotalSeconds)s. Granted $($props.total_slots) slots."
        if ($props.total_slots -lt $Width){throw 'Fewer slots granted than requested'}
    } catch {
        if (!$proc.HasExited){Stop-Process -InputObject $proc}
        throw
    }
}
Push-Location $root
try {
    [void][IO.Directory]::CreateDirectory((Join-Path $root 'runs'))
    if ($Action -eq 'Replay'){
        if (!$Arm){$Arm='A'}
        & python studio.py --four $Arm --replay $Replay --open
        Assert-AgoraExit 'Replay'
        return
    }
    if ($Action -eq 'Check'){
        & python -m unittest discover
        Assert-AgoraExit 'Tests'
        return
    }
    if ($Action -eq 'Install'){Install-AgoraBasalt;return}
    if ($Action -eq 'Stop'){Stop-AgoraObserver;Stop-AgoraBasalt;Stop-AgoraLlama;return}
    if ($Action -eq 'Finish'){
        Stop-AgoraObserver
        Stop-AgoraBasalt
        & python studio.py --four A --finish004 --open
        if ($LASTEXITCODE -ne 42){Assert-AgoraExit 'Observer';return}
        $Action='RerunD'
    }
    if ($Action -eq 'RerunD'){$Arm='D'}
    if ($Action -eq 'Qwen3'){
        if (!$Arm){$Arm='A'}
        if ($Arm -notin 'A','B'){throw 'Use A or B with Qwen3'}
        Stop-AgoraObserver
        Stop-AgoraBasalt
    } else {
        if (!$Arm){$Arm='C'}
        if ($Arm -notin 'C','D'){throw 'Use C or D with Qwen4'}
        if ($Action -eq 'Connect'){Connect-AgoraLocal}
        if ($Action -in 'Staged','Sweep','Connect','RerunD'){
            $script:archiveSha=(Get-FileHash ($folder+'.zip')).Hash
            $script:exeSha=(Get-FileHash $exe).Hash
            if ($script:archiveSha -ne '9858B53058CB57808CB44B49049CC90360767DEE3EFE430ECEEEFA06FDB1DB65' -or
                $script:exeSha -ne 'F9607DBF2E8F905BDABA8405BFE109C1B00009E17519738DC77A17F850C22FB6' -or
                (Get-FileHash $weight).Hash -ne $checksum){throw 'Staged binary, archive or model differs'}
            if (![IO.File]::ReadAllText((Join-Path $folder 'serve\monitor.py')).Contains('RECORDS = 0  #')){throw 'Monitor privacy patch missing'}
        } else {Install-AgoraBasalt}
        Stop-AgoraObserver
        Stop-AgoraLlama
        Stop-AgoraBasalt
        if ($Action -eq 'Sweep'){
            # Single-user tuning only. Never grants an official session proof.
            foreach ($trial in @(@(700,'int8',0),@(1200,'int8',0),@(700,'fp16',0),@(700,'int8',8))){
                try {
                    Write-Host "Single worker, reserve/KV/spec: $trial"
                    Start-AgoraBasalt 1 $trial[0] $trial[1] $trial[2]
                    & python qualify004.py --probe
                    Assert-AgoraExit 'Control probe'
                } catch {
                    Write-Warning $_
                } finally {
                    Stop-AgoraBasalt
                }
            }
            return
        }
        $passed=$false
        foreach ($width in 4,2,1){
            if($width -gt $MaxWorkers){continue}
            foreach ($reserve in 700,1200){
                if ($Action -eq 'RerunD' -and ($width -ne 2 -or $reserve -ne 700)){continue}
                try {
                    Start-AgoraBasalt $width $reserve
                    & python qualify004.py
                    Assert-AgoraExit 'Control qualification'
                    $passed=$true
                    break
                } catch {
                    Write-Warning $_
                    Stop-AgoraBasalt
                    Start-Sleep -Seconds 4
                }
            }
            if($passed){break}
        }
        if (!$passed){throw 'No qualified Basalt configuration. See runs. Qwen3 remains available via Agora4.ps1 Qwen3.'}
    }
    if ($Action -eq 'RerunD'){& python studio.py --four D --finish004 --open}
    else {& python studio.py --four $Arm --open}
    Assert-AgoraExit 'Observer'
} finally {Pop-Location}

