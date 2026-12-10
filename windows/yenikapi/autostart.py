"""Oturum açılışında yönetici yetkisiyle başlatma (Görev Zamanlayıcı; UAC sorusu çıkmaz).
Uygulama hatayla kapanırsa görev 1 dk içinde yeniden başlatır."""
from __future__ import annotations

import getpass
import os
import sys
import tempfile
from xml.sax.saxutils import escape

from .winutil import IS_WIN, run

TASK = "YeniKapi"


def _xml(exe: str) -> str:
    user = escape(os.environ.get("USERDOMAIN", "") + "\\" + getpass.getuser())
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>YeniKapı DPI aşım aracı</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{user}</UserId><Delay>PT5S</Delay></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{user}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure><Interval>PT1M</Interval><Count>10</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(exe)}</Command><Arguments>--autostart</Arguments></Exec></Actions>
</Task>
"""


def enable() -> bool:
    if not IS_WIN or not getattr(sys, "frozen", False):
        return False
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(_xml(sys.executable))
        return run(["schtasks", "/Create", "/TN", TASK, "/XML", path, "/F"]).returncode == 0
    finally:
        os.remove(path)


def disable() -> bool:
    if not IS_WIN:
        return False
    return run(["schtasks", "/Delete", "/TN", TASK, "/F"]).returncode == 0


def enabled() -> bool:
    if not IS_WIN:
        return False
    return run(["schtasks", "/Query", "/TN", TASK]).returncode == 0
