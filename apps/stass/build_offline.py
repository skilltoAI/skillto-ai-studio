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
PYTHON_ZIP_HASH = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'


def build(output, version, python_zip, wheels, launcher, beam_build, webview2, stcomp_node_modules=None):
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
                        'apps/stass','skills','scripts/install.py','README.md','docs/规范','技术规范.md'],cwd=ROOT,check=True)
        with zipfile.ZipFile(source_zip) as source:
            source.extractall(temp/'source')
        source = temp/'source'
        (source/'apps/stass').rename(payload/'program')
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
        webview_target = prerequisites/'MicrosoftEdgeWebView2RuntimeInstallerX64.exe'
        shutil.copyfile(webview2, webview_target)
        if webview_target.stat().st_size < 20_000_000:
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
        subprocess.run([sys.executable,'-m','pip','install','--no-index','--find-links',str(wheels),
                        '--only-binary=:all:','--no-compile','--target',str(runtime/'packages'),
                        '-r',str(payload/'program/requirements-windows.lock.txt')],check=True)
        for library in (runtime/'packages/pywin32_system32').glob('*.dll'):
            shutil.copy2(library, runtime/library.name)
        subprocess.run([str(runtime/'python.exe'),'-B','-c','import uvicorn, mcp, playwright, psycopg'],check=True)
        for entry in ('client.py', 'mcp_bridge.py'):
            subprocess.run([str(runtime/'python.exe'), str(payload/'program'/entry), '--help'],
                           check=True, stdout=subprocess.DEVNULL)
        if any(payload.rglob('__pycache__')) or any(payload.rglob('*.pyc')):
            raise ValueError('Offline payload contains Python bytecode caches')
        files={path.relative_to(payload).as_posix():sha256(path) for path in sorted(payload.rglob('*')) if path.is_file()}
        manifest=payload/'release.json'
        manifest.write_text(json.dumps(dict(format=1,version=version,commit=commit,protocol=1,dataSchema=1,
                                           platform='windows',arch='x64',files=files),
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
    parser.add_argument('--beam-build',required=True,type=Path)
    parser.add_argument('--webview2',required=True,type=Path)
    parser.add_argument('--stcomp-node-modules',type=Path)
    args=parser.parse_args()
    print('Manifest SHA-256:',build(args.output.resolve(),args.version,args.python_zip.resolve(),args.wheels.resolve(),
                                  args.launcher.resolve(),args.beam_build.resolve(),args.webview2.resolve(),
                                  args.stcomp_node_modules.resolve() if args.stcomp_node_modules else None))
