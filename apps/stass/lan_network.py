"""Select a local Windows adapter and scope the workstation's inbound firewall rule."""
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit


DNS_LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'


def external_https_origin(value):
    if not value:
        return ''
    parts = urlsplit(value)
    host = parts.hostname or ''
    port = parts.port
    authority = host if port is None else f'{host}:{port}'
    if (len(host) > 253 or not re.fullmatch(rf'(?:{DNS_LABEL}\.)+{DNS_LABEL}', host) or
            not host.rsplit('.', 1)[1][0].isalpha() or port == 0 or
            value.removesuffix('/') != f'https://{authority}'):
        raise ValueError('外部地址须为 HTTPS 域名，可带端口，无路径或查询参数')
    return f'https://{host if port == 443 else authority}'


def normalize_external_domains(entries):
    if not isinstance(entries, list) or len(entries) > 32:
        raise ValueError('最多可配置 32 个外部域名')
    domains, origins, aliases = [], set(), set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get('origin'), str) or not isinstance(entry.get('alias'), str):
            raise ValueError('请填写 HTTPS 地址与可选的短名称')
        origin = external_https_origin(entry['origin'].strip())
        alias = entry['alias'].strip().lower()
        if not origin or (alias and not re.fullmatch(DNS_LABEL, alias)):
            raise ValueError('短名称只能使用字母、数字和内部连字符')
        if origin in origins or (alias and alias in aliases):
            raise ValueError('HTTPS 地址和短名称不能重复')
        origins.add(origin)
        if alias:
            aliases.add(alias)
        domains.append({'origin': origin, 'alias': alias})
    return domains


def external_domains(state):
    if 'externalHttpsDomains' in state:
        return normalize_external_domains(state['externalHttpsDomains'])
    origin = external_https_origin(state.get('externalHttpsOrigin', ''))
    if not origin:
        return []
    host = urlsplit(origin).hostname
    alias = host.split('.', 1)[0] if host.endswith('.ts.net') else ''
    return [{'origin': origin, 'alias': alias}]


PRIVATE_NETWORKS = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


def listen_addresses(lan_address):
    if not lan_address:
        return ['127.0.0.1']
    address = IPv4Address(lan_address)
    if not any(address in network for network in PRIVATE_NETWORKS):
        raise ValueError('请选择本机网卡的局域网 IPv4 地址')
    return ['127.0.0.1', str(address)]


def windows_network_command(script, **settings):
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    return subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command',
                           "$ErrorActionPreference = 'Stop'\n" + script],
                          env={**os.environ, **settings}, capture_output=True, check=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=20).stdout.decode('ascii', 'replace')


def mac_network_addresses():
    adapters = subprocess.check_output(['/sbin/ifconfig', '-a'], text=True, timeout=5)
    results = []
    for block in re.split(r'(?m)(?=^\w+: flags=)', adapters):
        if not block or 'status: active' not in block:
            continue
        name = block.split(':', 1)[0]
        for address in re.findall(r'(?m)^\s+inet (\S+)', block):
            if any(IPv4Address(address) in network for network in PRIVATE_NETWORKS):
                results.append({'adapter': name, 'address': address})
    return results


def automatic_address():
    if sys.platform == 'darwin':
        return next((item['address'] for item in mac_network_addresses()
                     if item['adapter'].startswith('en')), '')
    # Use local adapter and route tables, including physical LANs with no gateway.
    candidates = windows_network_command("""
$hardware = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | ForEach-Object ifIndex)
$routes = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -PolicyStore ActiveStore -ErrorAction SilentlyContinue |
    Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | ForEach-Object ifIndex)
$addresses = @(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -PolicyStore ActiveStore |
    Where-Object { -not $_.SkipAsSource })
$priority = @($routes | Where-Object { $_ -in $hardware }) + $hardware + $routes
foreach ($index in $priority) {
    $addresses | Where-Object InterfaceIndex -eq $index | ForEach-Object IPAddress
}
""")
    for candidate in candidates.split():
        try:
            return listen_addresses(candidate)[1]
        except ValueError:
            continue
    return ''


def selected_address(state):
    mode = state.get('networkMode', 'auto')
    if mode == 'local':
        return ''
    if mode == 'manual' and state.get('lanAddress'):
        return listen_addresses(state['lanAddress'])[1]
    if mode != 'auto':
        raise ValueError('无效的工作台网络模式')
    try:
        return automatic_address()
    except (OSError, subprocess.SubprocessError):
        return ''


def update_firewall(state, address):
    """Only the named rule for this instance and its selected packaged interpreter."""
    try:
        windows_network_command("""
$name = 'Skillto-Studio-LAN-' + $env:STASS_RULE_INSTANCE
$rule = Get-NetFirewallRule -Name $name -PolicyStore PersistentStore -ErrorAction SilentlyContinue
if (!$env:STASS_RULE_ADDRESS) {
    if ($rule) { $rule | Remove-NetFirewallRule }
    return
}
$settings = @{
    Direction = 'Inbound'; Action = 'Allow'; Enabled = 'True'; Profile = 'Private'
    Program = $env:STASS_RULE_PROGRAM; Protocol = 'TCP'; LocalPort = $env:STASS_RULE_PORT
    LocalAddress = $env:STASS_RULE_ADDRESS; RemoteAddress = 'LocalSubnet'; EdgeTraversalPolicy = 'Block'
}
if ($rule) {
    $app = $rule | Get-NetFirewallApplicationFilter
    $ips = $rule | Get-NetFirewallAddressFilter
    $port = $rule | Get-NetFirewallPortFilter
    if ($rule.Enabled -eq 'True' -and $rule.Profile -eq 'Private' -and $rule.Direction -eq 'Inbound' -and
        $rule.Action -eq 'Allow' -and $rule.EdgeTraversalPolicy -eq 'Block' -and $app.Program -eq $settings.Program -and
        ($ips.LocalAddress -join ',') -eq $settings.LocalAddress -and ($ips.RemoteAddress -join ',') -eq 'LocalSubnet' -and
        $port.Protocol -eq 'TCP' -and ($port.LocalPort -join ',') -eq $settings.LocalPort) { return }
    Set-NetFirewallRule -Name $name -PolicyStore PersistentStore @settings | Out-Null
} else {
    New-NetFirewallRule -Name $name -DisplayName 'Skillto.ai Studio (LAN)' -PolicyStore PersistentStore @settings | Out-Null
}
""", STASS_RULE_INSTANCE=state['instanceId'], STASS_RULE_ADDRESS=address,
                                STASS_RULE_PROGRAM=state['program']['python'], STASS_RULE_PORT=str(state['port']))
    except (OSError, subprocess.SubprocessError):
        return '请在 Windows 防火墙的专用网络中允许工作台端口。' if address else ''
    return ''
