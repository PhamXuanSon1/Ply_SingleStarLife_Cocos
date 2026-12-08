"""Lệnh `test`: chạy toàn bộ unit test trong unity2cocos/tests.

    python -B -P tools/unity-port/u2c.py test [-k <mẫu tên>] [-v]

Test chỉ dùng dữ liệu tự sinh trong tests/fixtures hoặc sinh trong code, không cần file game thật.
Test nào cần dữ liệu thật thì đọc đường dẫn từ biến môi trường U2C_SMOKE_* và tự skip khi không có.
"""
import argparse
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL_ROOT = os.path.dirname(os.path.dirname(HERE))


def main(argv):
    parser = argparse.ArgumentParser(prog='u2c.py test', description='Chạy unit test của bộ tool.')
    parser.add_argument('-k', dest='patterns', action='append', default=[], help='chỉ chạy test có tên khớp mẫu')
    parser.add_argument('-v', '--verbose', action='store_true')
    args = parser.parse_args(argv)
    loader = unittest.TestLoader()
    if args.patterns:
        loader.testNamePatterns = [p if '*' in p else f'*{p}*' for p in args.patterns]
    suite = loader.discover(HERE, pattern='test_*.py', top_level_dir=TOOL_ROOT)
    result = unittest.TextTestRunner(verbosity=2 if args.verbose else 1).run(suite)
    if result.testsRun == 0:
        print('Lỗi: không chạy được test nào.')
        return 1
    return 0 if result.wasSuccessful() else 1
