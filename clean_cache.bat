@echo off
REM ============================================================
REM  Root forwarder: the real cleaner lives in swim02\clean_cache.bat
REM  Double-click from EITHER folder - same result.
REM ============================================================
call "%~dp0swim02\clean_cache.bat" %*
exit /b %errorlevel%
