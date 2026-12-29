# Reconcile a locally edited PR #2 checkout with the published PR #3 files.
# Only changes Git metadata after every tracked and new source file matches.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$branch='experiment-004-model-thinking'
$milestone='4b66b3dd1dbb721ffd10413388ffbab4f574a265'
function Invoke-AgoraGit {
    $out=& git @args
    if($LASTEXITCODE -ne 0){throw "git $($args -join ' ') failed"}
    return $out
}
Push-Location $PSScriptRoot
try {
    if ((Invoke-AgoraGit remote get-url origin) -ne 'https://github.com/imaddde867/black-box.git'){throw 'Unexpected remote'}
    Invoke-AgoraGit fetch --no-tags origin
    $head=Invoke-AgoraGit rev-parse HEAD
    $source=Invoke-AgoraGit branch --show-current
    $target=Invoke-AgoraGit rev-parse "origin/$branch"
    $main=Invoke-AgoraGit rev-parse origin/main
    $oldMain=Invoke-AgoraGit rev-parse refs/heads/main
    Invoke-AgoraGit merge-base --is-ancestor $milestone $main
    Invoke-AgoraGit merge-base --is-ancestor $milestone $target
    Invoke-AgoraGit merge-base --is-ancestor $oldMain $main
    Invoke-AgoraGit diff --cached --quiet
    if ($source -ne $branch -and ($source -ne 'experiment-003-explicit-verification' -or $head -ne '57cac5d2019954638622a861e626d72463f9b106')){throw 'Unexpected checkout. No branch changed.'}
    if ($source -eq $branch){Invoke-AgoraGit merge-base --is-ancestor $head $target}
    $remoteFiles=@(Invoke-AgoraGit ls-tree -r --name-only $target)
    $localFiles=@(Invoke-AgoraGit ls-files --cached --others --exclude-standard)
    if(Compare-Object $remoteFiles $localFiles){throw 'File lists differ. Preserve local changes and inspect git status.'}
    foreach($path in $remoteFiles){
        $local=Invoke-AgoraGit hash-object "--path=$path" -- $path
        $remote=Invoke-AgoraGit rev-parse ($target + ":" + $path)
        if($local -ne $remote){throw "Local change in $path. No files replaced."}
    }
    if ($head -ne $target){
        if($source -ne $branch){
            Invoke-AgoraGit branch --track $branch "origin/$branch"
            Invoke-AgoraGit symbolic-ref -m 'Attach byte-matched Agora checkout' HEAD "refs/heads/$branch"
        } else {
            Invoke-AgoraGit update-ref "refs/heads/$branch" $target $head
        }
        Invoke-AgoraGit read-tree $target
    }
    Invoke-AgoraGit update-ref refs/heads/main $main $oldMain
    $tag=Invoke-AgoraGit ls-remote --refs origin refs/tags/agora-003
    if (!$tag){
        if (!(Invoke-AgoraGit tag --list agora-003)){
            Invoke-AgoraGit tag -a agora-003 $milestone -m 'Agora 003 explicit numerical verification'
        }
        if((Invoke-AgoraGit rev-list -1 agora-003) -ne $milestone -or (Invoke-AgoraGit cat-file -t agora-003) -ne 'tag'){throw 'Existing tag differs. No overwrite.'}
        Invoke-AgoraGit push origin refs/tags/agora-003
    }
    Invoke-AgoraGit status -sb
    Invoke-AgoraGit ls-remote origin 'refs/tags/agora-003*'
} finally {Pop-Location}

