"""Receive a version-scoped PCM WAV without accepting client filesystem paths."""
import base64
import binascii
import hashlib
import re
import time
import wave

import rewrite_system
import rewrite_voice


CHUNK_SIZE = 512 * 1024
MAX_SIZE = 128 * 1024 * 1024


def wav_duration(path):
    try:
        with wave.open(str(path), 'rb') as wav:
            frames = wav.getnframes()
            width = wav.getnchannels() * wav.getsampwidth()
            if not frames or not wav.getframerate() or frames * width > path.stat().st_size:
                raise ValueError('WAV 数据长度无效')
            wav.setpos(frames - 1)
            if len(wav.readframes(1)) != width:
                raise ValueError('WAV 音频不完整')
            return frames / wav.getframerate()
    except (wave.Error, EOFError, OSError) as exc:
        raise ValueError('需要完整的 PCM WAV 音频') from exc


def receive(args):
    manuscript, version = args.get('id'), args.get('versionId')
    text_hash, digest = args.get('sourceTextHash'), args.get('sha256')
    if (not re.fullmatch(r'[0-9a-f-]{36}', manuscript or '')
            or not re.fullmatch(r'v\d+', version or '')
            or not re.fullmatch(r'[0-9a-f]{12}', text_hash or '')
            or not re.fullmatch(r'[0-9a-f]{64}', digest or '')):
        raise ValueError('稿件、版本或摘要格式无效')
    total, offset = args.get('size'), args.get('offset')
    encoded = args.get('base64')
    if (type(total) is not int or not 44 < total <= MAX_SIZE or type(offset) is not int
            or not 0 <= offset < total or not isinstance(encoded, str)
            or not 0 < len(encoded) <= 4 * ((CHUNK_SIZE + 2) // 3)):
        raise ValueError('音频大小或分块参数无效')
    try:
        chunk = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError('音频分块编码无效') from exc
    if not 0 < len(chunk) <= min(CHUNK_SIZE, total - offset):
        raise ValueError('音频分块长度无效')
    label = rewrite_system.clean_text(args.get('label') or '导入的完整音频', 160)
    filename = f'import_{manuscript}_{version}_{text_hash}_{digest}.wav'
    target = rewrite_voice.audio_path(filename)
    incoming = target.parent / '.incoming'
    part = incoming / (filename + '.part')
    with rewrite_system.LOCK:
        if offset == 0 or offset + len(chunk) == total:
            _, saved = rewrite_voice.get_version(manuscript, version)
            text = rewrite_voice.spoken_text(saved['text'])
            if hashlib.sha256(text.encode()).hexdigest()[:12] != text_hash:
                raise ValueError('稿件正文已修改，请核对音频对应的版本')
        if offset == 0:
            incoming.mkdir(parents=True, exist_ok=True)
            for stale in incoming.glob('*.part'):
                if stale.stat().st_mtime < time.time() - 86400:
                    stale.unlink()
        if not target.exists():
            size = part.stat().st_size if part.exists() else 0
            if offset == size:
                with part.open('ab') as output:
                    output.write(chunk)
            elif offset + len(chunk) <= size:
                with part.open('rb') as previous:
                    previous.seek(offset)
                    if previous.read(len(chunk)) != chunk:
                        raise ValueError('重传内容不一致')
            else:
                raise ValueError('音频分块位置不一致')
        next_offset = offset + len(chunk)
        if next_offset < total:
            return {'offset': next_offset}
        with rewrite_voice.JOB_LOCK:
            job_id = rewrite_voice.LATEST.get((manuscript, version))
            if rewrite_voice.JOBS.get(job_id, {}).get('state') in ('queued', 'running'):
                raise ValueError('该版本正在生成配音，请完成后重试最后一块')
        if not target.exists():
            try:
                with part.open('rb') as stream:
                    if part.stat().st_size != total or hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                        raise ValueError('音频文件校验失败')
                wav_duration(part)
            except ValueError:
                part.unlink(missing_ok=True)
                raise
            part.replace(target)
        if target.stat().st_size != total:
            raise ValueError('音频大小与已有文件不一致')
        url = '/assets/rewrite-audio/' + filename
        previous = saved.get('voiceAudio') or {}
        if previous.get('url') == url and previous.get('label') == label:
            return {'offset': total, 'audio': previous}
        audio = {'source': 'import', 'label': label, 'url': url, 'bytes': total,
                 'duration': wav_duration(target), 'sha256': digest, 'sourceTextHash': text_hash,
                 'generatedAt': rewrite_system.now()}
        rewrite_system.attach_voice_audio(manuscript, version, audio, include_history=False)
        return {'offset': total, 'audio': audio}
