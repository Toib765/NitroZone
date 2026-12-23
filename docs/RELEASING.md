# Ship NitroZone on GitHub

[Windows installer workflow](../.github/workflows/release.yml) · [Hardware checklist](WINDOWS-RC.md) · [Releases](https://github.com/Toib765/NitroZone/releases)

## First push from the RC2 checkout

Use the working checkout with the RC2 installer fix applied. Keep its version at **3.1.5-rc.2** while checking the installer. The following steps assume your usual Git remote points to Toib765/NitroZone and you are starting on the up-to-date main branch. Open PowerShell in the project folder and review any unrelated or already staged edits first.

~~~powershell
git status --short --branch
git remote -v
python -I -B -m unittest discover -s tests -b
~~~

After the tests pass, create a branch. The RC2 installer fix adds two tests to the original 225. If you still have 225, apply that fix first. The commands below stage tracked project changes and the new release files. The last Git removal only stops tracking the old patch from the public tree. It keeps your local copy.

~~~powershell
git switch -c release/windows-rc2
git add -u -- .gitignore README.md build.bat install.bat uninstall.bat requirements.txt scripts src tests docs
git add -- .github/workflows/release.yml .github/ISSUE_TEMPLATE/bug.yml installer/NitroZone.iss release.bat requirements-build.txt
git add -- docs/RELEASING.md docs/GUIDE.md docs/WINDOWS-RC.md docs/overview.png
git add -- scripts/build_windows.py scripts/check_cleanup.py scripts/collect_notices.py scripts/launch_setup.py scripts/measure_demo.py scripts/test_installer.py
git add -- src/nitrozone/backends/windows/maintenance.py src/nitrozone/services/updates.py src/nitrozone/storage/legacy.py src/nitrozone/storage/lifecycle.py src/nitrozone/ui/first_run.py
git add -- tests/test_cleanup.py tests/test_installation.py tests/test_release.py
git rm --cached --ignore-unmatch -- NitroZone-3.1.1-to-3.1.2.patch
git diff --cached --name-status
git -c core.whitespace=cr-at-eol diff --cached --check
~~~

Check the staged changes in VS Code. The old patch should be marked as removed if it was tracked. Stop on errors, private data or unrelated changes. Keep OEM DLLs, personal logs, profile backups, machine captures, virtual environments, credentials and built installers out of Git. The branch will be public. When the staged changes are correct, run the following commands.

~~~powershell
git commit -m "Prepare the NitroZone Windows installer and GitHub release workflow"
if ($LASTEXITCODE -eq 0) { git push -u origin release/windows-rc2 }
~~~

## Test before merging

1. Open [Actions](https://github.com/Toib765/NitroZone/actions). A push to a branch starting with **release/** runs **Windows installer**. This run only tests the build. It creates no release, tag or downloadable installer artifact.
2. Check the run for passing unit and Qt tests, packaging, installer compilation, the demo and Windows install, repair, upgrade and uninstall checks. The hosted runner uses disposable profiles. Never run the destructive installer test manually on a daily-use computer.
3. On the AN516-74G1, follow the [Windows checklist](WINDOWS-RC.md). Confirm your settings survive an upgrade and **Keep profiles** followed by a reinstall. Separately, verify **Delete profiles** removes recognized settings using disposable data. Inspect leftover files before deciding whether cleanup passed. Record the BIOS revision, cooling status, RGB result and wake behavior.
4. Review the [branch comparison](https://github.com/Toib765/NitroZone/compare/main...release/windows-rc2), open a pull request and merge after review. Once the workflow is on the default branch, go to **Actions → Windows installer → Run workflow**. Leave the version field empty to test and keep the verified installer as a workflow artifact. People with repository read access may be able to download artifacts. Keep private data out of builds.

## Prepare a release

1. To share the candidate with testers, use its current version. For a stable **3.2.0** after validation, change VERSION in [version.py](../src/nitrozone/version.py) to **3.2.0** on a fresh release branch. Update the README, screenshot and validation notes. Repeat the checks above. The version is embedded in the app, installer and backup name. Renaming an RC executable leaves the old version inside.
2. On the default branch, run **Windows installer** with the exact source version, for example **3.1.5-rc.2** or **3.2.0**, without a leading v. The job checks the installer and checksum, then saves a draft for the tested commit. RC versions use the pre-release flag. Stable versions also stay in draft until you publish. Existing release tags are never reused.
3. Open the draft and download both files. Verify the checksum below and test that exact installer. Check the commit, release notes, third-party notices and any missing license files. Clearly disclose unsigned builds. A checksum detects a file mismatch. It cannot authenticate a publisher. Signing would require generating and testing a new checksum after signing.
4. Only after final review, publish the draft in [Releases](https://github.com/Toib765/NitroZone/releases). For an RC, keep **This is a pre-release** selected. For a stable release, clear that box and select **Set as latest release**. The stable update checker expects both **NitroZone-3.2.0-windows-x64-setup.exe** and **NitroZone-3.2.0-windows-x64-setup.exe.sha256** for version 3.2.0.
5. Open the public download page and verify both files. In the older candidate, use **System → Check for updates**. Confirm it offers the stable build. For a correction, use a new version and preserve prior releases.

## Verify a download

Save both files in Downloads. In PowerShell, replace the sample version below with the one shown in the filename. If the check fails, stop and verify the release before trying again.

~~~powershell
$version = '3.1.5-rc.2'
$name = "NitroZone-$version-windows-x64-setup.exe"
$exe = Join-Path "$HOME\Downloads" $name
& {
    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256 -ErrorAction Stop).Hash
    $record = (Get-Content -LiteralPath "$exe.sha256" -Raw -ErrorAction Stop).Trim()
    if ($record -ne "$hash  $name") { throw "Checksum mismatch. Do not run this installer." }
    "Checksum matches $name"
}
~~~
