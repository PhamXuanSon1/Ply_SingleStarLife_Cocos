@echo off
rem Ply Preview chay doc lap (khong can Cocos): bam dup, hoac keo tha thu muc chua cac ban vao file nay.
rem Trong Cocos Creator thi dung menu Tools ^> Ply Preview.
where node 1>NUL 2>NUL
if errorlevel 1 (
  echo Can cai Node.js 18 tro len: https://nodejs.org
  pause
  exit /b 1
)
node "%~dp0cli.js" %* --lan --open
if errorlevel 1 pause
