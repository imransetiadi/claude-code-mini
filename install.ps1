# claude-code-mini: one-shot installer for Windows 11 (PowerShell).
#
#     irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
#
# What it does:
#   1. Looks for Python 3.10+ (py / python). If there is none, installs it with winget (Python.Python.3.13).
#   2. Offers Git for Windows via winget if it is missing: Claude Code runs commands through Git Bash.
#   3. Downloads the claude-code-mini.py of the newest release to %USERPROFILE%\.local\share\claude-code-mini\, checks
#      that it is the published file (SHA-256) and runs --setup: virtualenv, libraries, and the command
#      %USERPROFILE%\.local\bin\claude-code-mini.exe.
#   4. Adds %USERPROFILE%\.local\bin to the user PATH.
#   5. Asks for your API key (hidden while typing), checks it with Anthropic (GET /v1/models, free), then
#      saves it as the user environment variable ANTHROPIC_API_KEY.
# Via `irm ... | iex`, claude-code-mini works right away in the same window. Running this installer again
# = update to the latest version; an API key that is already saved is not asked again.
#
# Optional variables: $env:CCMINI_LANG = "id" (Indonesian messages, default English; also remembered for
# claude-code-mini itself in %USERPROFILE%\.config\claude-code-mini\config.json), $env:CCMINI_NEW_KEY = "1"
# (ask for a new API key), $env:CCMINI_PYTHON (python.exe to use), $env:CCMINI_REF (a release to install instead of the
# newest one, such as v1.7.0, or a branch/commit: not a release, so without a checksum), $env:CCMINI_REPO (default
# imransetiadi/claude-code-mini), $env:CCMINI_SOURCE (a local claude-code-mini.py; used automatically when the installer
# runs from a repo clone).
# Without a console (redirected input, e.g. CI) the installer asks nothing: Python is installed if needed, Git and
# the API key are skipped.
#
# Note: this file deliberately contains only ASCII characters (Windows PowerShell 5.1 reads a .ps1 without a BOM
# as ANSI) and never uses `exit` when run via iex (there, exit would close the user's PowerShell window).

