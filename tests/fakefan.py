"""Test helpers: a fake AirScape controller."""

from __future__ import annotations

from dataclasses import dataclass, field

MAC = "60:CB:FB:00:60:0E"
HOST = "192.0.2.10"

# Shaped like the controller's fanspd.cgi reply (one tag per line). Values are made up.
TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<airscapewhf>
<fanspd>{fanspd}</fanspd>
<doorinprocess>{doorinprocess}</doorinprocess>
<timeremaining>{timeremaining}</timeremaining>
<macaddr>{mac}</macaddr>
<ipaddr>{host}</ipaddr>
<model>{model}</model>
<softver>2.15.1</softver>
<interlock1>0</interlock1>
<interlock2>0</interlock2>
<cfm>{cfm}</cfm>
<power>{power}</power>
<house_temp>72</house_temp>
<DNS1>192.0.2.1</DNS1>
<attic_temp>{attic}</attic_temp>
<oa_temp>-99</oa_temp>
<server_response>Fan control "ok" &&</server_response>
<DIPS>11100</DIPS>
<switch2>1111</switch2>
<Setpoint>0</Setpoint>
</airscapewhf>
"""


@dataclass
class FakeFan:
    """Behaves like the controller: doors open before the speed shows, one step per press."""

    fanspd: int = 0
    max_speed: int = 10
    model: str = "3400 WHF"
    timeremaining: int = 0
    attic: int = 95
    door_polls: int = 2  # status reads while the doors open
    _opening: int = 0
    fail_next: int = 0  # answer the next N requests with a connection error
    stuck_at: int | None = None  # pretend the fan won't go past this speed
    commands: list[int] = field(default_factory=list)

    def status(self) -> str:
        if self._opening:
            self._opening -= 1
            if not self._opening:
                self.fanspd = 1
                self.timeremaining = self.timeremaining or 0
        return TEMPLATE.format(
            fanspd=self.fanspd,
            doorinprocess=1 if self._opening else 0,
            timeremaining=self.timeremaining,
            mac=MAC,
            host=HOST,
            model=self.model,
            cfm=self.fanspd * 300,
            power=self.fanspd * 25,
            attic=self.attic,
        )

    def command(self, cmd: int) -> None:
        self.commands.append(cmd)
        if cmd == 1:
            if self.fanspd == 0:
                if not self._opening:
                    self._opening = self.door_polls
            elif self.fanspd < self.max_speed and self.fanspd != self.stuck_at:
                self.fanspd += 1
        elif cmd == 2 and self.fanspd:
            self.timeremaining += 60
        elif cmd == 3 and self.fanspd > 1:
            self.fanspd -= 1
        elif cmd == 4:
            self.fanspd = 0
            self.timeremaining = 0
            self._opening = 0
