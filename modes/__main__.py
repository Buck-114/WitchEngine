"""JSON Lines command runner: python -m modes MODE --options '{...}'."""
import argparse
import json
import sys

from .registry import FACTORIES, create_session


# 功能：运行无界面的 JSON Lines 命令入口。
# 输入：命令行参数 argv（默认进程参数）及标准输入命令行。
# 输出：向标准输出写入快照和结果，正常结束返回 0。
def main(argv=None):
    parser = argparse.ArgumentParser(description='Headless mode command runner')
    parser.add_argument('mode', choices=FACTORIES)
    parser.add_argument('--options', default='{}', help='JSON constructor options')
    args = parser.parse_args(argv)
    try:
        options = json.loads(args.options)
        if not isinstance(options, dict):
            raise ValueError('options must be an object')
        session = create_session(args.mode, **options)
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps({'snapshot': session.snapshot()}, ensure_ascii=True), flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            result = session.dispatch(json.loads(line)).to_dict()
        except (ValueError, TypeError, RuntimeError, IndexError) as exc:
            result = {'error': type(exc).__name__, 'message': str(exc)}
        print(json.dumps(result, ensure_ascii=True), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