& {
    $ProgressPreference = 'SilentlyContinue'  # progress bar membuat Invoke-WebRequest di PowerShell 5.1 sangat lambat
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    } catch { }

    $Repo = if ($env:CCMINI_REPO) { $env:CCMINI_REPO } else { 'imransetiadi/claude-code-mini' }
    $Ref = [string]$env:CCMINI_REF
    $UserHome = $env:USERPROFILE
    $DataDir = if ($env:XDG_DATA_HOME) { Join-Path $env:XDG_DATA_HOME 'claude-code-mini' } else { Join-Path $UserHome '.local\share\claude-code-mini' }
    $BinDir = Join-Path $UserHome '.local\bin'
    $Script = Join-Path $DataDir 'claude-code-mini.py'
    $Api = if ($env:ANTHROPIC_BASE_URL) { $env:ANTHROPIC_BASE_URL.TrimEnd('/') } else { 'https://api.anthropic.com' }
    $InstallCmd = 'irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex'
    $FromFile = [bool]$PSCommandPath
    $Interactive = -not [Console]::IsInputRedirected
    $KeyRe = '^sk-ant-[A-Za-z0-9_-]{10,}$'
    $Tick = [string][char]0x2713
    $Arrow = [string][char]0x2192
    $Cross = [string][char]0x2717
    $Dots = [string][char]0x2026
    # Bahasa pesan installer: Inggris, kecuali CCMINI_LANG=id (sama dengan aplikasinya).
    $LangId = ([string]$env:CCMINI_LANG).Trim().ToLower() -in @('id', 'in', 'indonesia', 'indonesian', 'bahasa')

    # T 'English' 'Indonesian' -> teks dalam bahasa installer
    function T($en, $ind) { if ($LangId) { $ind } else { $en } }

    function Say-Step($t) { Write-Host "$Arrow $t" }
    function Say-Ok($t) { Write-Host $Tick -ForegroundColor Green -NoNewline; Write-Host " $t" }
    function Say-Warn($t) { Write-Host '!' -ForegroundColor Yellow -NoNewline; Write-Host " $t" }
    function Stop-Install($t) {
        Write-Host $Cross -ForegroundColor Red -NoNewline; Write-Host " $t"
        throw 'ccmini-stop'
    }

    function Ask($q) {
        if (-not $Interactive) { return $true }
        $a = Read-Host "$q [Y/n]"
        return ($a -eq '' -or $a -match '^(y|ya|yes)$')
    }

    # Tambahkan folder PATH dari registry (Machine + User) yang belum ada di sesi ini, mis. setelah winget memasang.
    function Update-SessionPath {
        $have = @($env:Path -split ';' | Where-Object { $_ } | ForEach-Object { $_.TrimEnd('\') })
        foreach ($scope in 'Machine', 'User') {
            foreach ($p in ([string][Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
                if ($p -and ($have -notcontains $p.TrimEnd('\'))) {
                    $env:Path = "$env:Path;$p"
                    $have += $p.TrimEnd('\')
                }
            }
        }
    }

    # python.exe (path lengkap) dengan Python >= 3.10 yang bisa membuat virtualenv, atau $null.
    function Find-Python {
        $cands = New-Object System.Collections.ArrayList
        if ($env:CCMINI_PYTHON) { [void]$cands.Add(@($env:CCMINI_PYTHON)) }
        if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) { [void]$cands.Add(@('py', '-3')) }
        foreach ($n in 'python', 'python3') {
            foreach ($c in @(Get-Command $n -All -CommandType Application -ErrorAction SilentlyContinue)) {
                # ...\WindowsApps\python.exe = alias Microsoft Store: membuka Store, bukan Python
                if ($c.Source -notlike '*\WindowsApps\*') { [void]$cands.Add(@($c.Source)) }
            }
        }
        foreach ($pat in "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe") {
            foreach ($f in @(Get-ChildItem $pat -ErrorAction SilentlyContinue)) { [void]$cands.Add(@($f.FullName)) }
        }
        # Path Python dibaca balik dari output-nya. Untuk nama user yang bukan ASCII, Python dan PowerShell harus
        # memakai encoding yang sama; kalau tidak, path-nya rusak dan Python dianggap tidak ada.
        $oldEnc = $null
        try { $oldEnc = [Console]::OutputEncoding; [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { $oldEnc = $null }
        $oldIo = $env:PYTHONIOENCODING
        $env:PYTHONIOENCODING = 'utf-8'
        try {
            foreach ($c in $cands) {
                $exe = $c[0]
                $pre = @($c | Select-Object -Skip 1)
                # tanpa tanda kutip ganda: Windows PowerShell 5.1 membuangnya dari argumen untuk program lain
                $out = & $exe @pre -c 'import sys, venv, ensurepip; print(sys.executable if sys.version_info >= (3, 10) else '''')' 2>$null
                if ($LASTEXITCODE -ne 0 -or -not $out) { continue }
                $found = ([string]$out).Trim()
                if (Test-Path -LiteralPath $found) { return $found }
                # output tetap tidak terbaca: pakai path kandidatnya sendiri kalau sudah path lengkap
                if ($pre.Count -eq 0 -and [IO.Path]::IsPathRooted($exe) -and (Test-Path -LiteralPath $exe)) { return $exe }
            }
            return $null
        } finally {
            $env:PYTHONIOENCODING = $oldIo
            if ($oldEnc) { try { [Console]::OutputEncoding = $oldEnc } catch { } }
        }
    }

    function Install-Winget($id) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            Say-Warn (T 'winget not found (install "App Installer" from the Microsoft Store).' 'winget tidak ditemukan (pasang "App Installer" dari Microsoft Store).')
            return $false
        }
        Say-Step "winget install -e --id $id $Dots"
        $wargs = @('install', '-e', '--id', $id, '--source', 'winget')
        if (-not $Interactive) { $wargs += '--disable-interactivity' }
        & winget @wargs
        $done = ($LASTEXITCODE -eq 0)
        Update-SessionPath
        return $done
    }

    function Find-GitBash {
        $c = @()
        if ($env:CLAUDE_CODE_GIT_BASH_PATH) { $c += $env:CLAUDE_CODE_GIT_BASH_PATH }
        $c += "$env:ProgramFiles\Git\bin\bash.exe", "${env:ProgramFiles(x86)}\Git\bin\bash.exe", "$env:LOCALAPPDATA\Programs\Git\bin\bash.exe"
        $git = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($git) { $c += Join-Path (Split-Path (Split-Path $git.Source)) 'bin\bash.exe' }
        foreach ($p in $c) { if ($p -and (Test-Path $p)) { return $p } }
        return $null
    }

    # Tambah folder ke PATH user lewat registry, dengan jenis REG_EXPAND_SZ supaya entri seperti
    # %USERPROFILE%\AppData\Local\Microsoft\WindowsApps tetap utuh.
    function Add-UserPath($dir) {
        $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
        try {
            $raw = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            $parts = @($raw -split ';' | Where-Object { $_ })
            foreach ($p in $parts) {
                if ([Environment]::ExpandEnvironmentVariables($p).TrimEnd('\') -eq $dir.TrimEnd('\')) { return $false }
            }
            $key.SetValue('Path', ((@($parts) + $dir) -join ';'), [Microsoft.Win32.RegistryValueKind]::ExpandString)
        } finally {
            $key.Close()
        }
        # SetEnvironmentVariable mengumumkan perubahan (WM_SETTINGCHANGE), jadi jendela baru membaca PATH yang baru
        [Environment]::SetEnvironmentVariable('CCMINI_INSTALLER_REFRESH', $null, 'User')
        return $true
    }

    # Kode HTTP GET /v1/models dengan key ini (200 = diterima), 0 kalau tidak tersambung.
    function Test-Key($k) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing -Uri "$Api/v1/models" -TimeoutSec 20 -ErrorAction Stop `
                -Headers @{ 'x-api-key' = $k; 'anthropic-version' = '2023-06-01' }
            return [int]$r.StatusCode
        } catch {
            $resp = $_.Exception.Response
            if ($resp) { try { return [int]$resp.StatusCode } catch { return 0 } }
            return 0
        }
    }

    function Read-Key {
        Write-Host ''
        Write-Host (T "API key from https://platform.claude.com/settings/keys (starts with sk-ant-$Dots)." "API key dari https://platform.claude.com/settings/keys (awalnya sk-ant-$Dots).")
        for ($i = 1; $i -le 3; $i++) {
            $s = Read-Host (T 'Paste your API key (hidden; empty Enter = skip)' 'Tempel API key (tidak tampil di layar; Enter kosong = lewati)') -AsSecureString
            $k = ([Net.NetworkCredential]::new('', $s).Password -replace '\s', '')
            if (-not $k) { return $null }
            if ($k -cnotmatch $KeyRe) { Say-Warn (T 'That is not an Anthropic API key (it must start with sk-ant-). Try again.' 'Itu bukan API key Anthropic (harus diawali sk-ant-). Coba lagi.'); continue }
            Say-Step (T "Checking the key with Anthropic $Dots" "Mengecek key ke Anthropic $Dots")
            $code = Test-Key $k
            if ($code -eq 200) { Say-Ok (T 'Key accepted by Anthropic' 'Key diterima Anthropic'); return $k }
            if ($code -eq 401 -or $code -eq 403) {
                Say-Warn (T "Key rejected by Anthropic ($code): a typo, deleted, or from another workspace. Try again." "Key ditolak Anthropic ($code): salah ketik, sudah dihapus, atau dari workspace lain. Coba lagi.")
                continue
            }
            Say-Warn (T "Could not check the key (no connection to $Api, code $code). Saving it anyway." "Key belum bisa dicek (tidak tersambung ke $Api, kode $code). Key tetap disimpan.")
            return $k
        }
        Say-Warn (T 'Failed three times.' 'Tiga kali gagal.')
        return $null
    }

    function Save-Key($k) {
        [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', $k, 'User')
        $env:ANTHROPIC_API_KEY = $k
        Say-Ok (T 'API key saved (user environment variable ANTHROPIC_API_KEY)' 'API key disimpan (environment variable user ANTHROPIC_API_KEY)')
    }

    # Installer dijalankan dengan CCMINI_LANG=id: ingat pilihan bahasa itu untuk aplikasinya juga, dengan menggabungkan
    # {"language": "id"} ke config.json (key lain dipertahankan). Gagal = dilewati diam-diam; bahasa Inggris tidak ditulis.
    function Save-Lang($py) {
        if (-not $LangId) { return }
        try {
            $confDir = Join-Path $UserHome '.config\claude-code-mini'
            New-Item -ItemType Directory -Force -Path $confDir -ErrorAction Stop | Out-Null
            $conf = Join-Path $confDir 'config.json'
            # tanpa tanda kutip ganda: Windows PowerShell 5.1 membuangnya dari argumen untuk program lain
            & $py -c 'import json, os, sys; p = sys.argv[1]; d = json.load(open(p, encoding=''utf-8'')) if os.path.exists(p) else {}; assert isinstance(d, dict); d[''language''] = ''id''; f = open(p + ''.new'', ''w'', encoding=''utf-8''); f.write(json.dumps(d, indent=2) + chr(10)); f.close(); os.replace(p + ''.new'', p)' $conf 2>$null | Out-Null
            Remove-Item -LiteralPath "$conf.new" -Force -ErrorAction SilentlyContinue
        } catch { }
    }

    # The newest release (or the one in CCMINI_REF=v1.7.0): where its files are and the SHA-256 of its claude-code-mini.py.
    # From GitHub's API, or from the release's SHA256SUMS when the API can't be asked (it answers 60 questions an hour per
    # address). The checksum finds a damaged or cut off download; it isn't a signature. $null = not found.
    function Find-Release {
        $api = if ($env:CCMINI_GITHUB) { "$env:CCMINI_GITHUB/api" } else { 'https://api.github.com' }
        $web = if ($env:CCMINI_GITHUB) { $env:CCMINI_GITHUB } else { 'https://github.com' }
        $what = if ($Ref) { "tags/$Ref" } else { 'latest' }
        $tag = $Ref
        $sha = ''
        try {
            $rel = Invoke-RestMethod -UseBasicParsing -Uri "$api/repos/$Repo/releases/$what" -Headers @{ 'User-Agent' = 'claude-code-mini' } -ErrorAction Stop
            $asset = @($rel.assets | Where-Object { $_.name -eq 'claude-code-mini.py' })[0]
            if ($rel.tag_name -match '^v\d+\.\d+\.\d+$' -and [string]$asset.digest -match '^sha256:([0-9a-f]{64})$') {
                $sha = $Matches[1]
                $tag = [string]$rel.tag_name
            }
        } catch { }
        $url = if ($tag) { "$web/$Repo/releases/download/$tag" } else { "$web/$Repo/releases/latest/download" }
        if (-not $sha) {
            $sums = Join-Path $DataDir '.SHA256SUMS'
            try {
                Invoke-WebRequest -UseBasicParsing -Uri "$url/SHA256SUMS" -OutFile $sums -ErrorAction Stop
                foreach ($line in @(Get-Content -LiteralPath $sums)) {
                    if ($line -match '^([0-9a-f]{64}) [ *]claude-code-mini\.py\s*$') { $sha = $Matches[1] }
                }
            } catch { }
            Remove-Item -LiteralPath $sums -Force -ErrorAction SilentlyContinue
        }
        if (-not $sha) { return $null }
        return @{ Tag = $tag; Url = $url; Sha = $sha }
    }

    try {
        Write-Host "$([char]0x273B) claude-code-mini $([char]0x00B7) installer (Windows)"

        # 1. Python
        $py = Find-Python
        if (-not $py) {
            Say-Warn (T 'Python 3.10 or newer is not installed.' 'Python 3.10 atau yang lebih baru belum ada.')
            if (Ask (T 'Install Python 3.13 with winget?' 'Pasang Python 3.13 lewat winget?')) {
                [void](Install-Winget 'Python.Python.3.13')
                $py = Find-Python
            }
            if (-not $py) {
                Stop-Install (T 'Python 3.10+ is required. Install it from https://www.python.org/downloads/windows/ then run this installer again in a new PowerShell window.' 'Butuh Python 3.10+. Pasang dari https://www.python.org/downloads/windows/ lalu jalankan installer ini lagi di jendela PowerShell baru.')
            }
        }
        $ver = (& $py -c 'import platform; print(platform.python_version())' 2>$null)
        Say-Ok "Python $ver ($py)"

        # 2. Git for Windows (Git Bash)
        $bash = Find-GitBash
        if ($bash) {
            Say-Ok "Git Bash: $bash"
        } elseif ($Interactive -and (Ask (T 'Git for Windows is not installed (Claude Code works best through Git Bash). Install it with winget?' 'Git for Windows belum ada (Claude Code paling lancar lewat Git Bash). Pasang lewat winget?'))) {
            [void](Install-Winget 'Git.Git')
            $bash = Find-GitBash
            if ($bash) { Say-Ok "Git Bash: $bash" } else { Say-Warn (T 'Git is not installed: Claude will run commands through PowerShell.' 'Git belum terpasang: Claude akan menjalankan command lewat PowerShell.') }
        } else {
            Say-Warn (T 'Git for Windows is not installed: Claude will run commands through PowerShell (you can install it later: winget install -e --id Git.Git).' 'Git for Windows belum ada: Claude akan menjalankan command lewat PowerShell (bisa dipasang nanti: winget install -e --id Git.Git).')
        }

        # 3. claude-code-mini.py
        New-Item -ItemType Directory -Force -Path $DataDir -ErrorAction Stop | Out-Null
        $new = Join-Path $DataDir '.claude-code-mini.py.new'
        $src = $env:CCMINI_SOURCE
        if (-not $src -and $PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'claude-code-mini.py'))) {
            $src = Join-Path $PSScriptRoot 'claude-code-mini.py'
        }
        if ($src) {
            Say-Step (T "Using $src" "Memakai $src")
            Copy-Item -LiteralPath $src -Destination $new -Force -ErrorAction Stop
        } else {
            $release = $null
            if ($Ref -and $Ref -notmatch '^v\d+\.\d+\.\d+$') {
                $url = "https://raw.githubusercontent.com/$Repo/$Ref/claude-code-mini.py"
                Say-Step (T "Downloading claude-code-mini.py from $Ref (not a release, so there is no checksum) $Dots" "Mengunduh claude-code-mini.py dari $Ref (bukan rilis, jadi tidak ada checksum) $Dots")
            } else {
                $which = if ($Ref) { $Ref } else { T 'newest' 'terbaru' }
                Say-Step (T "Looking for the $which release $Dots" "Mencari rilis $which $Dots")
                $release = Find-Release
                if (-not $release) { Stop-Install (T "Could not find the $which release of $Repo on GitHub. Check the internet connection, then run this installer again." "Rilis $which dari $Repo tidak ditemukan di GitHub. Cek koneksi internet, lalu jalankan installer ini lagi.") }
                $url = "$($release.Url)/claude-code-mini.py"
                Say-Step (T "Downloading claude-code-mini.py $($release.Tag) $Dots" "Mengunduh claude-code-mini.py $($release.Tag) $Dots")
            }
            try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $new -ErrorAction Stop }
            catch { Stop-Install (T "Could not download ${url}: $($_.Exception.Message)" "Gagal mengunduh ${url}: $($_.Exception.Message)") }
            if ($release) {
                if ((Get-FileHash -LiteralPath $new -Algorithm SHA256).Hash -ne $release.Sha) {
                    Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue
                    Stop-Install (T 'The download is not the file that was published (its SHA-256 is different): it was damaged on the way. Run this installer again.' 'Hasil unduhannya bukan file yang dirilis (SHA-256-nya berbeda): file itu rusak di jalan. Jalankan installer ini lagi.')
                }
                Say-Ok (T 'Checked: this is the published file (SHA-256)' 'Diperiksa: ini file yang dirilis (SHA-256)')
            }
        }
        # unduhan yang terpotong atau halaman error tidak boleh menggantikan versi yang sudah terpasang
        & $py -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding=''utf-8'').read())' $new 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0 -or -not (Select-String -LiteralPath $new -Pattern 'def bootstrap' -SimpleMatch -Quiet)) {
            Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue
            Stop-Install (T 'The downloaded claude-code-mini.py is incomplete. Try running this installer again.' 'File claude-code-mini.py yang didapat tidak utuh. Coba jalankan installer ini lagi.')
        }
        # the version that is replaced: --setup keeps it for claude-code-mini --rollback
        if (Test-Path -LiteralPath $Script) {
            Copy-Item -LiteralPath $Script -Destination (Join-Path $DataDir '.claude-code-mini.py.old') -Force -ErrorAction SilentlyContinue
        }
        Move-Item -LiteralPath $new -Destination $Script -Force -ErrorAction Stop

        # 4. --setup (library terkunci kalau claude-code-mini masih jalan di jendela lain)
        #    (proses dari folder instalasi: launcher, python.exe venv, mesin claude.exe, atau yang menjalankan script-nya)
        $launcher = Join-Path $BinDir 'claude-code-mini.exe'
        $running = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
                $_.ProcessId -ne $PID -and (($_.ExecutablePath -and ($_.ExecutablePath -eq $launcher -or
                            $_.ExecutablePath.StartsWith($DataDir, [StringComparison]::OrdinalIgnoreCase))) -or
                    ($_.CommandLine -and $_.CommandLine.IndexOf($DataDir, [StringComparison]::OrdinalIgnoreCase) -ge 0))
            })
        if ($running.Count -gt 0) {
            Say-Warn (T "claude-code-mini is still running ($($running.Count) processes). Close its windows first: Windows cannot update libraries that are in use." "claude-code-mini masih jalan ($($running.Count) proses). Tutup dulu jendelanya: Windows tidak bisa memperbarui library yang sedang dipakai.")
            if ($Interactive -and -not (Ask (T 'Closed them, continue?' 'Sudah ditutup, lanjutkan?'))) { Stop-Install (T 'Cancelled.' 'Dibatalkan.') }
        }
        Say-Step (T "Running claude-code-mini --setup $Dots" "Menjalankan claude-code-mini --setup $Dots")
        $env:CCMINI_INSTALLER = '1'
        try {
            & $py $Script --setup
            $code = $LASTEXITCODE
        } finally {
            Remove-Item Env:CCMINI_INSTALLER -ErrorAction SilentlyContinue
        }
        if ($code -ne 0) { Stop-Install (T '--setup failed (see the messages above). Fix the cause, then run this installer again.' '--setup gagal (lihat pesan di atas). Perbaiki penyebabnya lalu jalankan installer ini lagi.') }
        Save-Lang $py

        # 5. PATH
        if (Add-UserPath $BinDir) { Say-Ok (T "$BinDir added to the user PATH" "$BinDir ditambahkan ke PATH user") } else { Say-Ok (T "$BinDir is already on the user PATH" "$BinDir sudah ada di PATH user") }
        if (-not (@($env:Path -split ';') | Where-Object { $_.TrimEnd('\') -eq $BinDir.TrimEnd('\') })) { $env:Path = "$env:Path;$BinDir" }

        # 6. API key
        $keyState = 'missing'
        $userKey = [Environment]::GetEnvironmentVariable('ANTHROPIC_API_KEY', 'User')
        if ($userKey -and -not $env:CCMINI_NEW_KEY) {
            Say-Ok (T 'API key already saved (user environment variable ANTHROPIC_API_KEY); replace it with: claude-code-mini --set-key' 'API key sudah tersimpan (environment variable user ANTHROPIC_API_KEY); ganti dengan: claude-code-mini --set-key')
            if (-not $env:ANTHROPIC_API_KEY) { $env:ANTHROPIC_API_KEY = $userKey }
            $keyState = 'saved'
        } elseif ($env:ANTHROPIC_API_KEY -and -not $env:CCMINI_NEW_KEY) {
            Say-Ok (T 'ANTHROPIC_API_KEY is already set in this window' 'ANTHROPIC_API_KEY sudah di-set di jendela ini')
            $keyState = 'env'
            if ($Interactive -and (Ask (T 'Save it too, so new windows use it right away?' 'Simpan juga supaya jendela baru langsung memakainya?'))) { Save-Key $env:ANTHROPIC_API_KEY }
        } elseif (-not $Interactive) {
            Say-Warn (T 'API key not saved: run this installer again in a PowerShell window to enter it.' 'API key belum disimpan: jalankan installer ini lagi di jendela PowerShell untuk memasukkannya.')
        } else {
            $k = Read-Key
            if ($k) { Save-Key $k; $keyState = 'saved' }
            else { Say-Warn (T 'API key skipped. Run this installer again any time to enter it.' 'API key dilewati. Jalankan installer ini lagi kapan saja untuk memasukkannya.') }
        }

        Write-Host ''
        Write-Host (T "$Tick claude-code-mini is ready." "$Tick claude-code-mini siap dipakai.") -ForegroundColor Green
        if ($FromFile) { Write-Host (T '  Open a new PowerShell window, go to your project folder, then type:' '  Buka jendela PowerShell baru, masuk ke folder proyekmu, lalu ketik:') }
        else { Write-Host (T '  In this window (or a new one), go to your project folder, then type:' '  Di jendela ini (atau jendela baru), masuk ke folder proyekmu, lalu ketik:') }
        Write-Host (T '    claude-code-mini           (in the terminal)' '    claude-code-mini           (di terminal)')
        Write-Host (T '    claude-code-mini --gui     (in the browser)' '    claude-code-mini --gui     (di browser)')
        Write-Host (T '  Or click "Claude Code Mini" in the Start menu or on the desktop.' '  Atau klik "Claude Code Mini" di Start Menu atau di Desktop.')
        if ($keyState -eq 'missing') { Write-Host (T '  No API key yet: run this installer again to enter it.' '  Belum ada API key: jalankan installer ini lagi untuk memasukkannya.') }
        Write-Host (T "  Update to the latest version: claude-code-mini --update (or run again  $InstallCmd )" "  Update ke versi terbaru: claude-code-mini --update (atau jalankan lagi  $InstallCmd )")
        Write-Host (T '  Change the API key (rotate): claude-code-mini --set-key' '  Ganti API key (rotate): claude-code-mini --set-key')
    } catch {
        if ("$_" -ne 'ccmini-stop') {
            Write-Host (T "$Cross Installer stopped: $_" "$Cross Installer berhenti: $_") -ForegroundColor Red
        }
        if ($FromFile) { exit 1 }  # dijalankan sebagai file (-File): exit code untuk skrip/CI. Lewat iex: jangan exit.
    }
}
