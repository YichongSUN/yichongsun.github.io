"""Check the deployed stream using curl in a real 80-column terminal on Linux or macOS."""
import codecs
import errno
import fcntl
import json
import os
import pty
import struct
import subprocess
import termios
import time
from pathlib import Path


def capture(command):
    reader, writer = pty.openpty()
    try:
        fcntl.ioctl(writer, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        settings = termios.tcgetattr(writer)
        settings[1] &= ~termios.ONLCR  # The stream already contains CRLF.
        termios.tcsetattr(writer, termios.TCSANOW, settings)
        started = time.monotonic()
        process = subprocess.Popen(command, stdout=writer, stdin=subprocess.DEVNULL)
    except BaseException:
        os.close(reader)
        raise
    finally:
        os.close(writer)
    chunks = []
    try:
        while True:
            try:
                data = os.read(reader, 65536)
            except OSError as exc:
                if exc.errno != errno.EIO:  # Linux PTYs signal end of input with EIO.
                    raise
                break
            if not data:
                break
            chunks.append((time.monotonic() - started, data))
        if process.wait() or not chunks:
            raise RuntimeError(f'{command} returned no usable stream')
        return chunks, time.monotonic() - started
    finally:
        os.close(reader)
        if process.poll() is None:
            process.kill()
            process.wait()


def verify(key, args, intro, body_text=''):
    command = ['curl', *args]
    chunks, total = capture(command)
    first = chunks[0][0]
    body = b''.join(data for _, data in chunks)
    if body != (intro + body_text).encode():
        raise ValueError(f'{command} returned {len(body)} bytes that differ from this build')
    # Combine reads within 10 ms so a split write does not inflate the update count.
    events = []
    for received, data in chunks:
        offset = received - first
        if events and offset - events[-1][0] < 0.010:
            events[-1][1] += data
        else:
            events.append([offset, data])
    print(f'{" ".join(command)} | {len(body)} bytes | first {first:.3f}s | '
          f'stream {total-first:.3f}s | {len(events)} updates | last {events[-1][0]:.3f}s')
    if len(events) < 2 or events[-1][0] < 0.9:
        raise ValueError('Response was buffered')
    if body_text:
        remaining = len(intro.encode())
        updates = []
        for offset, data in events:
            remaining -= len(data)
            if remaining < 0:
                updates.append(offset)
        span = updates[-1] - updates[0]
        print(f'Body started at {updates[0]:.3f}s | {len(updates)} updates over {span:.3f}s')
        if len(updates) < 10 or span < 1:
            raise ValueError('Portfolio body was buffered')
    header = {
        'version': 2, 'width': 80, 'height': 24, 'command': ' '.join(command),
        'duration': round(total - first, 5), 'env': {'TERM': 'xterm-256color'},
    }
    decoder = codecs.getincrementaldecoder('utf-8')()
    with Path(f'{key}.cast').open('w', encoding='utf-8') as output:
        print(json.dumps(header), file=output)
        for offset, data in events:
            print(json.dumps([round(offset, 5), 'o', decoder.decode(data)], ensure_ascii=False), file=output)


if __name__ == '__main__':
    site = json.loads(Path('generated.json').read_bytes())
    intro = ''.join(chunk for _, chunk in site['frames'])
    body = ''.join(chunk for _, chunk in site['bodyFrames'])
    verify('http', ['yichongsun.com'], intro, body)
    verify('https', ['https://yichongsun.com'], intro, body)
    verify('demo', ['-N', 'https://yichongsun.com/demo'], intro)
