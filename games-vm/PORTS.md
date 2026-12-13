# Public game server ports (games VM 10.0.50.20, DMZ)

The router (ASR1001-X) rejects new UDP static NAT above ~5000 with "%Port N is being used by system"
(even with an explicit IP + extendable, and right after clearing translations). Ports 2000-5000 work,
so every public game port lives there. Internal port = public port (servers advertise their own port).

| Game            | Join                              | Ports (UDP unless noted)  |
| --------------- | --------------------------------- | ------------------------- |
| Rust            | rust.example.com:3015                | 3015 game, 3016 query     |
| Palworld        | palworld.example.com:3211            | 3211 game, 3212 query     |
| Valheim         | valheim.example.com:2456 (pw joinme) | 2456-2457                 |
| 7 Days to Die   | 7days.example.com:3300               | 3300 tcp+udp, 3301-3302   |
| Project Zomboid | zomboid.example.com:3261             | 3261-3262                 |
| Arma Reforger   | reforger.example.com:2001            | 2001 game, 2002 A2S query |
| Unturned        | unturned.example.com:3115            | 3115-3116                 |
| Garry's Mod     | gmod.example.com:3215                | 3215                      |
| Factorio        | factorio.example.com:3197            | 3197                      |

Router DMZ-IN seq 9 lets only the games VM's query replies reach the k8s node (Uptime Kuma).

## Router lines (2026-12-13): earlier low-port batch + 13 new PufferPanel games

```
configure terminal
ip nat inside source static udp 10.0.50.20 3016 interface TenGigabitEthernet0/0/1 3016
ip nat inside source static udp 10.0.50.20 3211 interface TenGigabitEthernet0/0/1 3211
ip nat inside source static udp 10.0.50.20 3212 interface TenGigabitEthernet0/0/1 3212
ip nat inside source static udp 10.0.50.20 3300 interface TenGigabitEthernet0/0/1 3300
ip nat inside source static udp 10.0.50.20 3301 interface TenGigabitEthernet0/0/1 3301
ip nat inside source static udp 10.0.50.20 3302 interface TenGigabitEthernet0/0/1 3302
ip nat inside source static udp 10.0.50.20 3261 interface TenGigabitEthernet0/0/1 3261
ip nat inside source static udp 10.0.50.20 3262 interface TenGigabitEthernet0/0/1 3262
ip nat inside source static udp 10.0.50.20 2002 interface TenGigabitEthernet0/0/1 2002
ip nat inside source static udp 10.0.50.20 3115 interface TenGigabitEthernet0/0/1 3115
ip nat inside source static udp 10.0.50.20 3116 interface TenGigabitEthernet0/0/1 3116
ip nat inside source static udp 10.0.50.20 3215 interface TenGigabitEthernet0/0/1 3215
ip nat inside source static udp 10.0.50.20 3197 interface TenGigabitEthernet0/0/1 3197
ip nat inside source static udp 10.0.50.20 3400 interface TenGigabitEthernet0/0/1 3400
ip nat inside source static udp 10.0.50.20 3410 interface TenGigabitEthernet0/0/1 3410
ip nat inside source static udp 10.0.50.20 3420 interface TenGigabitEthernet0/0/1 3420
ip nat inside source static udp 10.0.50.20 3430 interface TenGigabitEthernet0/0/1 3430
ip nat inside source static udp 10.0.50.20 3440 interface TenGigabitEthernet0/0/1 3440
ip nat inside source static udp 10.0.50.20 3441 interface TenGigabitEthernet0/0/1 3441
ip nat inside source static udp 10.0.50.20 3460 interface TenGigabitEthernet0/0/1 3460
ip nat inside source static udp 10.0.50.20 3461 interface TenGigabitEthernet0/0/1 3461
ip nat inside source static udp 10.0.50.20 3470 interface TenGigabitEthernet0/0/1 3470
ip nat inside source static udp 10.0.50.20 3471 interface TenGigabitEthernet0/0/1 3471
ip nat inside source static udp 10.0.50.20 3490 interface TenGigabitEthernet0/0/1 3490
ip nat inside source static udp 10.0.50.20 3491 interface TenGigabitEthernet0/0/1 3491
ip nat inside source static udp 10.0.50.20 3500 interface TenGigabitEthernet0/0/1 3500
ip nat inside source static udp 10.0.50.20 3510 interface TenGigabitEthernet0/0/1 3510
ip nat inside source static udp 10.0.50.20 3979 interface TenGigabitEthernet0/0/1 3979
ip nat inside source static tcp 10.0.50.20 3300 interface TenGigabitEthernet0/0/1 3300
ip nat inside source static tcp 10.0.50.20 3979 interface TenGigabitEthernet0/0/1 3979
ip access-list extended DMZ-IN
no 9
9 permit udp host 10.0.50.20 range 2001 3999 host 10.0.10.210
exit
end
write memory
```
