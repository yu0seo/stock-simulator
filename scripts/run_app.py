"""Build the checked-out frontend, then serve everything in this terminal."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
HOST = '127.0.0.1'
PORT = 8000


def main():
    os.chdir(ROOT)
    # Check before building; never stop a process that may belong to another app.
    try:
        with socket.socket() as listener:
            listener.bind((HOST, PORT))
    except OSError:
        print('8000번 포트를 사용할 수 없어요. 이미 실행 중이라면 http://127.0.0.1:8000 을 열어주세요.')
        print('이전 서버를 종료한 뒤 다시 실행하면 현재 코드를 적용할 수 있어요.')
        return 1

    node = shutil.which('node')
    if not node:
        # Also support the runtime installed on this development PC by Codex.
        bundled = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
        if bundled.is_file():
            node = str(bundled)
    if not node:
        print('Node.js를 찾지 못했어요. Node.js 설치 후 이 창을 다시 열어주세요.')
        return 1

    compiler = ROOT / 'node_modules/typescript/bin/tsc'
    vite = ROOT / 'node_modules/vite/bin/vite.js'
    if not compiler.is_file() or not vite.is_file():
        print('프론트엔드 의존성이 없어요. pnpm install 또는 npm install 후 다시 실행해주세요.')
        return 1

    print('현재 브랜치의 화면을 빌드하고 있어요...')
    for command in ([node, str(compiler), '--noEmit'], [node, str(vite), 'build']):
        result = subprocess.run(command, cwd=ROOT)
        if result.returncode:
            print('화면 빌드에 실패했어요. 위 오류를 확인해주세요. 서버는 시작하지 않았어요.')
            return 1

    sys.path.insert(0, str(ROOT / 'backend'))
    import uvicorn

    print('\n접속 주소: http://127.0.0.1:8000')
    print('이 창이 서버 실행 창이에요. 종료하려면 여기서 Ctrl+C를 누르세요.\n')
    # No reload process or background helper: Ctrl+C controls this server directly.
    uvicorn.run('app.main:app', host=HOST, port=PORT)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\n실행을 종료했어요.')
        raise SystemExit(0)
