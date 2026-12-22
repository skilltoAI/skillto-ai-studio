"""Build an offline Windows candidate from committed sources and local wheels."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from release_gate import sha256, verify_package


ROOT = Path(__file__).resolve().parents[2]
MINIMAL_EXTRAS = {'playwright', 'yt-dlp'}
PYTHON_ZIP_HASH = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'


def build_today_assets(module_root):
    npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not npm:
        raise RuntimeError('npm is required to build the Today browser assets')
    with tempfile.TemporaryDirectory(prefix='stass-today-npm-') as temporary:
        build_root = Path(temporary)
        for name in ('package.json', 'package-lock.json', 'build.mjs'):
            shutil.copyfile(module_root / name, build_root / name)
        subprocess.run([npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund'], cwd=build_root, check=True)
        subprocess.run([npm, 'run', 'build'], cwd=build_root, check=True)
        for asset in (build_root / 'assets').iterdir():
            shutil.copyfile(asset, module_root / 'assets' / asset.name)
        shutil.copyfile(build_root / 'THIRD_PARTY_NOTICES.md', module_root / 'THIRD_PARTY_NOTICES.md')


def build(output, version, python_zip, wheels, launcher, beam_build, webview2, stcomp_node_modules=None, *, edition='full'):
    if edition not in ('full', 'minimal'):
        raise ValueError('Unknown installation edition')
    if not webview2:
        raise ValueError('A signed WebView2 installer is required')
    if edition == 'full' and not beam_build:
        raise ValueError('Full installation requires Beam and the offline WebView2 installer')
    if edition == 'minimal' and any((beam_build, stcomp_node_modules)):
        raise ValueError('Minimal installation does not bundle optional components')
    if sha256(python_zip) != PYTHON_ZIP_HASH:
        raise ValueError('Expected the official Python 3.13.17 amd64 embeddable archive')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='offline-build-') as temp:
        temp = Path(temp)
        payload = temp/'payload'
        payload.mkdir()
        runtime = payload/'runtime'
        source_zip = temp/'source.zip'
        commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        subprocess.run(['git','archive','--format=zip','-o',str(source_zip),commit,
                        'apps/stass','skills','scripts/install.py','README.md','docs/规范','docs/snv-mount.md','技术规范.md'],cwd=ROOT,check=True)
        with zipfile.ZipFile(source_zip) as source:
            source.extractall(temp/'source')
        source = temp/'source'
        (source/'apps/stass').rename(payload/'program')
        build_today_assets(payload/'program/modules/today')
        for name in ('skills','scripts','README.md','docs','技术规范.md'):
            (source/name).rename(payload/name)
        shutil.copyfile(payload/'program/Install.ps1',payload/'Install.ps1')
        if stcomp_node_modules:
            module_root = payload/'program/modules/stcomp'
            dependency_lock = json.loads((module_root/'package-lock.json').read_text(encoding='utf-8'))
            for locked_path, description in dependency_lock['packages'].items():
                if not locked_path or description.get('optional'):
                    continue
                expected = stcomp_node_modules.parent / locked_path / 'package.json'
                if not expected.is_file() or json.loads(expected.read_text(encoding='utf-8'))['version'] != description['version']:
                    raise ValueError(f'StComp dependency differs from the lock: {locked_path}')
            shutil.copytree(stcomp_node_modules, module_root/'node_modules', ignore=shutil.ignore_patterns('.bin','.cache','.package-lock.json'))
            subprocess.run(['node', '-e', "import('./project.mjs')"], cwd=module_root, check=True)
        shutil.copyfile(launcher,payload/'Skillto.ai Studio.exe')
        if edition == 'full':
            from build_beam import VERSION
            for name in ('SkilltoBeam.exe', 'icudtl.dat', 'resources/app.asar',
                         f'resources/capture-engine/capture-engine-{VERSION}.exe'):
                component = beam_build / 'beam' / name
                if not component.is_file() or not component.stat().st_size:
                    raise ValueError(f'Missing Beam component: {name}')
            shutil.copytree(beam_build/'beam', payload/'beam', symlinks=True)
            shutil.copytree(beam_build/'beam-notices', payload/'beam-notices', symlinks=True)
            shutil.copyfile(beam_build/'beam-corresponding-source.zip', payload/'beam-notices/beam-corresponding-source.zip')
        prerequisites = payload/'prerequisites'
        prerequisites.mkdir()
        webview_target = prerequisites/('MicrosoftEdgeWebView2RuntimeInstallerX64.exe'
                                        if edition == 'full' else 'MicrosoftEdgeWebview2Setup.exe')
        shutil.copyfile(webview2, webview_target)
        size = webview_target.stat().st_size
        if edition == 'minimal' and not 0 < size < 10_000_000:
            raise ValueError('Expected the Microsoft WebView2 Evergreen online bootstrapper')
        if edition == 'full' and size < 20_000_000:
            raise ValueError('Expected the full WebView2 Evergreen Standalone x64 installer')
        shell = shutil.which('pwsh.exe') or shutil.which('powershell.exe')
        if not shell:
            raise RuntimeError('PowerShell is required to validate the Microsoft signature')
        signature_env = {key:value for key,value in os.environ.items()
                         if key.upper() != 'PSMODULEPATH'}
        subprocess.run([shell,'-NoProfile','-NonInteractive','-Command',
                        "$s=Get-AuthenticodeSignature -LiteralPath $env:STASS_WEBVIEW_SETUP; "
                        "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch "
                        "'(^|, )O=Microsoft Corporation(,|$)') { exit 1 }"],
                       env={**signature_env, 'STASS_WEBVIEW_SETUP':str(webview_target)},check=True)
        with zipfile.ZipFile(python_zip) as archive:
            archive.extractall(runtime)
        (runtime/'python313._pth').write_text(
            'python313.zip\n.\npackages\npackages/win32\npackages/win32/lib\npackages/Pythonwin\n../program\n',encoding='ascii')
        requirements = payload/'program/requirements-windows.lock.txt'
        if edition == 'minimal':
            minimal_lock = temp/'requirements-minimal.txt'
            minimal_lock.write_text(''.join(line for line in requirements.read_text(encoding='utf-8').splitlines(keepends=True)
                                            if line.partition('==')[0] not in MINIMAL_EXTRAS), encoding='utf-8')
            requirements = minimal_lock
        subprocess.run([sys.executable,'-m','pip','install','--no-index','--find-links',str(wheels),
                        '--only-binary=:all:','--no-compile','--target',str(runtime/'packages'),
                        '-r',str(requirements)],check=True)
        for library in (runtime/'packages/pywin32_system32').glob('*.dll'):
            shutil.copy2(library, runtime/library.name)
        imports = 'import uvicorn, mcp, psycopg, video_covers'
        if edition == 'full':
            imports += ', playwright, yt_dlp'
        subprocess.run([str(runtime/'python.exe'), '-B', '-c', imports], check=True)
        for entry in ('client.py', 'mcp_bridge.py'):
            subprocess.run([str(runtime/'python.exe'), '-B', str(payload/'program'/entry), '--help'],
                           check=True, stdout=subprocess.DEVNULL)
        if any(payload.rglob('__pycache__')) or any(payload.rglob('*.pyc')):
            raise ValueError('Offline payload contains Python bytecode caches')
        files={path.relative_to(payload).as_posix():sha256(path) for path in sorted(payload.rglob('*')) if path.is_file()}
        manifest=payload/'release.json'
        manifest.write_text(json.dumps(dict(format=1,version=version,commit=commit,protocol=1,dataSchema=1,
                                           platform='windows',arch='x64',edition=edition,files=files),
                                       ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        digest=sha256(manifest)
        verify_package(payload,digest)
        payload.rename(output)
        return digest


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--version',required=True)
    parser.add_argument('--python-zip',required=True,type=Path)
    parser.add_argument('--wheels',required=True,type=Path)
    parser.add_argument('--launcher',required=True,type=Path)
    parser.add_argument('--edition', choices=['full','minimal'], default='full')
    parser.add_argument('--beam-build', type=Path)
    parser.add_argument('--webview2', type=Path)
    parser.add_argument('--stcomp-node-modules',type=Path)
    args=parser.parse_args()
    print('Manifest SHA-256:',build(args.output.resolve(),args.version,args.python_zip.resolve(),args.wheels.resolve(),
                                  args.launcher.resolve(), args.beam_build.resolve() if args.beam_build else None,
                                  args.webview2.resolve() if args.webview2 else None,
                                  args.stcomp_node_modules.resolve() if args.stcomp_node_modules else None,
                                  edition=args.edition))
