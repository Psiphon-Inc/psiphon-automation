#!/usr/bin/python
#
# Copyright (c) 2024, Psiphon Inc.
# All rights reserved.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

import hashlib
import re
import shlex
import tempfile
import os
import posixpath
import sys
import textwrap
import json
import psi_ssh
import psi_routes
import psi_ops_install
import random
from multiprocessing.pool import ThreadPool
from functools import wraps
from time import sleep

sys.path.insert(0, os.path.abspath(os.path.join('..', 'Server')))
try:
    # For Legacy servers
    import psi_config
except ImportError as error:
    print("Missing Legacy Server support: " + str(error))


#==== Legacy Deploy File Locations  ===========================================

BUILDS_ROOT = os.path.join('.', 'Builds')

SOURCE_FILES = [
    (('Automation',),
     ['psi_ops.py',
      'psi_ops_discovery.py',
      'psi_ops_cms.py',
      'psi_utils.py'
     ]),

    (('Server',),
     ['psi_config.py',
      'psi_psk.py',
      'psi_web.py',
      'psi_auth.py',
      'psi_geoip.py',
      'pam.py',
      'psi-check-services',
      'psi_web_patch.py'
     ]),

    (('go',  'meek-server'),
     ['meek-server.go'
     ]),

    (('go', 'utils', 'crypto'),
     ['crypto.go'
     ])
]

#==== TCS Configuration =======================================================

TCS_PSIPHOND_DOCKER_ENVIRONMENT_FILE_NAME = '/opt/psiphon/psiphond/config/psiphond.env'
TCS_PSIPHOND_CONFIG_FILE_NAME = '/opt/psiphon/psiphond/config/psiphond.config'
TCS_NATIVE_PSIPHOND_BINARY_FILE_NAME = '/opt/psiphon/psiphond/psiphond'
TCS_NATIVE_PSIPHOND_TEMP_BINARY_FILE_NAME = '/opt/psiphon/psiphond/psiphond.tmp'
TCS_PSIPHOND_LOG_FILE_NAME = '/var/log/psiphond/psiphond.log'
TCS_PSIPHOND_PROCESS_PROFILE_OUTPUT_DIRECTORY_NAME = '/var/log/psiphond'
TCS_TRAFFIC_RULES_FILE_NAME = '/opt/psiphon/psiphond/config/traffic-rules.config'
TCS_OSL_CONFIG_FILE_NAME = '/opt/psiphon/psiphond/config/osl.config'
TCS_TACTICS_CONFIG_FILE_NAME = '/opt/psiphon/psiphond/config/tactics.config'
TCS_PSINET_FILE_NAME = '/opt/psiphon/psiphond/data/psinet.json'
TCS_GEOIP_CITY_DATABASE_FILE_NAME = '/usr/local/share/GeoIP/GeoIP2-City.mmdb'
TCS_GEOIP_ISP_DATABASE_FILE_NAME = '/usr/local/share/GeoIP/GeoIP2-ISP.mmdb'
TCS_BLOCKLIST_CSV_FILE_NAME = '/opt/psiphon/psiphond/data/blocklist.csv'
TCS_TLS_DIRECTORY_NAME = '/opt/psiphon/psiphond/tls/'
TCS_TLS_CA_PEM_FILE_NAME = TCS_TLS_DIRECTORY_NAME + 'ca.pem'
TCS_TLS_KEY_PEM_FILE_NAME = TCS_TLS_DIRECTORY_NAME + 'client-key.pem'
TCS_TLS_CERT_PEM_FILE_NAME = TCS_TLS_DIRECTORY_NAME + 'client-cert.pem'

TCS_DOCKER_WEB_SERVER_PORT = 1025
TCS_SSH_DOCKER_PORT = 1026
TCS_OSSH_DOCKER_PORT = 1027
TCS_FRONTED_MEEK_OSSH_DOCKER_PORT = 1028
TCS_UNFRONTED_MEEK_OSSH_DOCKER_PORT = 1029
TCS_FRONTED_MEEK_HTTP_OSSH_DOCKER_PORT = 1030
TCS_UNFRONTED_MEEK_HTTPS_OSSH_DOCKER_PORT = 1031
TCS_UNFRONTED_MEEK_SESSION_TICKET_OSSH_DOCKER_PORT = 1032
TCS_QUIC_OSSH_DOCKER_PORT = 1033
TCS_TAPDANCE_OSSH_DOCKER_PORT = 1034
TCS_FRONTED_MEEK_QUIC_OSSH_DOCKER_PORT = 1035
TCS_CONJURE_OSSH_DOCKER_PORT = 1036
TCS_INPROXY_WEBRTC_SSH_DOCKER_PORT = 1037
TCS_INPROXY_WEBRTC_OSSH_DOCKER_PORT = 1038
TCS_INPROXY_WEBRTC_QUIC_OSSH_DOCKER_PORT = 1039
TCS_TLS_OSSH_DOCKER_PORT = 1040
TCS_SHADOWSOCKS_OSSH_DOCKER_PORT = 1041
TCS_INPROXY_WEBRTC_FRONTED_MEEK_OSSH_DOCKER_PORT = 1042
TCS_LIGHT_TLS_SSH_DOCKER_PORT = 1043
TCS_LIGHT_QUIC_SSH_DOCKER_PORT = 1044

# LIGHT-<ingress>-<egress>-SSH. psiphond runs one Light listener per egress
# transport, serving both ingress variants.
LIGHT_TLS_EGRESS_TUNNEL_PROTOCOLS = ('LIGHT-TLS-TLS-SSH', 'LIGHT-QUIC-TLS-SSH')
LIGHT_QUIC_EGRESS_TUNNEL_PROTOCOLS = ('LIGHT-TLS-QUIC-SSH', 'LIGHT-QUIC-QUIC-SSH')
LIGHT_TUNNEL_PROTOCOLS = LIGHT_TLS_EGRESS_TUNNEL_PROTOCOLS + LIGHT_QUIC_EGRESS_TUNNEL_PROTOCOLS
LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL = 'LIGHT-TLS-TLS-SSH'
LIGHT_QUIC_LISTENER_TUNNEL_PROTOCOL = 'LIGHT-QUIC-QUIC-SSH'

TCS_PSIPHOND_HOT_RELOAD_SIGNAL_COMMAND = 'systemctl kill --signal=USR1 psiphond'
TCS_PSIPHOND_STOP_ESTABLISHING_TUNNELS_SIGNAL_COMMAND = 'systemctl kill --signal=TSTP psiphond'
TCS_PSIPHOND_RESUME_ESTABLISHING_TUNNELS_SIGNAL_COMMAND = 'systemctl kill --signal=CONT psiphond'
TCS_PSIPHOND_START_COMMAND = '/opt/psiphon/psiphond_safe_start.sh'
TCS_PSIPHOND_SAFE_RESTART_COMMAND = '/opt/psiphon/psiphond_safe_start.sh restart'


#==============================================================================


def retry_decorator_returning_exception(function):
    @wraps(function)
    def wrapper(*args, **kwds):
        raised_exception = None
        for i in range(5):
            try:
                function(*args, **kwds)
                return None
            except Exception as e:
                print(str(e))
                raised_exception = e
        return raised_exception
    return wrapper


def run_in_parallel(thread_pool_size, function, arguments):
    pool = ThreadPool(thread_pool_size)
    results = pool.map(function, arguments)
    for result in results:
        if result:
            raise result


def deploy_implementation(host, servers, own_encoded_server_entries, server_entry_signature_public_key, discovery_strategy_value_hmac_key, dsl_server_ca_cert, plugins, TCS_psiphond_config_values):

    print('deploy implementation to host %s%s...' % (host.id, " (TCS) " if host.is_TCS else "", ))

    ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)

    if host.is_TCS:
        deploy_TCS_implementation(ssh, host, servers, own_encoded_server_entries, server_entry_signature_public_key, dsl_server_ca_cert, plugins, TCS_psiphond_config_values)
    else:
        deploy_legacy_implementation(ssh, host, discovery_strategy_value_hmac_key, plugins)

    ssh.close()


def deploy_legacy_implementation(ssh, host, discovery_strategy_value_hmac_key, plugins):

    # Copy server source code

    for (dir, filenames) in SOURCE_FILES:
        ssh.exec_command('mkdir -p %s' % (
                posixpath.join(psi_config.HOST_SOURCE_ROOT, *dir),))
        for filename in filenames:
            ssh.put_file(os.path.join(os.path.abspath('..'), *(dir + (filename,))),
                         posixpath.join(psi_config.HOST_SOURCE_ROOT, *(dir + (filename,))))
        ssh.exec_command('rm %s' % (posixpath.join(psi_config.HOST_SOURCE_ROOT, *(dir + ('*.pyc',))),))

    ssh.exec_command('chmod +x %s' % (
            posixpath.join(psi_config.HOST_SOURCE_ROOT, 'Server', 'psi_web.py'),))

    ssh.exec_command('chmod +x %s' % (
            posixpath.join(psi_config.HOST_SOURCE_ROOT, 'Server', 'psi_auth.py'),))

    ssh.exec_command('chmod +x %s' % (
            posixpath.join(psi_config.HOST_SOURCE_ROOT, 'Server', 'psi-check-services'),))

    remote_ip_down_file_path = posixpath.join(psi_config.HOST_IP_DOWN_DIR, 'psi-ip-down')
    ssh.put_file(os.path.join(os.path.abspath('..'), 'Server', 'psi-ip-down'),
                 remote_ip_down_file_path)
    ssh.exec_command('chmod +x %s' % (remote_ip_down_file_path,))

    remote_init_file_path = posixpath.join(psi_config.HOST_INIT_DIR, 'psiphonv')
    ssh.put_file(os.path.join(os.path.abspath('..'), 'Server', 'psi-init'),
                 remote_init_file_path)
    ssh.exec_command('chmod +x %s' % (remote_init_file_path,))
    ssh.exec_command('update-rc.d %s defaults' % ('psiphonv',))

    # Patch PAM config to use psi_auth.py
    ssh.exec_command('grep psi_auth.py /etc/pam.d/sshd || sed -i \'s/@include common-auth/auth       sufficient   pam_exec.so expose_authtok seteuid quiet \\/opt\\/PsiphonV\\/Server\\/psi_auth.py\\n@include common-auth/\' /etc/pam.d/sshd')

    # Restart server after source code updated

    ssh.exec_command('%s restart' % (remote_init_file_path,))

    # Set up meek-server if enabled for this host

    if host.meek_server_port:
        ssh.exec_command('mkdir -p /opt/gocode/src/bitbucket.org/psiphon/psiphon-circumvention-system/')
        ssh.exec_command('ln -s %s /opt/gocode/src/bitbucket.org/psiphon/psiphon-circumvention-system/' % (
                posixpath.join(psi_config.HOST_SOURCE_ROOT, 'go'),))
        ssh.exec_command('cd %s && GOBIN=. GOPATH=/opt/gocode/ go get' % (
                posixpath.join(psi_config.HOST_SOURCE_ROOT, 'go', 'meek-server'),))

        meek_remote_init_file_path = posixpath.join(psi_config.HOST_INIT_DIR, 'meek-server')
        ssh.put_file(os.path.join(os.path.abspath('..'), 'go', 'meek-server', 'meek-server-init'),
                meek_remote_init_file_path)
        ssh.exec_command('chmod +x %s' % (meek_remote_init_file_path,))
        ssh.exec_command('update-rc.d %s defaults' % ('meek-server',))

        ssh.exec_command('echo \'%s\' > /etc/meek-server.json' % (
                json.dumps({'Port': int(host.meek_server_port),
                            'ListenTLS': True if int(host.meek_server_port) == 443 else False,
                            'Fronted': True if host.meek_server_fronting_domain else False,
                            'CookiePrivateKeyBase64': host.meek_cookie_encryption_private_key,
                            'ObfuscatedKeyword': host.meek_server_obfuscated_key,
                            'GeoIpServicePort': psi_config.GEOIP_SERVICE_PORT,
                            'ClientIpAddressStrategyValueHmacKey': discovery_strategy_value_hmac_key}),))

        ssh.exec_command('%s restart' % (meek_remote_init_file_path,))

    # Install the cron job that calls psi-check-services

    cron_file = '/etc/cron.d/psi-check-services'
    ssh.exec_command('echo "SHELL=/bin/sh" > %s;' % (cron_file,) +
                     'echo "PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin" >> %s;' % (cron_file,) +
                     'echo "*/5 * * * * root %s" >> %s' % (
            posixpath.join(psi_config.HOST_SOURCE_ROOT, 'Server', 'psi-check-services'), cron_file))

    # Copy the rate-limiting scripts

    remote_rate_limit_start_file_path = posixpath.join(psi_config.HOST_IP_UP_DIR, 'rate-limit')
    ssh.put_file(os.path.join(os.path.abspath('..'), 'Server', 'rate-limit-start'),
                 remote_rate_limit_start_file_path)
    ssh.exec_command('chmod +x %s' % (remote_rate_limit_start_file_path,))
    remote_rate_limit_end_file_path = posixpath.join(psi_config.HOST_IP_DOWN_DIR, 'rate-limit')
    ssh.put_file(os.path.join(os.path.abspath('..'), 'Server', 'rate-limit-end'),
                 remote_rate_limit_end_file_path)
    ssh.exec_command('chmod +x %s' % (remote_rate_limit_end_file_path,))

    for plugin in plugins:
        if hasattr(plugin, 'deploy_implementation'):
            plugin.deploy_implementation(ssh)


def deploy_TCS_implementation(ssh, host, servers, own_encoded_server_entries, server_entry_signature_public_key, dsl_server_ca_cert, plugins, TCS_psiphond_config_values):

    # Limitation: only one server per host currently implemented
    # Multiple IP addresses (and servers) can be supported by port forwarding to the host IP address
    server = [server for server in servers if server.ip_address == host.ip_address][0]

    # Upload mtls/DSL server keys
    ssh.exec_command(f'mkdir -p {TCS_TLS_DIRECTORY_NAME}')
    ssh.exec_command(f'chown psiphond:psiphond {TCS_TLS_DIRECTORY_NAME}')
    put_file_with_content(ssh, dsl_server_ca_cert, TCS_TLS_CA_PEM_FILE_NAME)
    put_file_with_content(ssh, host.mtls_client_key, TCS_TLS_KEY_PEM_FILE_NAME)
    put_file_with_content(ssh, host.mtls_client_cert, TCS_TLS_CERT_PEM_FILE_NAME)
    ssh.exec_command(f'chown psiphond:psiphond {TCS_TLS_DIRECTORY_NAME + "*"} && chmod 600 {TCS_TLS_DIRECTORY_NAME + "*"}')

    # Query host memory
    try:
        meminfo_output = ssh.exec_command('awk \'/MemTotal/{print $2}\' /proc/meminfo', muted=True)
        host_memory_total_kb = int(meminfo_output.strip())
    except:
        host_memory_total_kb = None

    # Upload psiphond.config
    put_file_with_content(
        ssh,
        make_psiphond_config(host, server, own_encoded_server_entries, server_entry_signature_public_key, TCS_psiphond_config_values, host_memory_total_kb),
        TCS_PSIPHOND_CONFIG_FILE_NAME)

    ssh.exec_command('touch %s' % (TCS_BLOCKLIST_CSV_FILE_NAME,))

    # Create the log file, since psiphond no longer does that to avoid a race condition with logrotate
    ssh.exec_command('touch %s' % (TCS_PSIPHOND_LOG_FILE_NAME,))
    ssh.exec_command('chown psiphond:psiphond %s' % (TCS_PSIPHOND_LOG_FILE_NAME,))

    for plugin in plugins:
        if hasattr(plugin, 'deploy_implementation'):
            plugin.deploy_implementation(ssh, host)

    if host.TCS_type == 'NATIVE':
        # Upload psiphond, restart service
        # Push psiphond from bitbucket repo (Server/psiphond/psiphond) to host.
        ssh.put_file(os.path.join(os.path.abspath('..'), 'Server', 'psiphond', 'psiphond'),
            TCS_NATIVE_PSIPHOND_TEMP_BINARY_FILE_NAME)
        ssh.exec_command('mv %s %s' % (TCS_NATIVE_PSIPHOND_TEMP_BINARY_FILE_NAME, TCS_NATIVE_PSIPHOND_BINARY_FILE_NAME))

        # Symlink the psiphond binary to /usr/local/bin/
        ssh.exec_command('ln -fs %s /usr/local/bin/psiphond' % (TCS_NATIVE_PSIPHOND_BINARY_FILE_NAME))
        ssh.exec_command('chmod +x %s' % (TCS_NATIVE_PSIPHOND_BINARY_FILE_NAME))

        # Setup kernel caps to allow psiphond to bind to a privileged service port
        caps = "CAP_NET_ADMIN,CAP_NET_BIND_SERVICE"
        if host.run_packet_manipulator:
            caps += ",CAP_NET_RAW"
        ssh.exec_command('setcap %s=+eip %s' % (caps, TCS_NATIVE_PSIPHOND_BINARY_FILE_NAME))

        # Set environment variables for psiphond
        ssh.exec_command('mkdir -p /etc/systemd/system/psiphond.service.d')
        godebug_env_content = '''[Service]
Environment=\"GODEBUG=disablethp=1,multipathtcp=0\"
'''
        put_file_with_content(ssh, godebug_env_content, '/etc/systemd/system/psiphond.service.d/01-env-godebug.conf')
        ssh.exec_command('systemctl daemon-reload')

        # Restart service (Using Start scipt instead of systemctl)
        ssh.exec_command(TCS_PSIPHOND_SAFE_RESTART_COMMAND)
    elif host.TCS_type == 'DOCKER':
        # Upload psiphond.env

        external_protocol_ports = get_supported_protocol_ports(host, server)
        docker_protocol_ports = get_supported_protocol_ports(host, server, external_ports=False)

        if server.capabilities['handshake']:
            external_protocol_ports['handshake'] = server.web_server_port
            docker_protocol_ports['handshake'] = TCS_DOCKER_WEB_SERVER_PORT

        port_mappings = ' '.join(
            ["-p %s:%s" % (external_port,docker_protocol_ports[protocol],) for (protocol, external_port) in external_protocol_ports.items()])

        psiphond_env_content = '''
DOCKER_CONTENT_TRUST=1

CONTAINER_TAG=production
CONTAINER_PORT_STRING="%s"
CONTAINER_VOLUME_STRING="-v /opt/psiphon/psiphond/config:/opt/psiphon/psiphond/config -v /opt/psiphon/psiphond/data:/opt/psiphon/psiphond/data -v /var/log/psiphond:/var/log/psiphond -v /usr/local/share/GeoIP:/usr/local/share/GeoIP"
CONTAINER_ULIMIT_STRING="--ulimit nofile=1000000:1000000"
CONTAINER_SYSCTL_STRING="--sysctl 'net.ipv4.ip_local_port_range=1100 65535'"
''' % (port_mappings,)

        put_file_with_content(
            ssh,
            psiphond_env_content,
            TCS_PSIPHOND_DOCKER_ENVIRONMENT_FILE_NAME)
    else:
        raise 'Unhandled host.TCS_type: ' + host.TCS_type

    # Note: not invoking TCS_PSIPHOND_START_COMMAND here as psiphond expects
    # the psinet and traffic rules data to exist when it starts. The enable
    # is delayed until deploy_TCS_data.


def make_psiphond_config(host, server, own_encoded_server_entries, server_entry_signature_public_key, TCS_psiphond_config_values, host_memory_total_kb=None):

    # Missing TCS_psiphond_config_values items throw KeyError. This is intended. Don't forget to configure these values.

    config = {}

    config['LogLevel'] = 'info'

    config['LogFilename'] = TCS_PSIPHOND_LOG_FILE_NAME

    config['ProcessProfileOutputDirectory'] = TCS_PSIPHOND_PROCESS_PROFILE_OUTPUT_DIRECTORY_NAME

    config['ProcessBlockProfileDurationSeconds'] = 30

    config['ProcessCPUProfileDurationSeconds'] = 30

    if host.TCS_type == 'NATIVE':    
        config['RunPacketTunnel'] = True
        config['PacketTunnelSudoNetworkConfigCommands'] = True
    elif host.TCS_type == 'DOCKER':
        config['RunPacketTunnel'] = False
        config['PacketTunnelSudoNetworkConfigCommands'] = False
    else:
        raise 'Unhandled host.TCS_type: ' + host.TCS_type

    if host.run_packet_manipulator:
        config['RunPacketManipulator'] = True

    config['DiscoveryValueHMACKey'] = TCS_psiphond_config_values['DiscoveryValueHMACKey']

    config['GeoIPDatabaseFilenames'] = [TCS_GEOIP_CITY_DATABASE_FILE_NAME, TCS_GEOIP_ISP_DATABASE_FILE_NAME]

    config['PsinetDatabaseFilename'] = TCS_PSINET_FILE_NAME

    config['TrafficRulesFilename'] = TCS_TRAFFIC_RULES_FILE_NAME

    config['OSLConfigFilename'] = TCS_OSL_CONFIG_FILE_NAME

    config['TacticsConfigFilename'] = TCS_TACTICS_CONFIG_FILE_NAME

    config['BlocklistFilename'] = TCS_BLOCKLIST_CSV_FILE_NAME

    config['BlocklistActive'] = True

    # TCS_psiphond_config_values['AccessControlVerificationKeyRing'] is a string value, set with psi_ops.set_TCS_psiphond_config_values,
    # containing a JSON-encoded https://godoc.org/github.com/Psiphon-Labs/psiphon-tunnel-core/psiphon/common/accesscontrol#VerificationKeyRing
    config['AccessControlVerificationKeyRing'] = json.loads(TCS_psiphond_config_values['AccessControlVerificationKeyRing'])

    config['LoadMonitorPeriodSeconds'] = 60

    config['UDPInterceptUdpgwServerAddress'] = '127.0.0.1:7300'

    config['HostID'] = host.id
    config['HostProvider'] = host.provider

    if host.TCS_type == 'NATIVE':    
        config['ServerIPAddress'] = server.internal_ip_address
        config['WebServerPort'] = int(server.web_server_port)
        config['TunnelProtocolPorts'] = get_supported_protocol_ports(host, server, external_ports=True)
    elif host.TCS_type == 'DOCKER':
        config['ServerIPAddress'] = '0.0.0.0'
        config['WebServerPort'] = TCS_DOCKER_WEB_SERVER_PORT
        # gets the Docker ports
        config['TunnelProtocolPorts'] = get_supported_protocol_ports(host, server, external_ports=False)
    else:
        raise 'Unhandled host.TCS_type: ' + host.TCS_type

    if host.passthrough_address is not None and len(host.passthrough_address) > 0:
        config['TunnelProtocolPassthroughAddresses'] = {}
        for protocol, port in config['TunnelProtocolPorts'].items():
            if tunnel_protocol_supports_passthrough(protocol):
                config['TunnelProtocolPassthroughAddresses'][protocol] = host.passthrough_address

    if server_runs_light(server):
        config['LightCertificate'] = host.light_certificate
        config['LightPrivateKey'] = host.light_private_key
        config['LightRootObfuscationSecret'] = host.light_root_obfuscation_secret
        # Required for the Light TLS listener. Separate from
        # host.passthrough_address, which applies to other protocols.
        if LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL in config['TunnelProtocolPorts']:
            assert(host.light_passthrough_address)
            config.setdefault('TunnelProtocolPassthroughAddresses', {})
            config['TunnelProtocolPassthroughAddresses'][LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL] = host.light_passthrough_address
        # Optional, for trusted proxies such as Hosted Conduit.
        light_trusted_proxy_authorization_public_key = TCS_psiphond_config_values.get('LightTrustedProxyAuthorizationPublicKey', None)
        if light_trusted_proxy_authorization_public_key:
            config['LightTrustedProxyAuthorizationPublicKey'] = light_trusted_proxy_authorization_public_key

    if not host.passthrough_version:
        config['LegacyPassthrough'] = True
    elif host.passthrough_version == 2:
        config['LegacyPassthrough'] = False
    else:
        raise 'Invalid host.passthrough_version: ' + host.passthrough_version

    config['EnableGQUIC'] = True if host.enable_gquic else False

    config['WebServerSecret'] = server.web_server_secret
    config['WebServerCertificate'] = server.web_server_certificate
    config['WebServerPrivateKey'] = server.web_server_private_key

    config['WebServerPortForwardAddress'] = "%s:%d" % (server.ip_address, int(server.web_server_port))

    if host.TCS_type == 'NATIVE':
        pass
    elif host.TCS_type == 'DOCKER':
        # Redirect tunneled web server requests to the containerized web server address
        config['WebServerPortForwardRedirectAddress'] = "%s:%d" % ('127.0.0.1', TCS_DOCKER_WEB_SERVER_PORT)
    else:
        raise 'Unhandled host.TCS_type: ' + host.TCS_type

    config['SSHPrivateKey'] = server.TCS_ssh_private_key
    config['SSHServerVersion'] = TCS_psiphond_config_values['SSHServerVersion']
    config['SSHUserName'] = server.ssh_username
    config['SSHPassword'] = server.ssh_password

    if server.capabilities['SSH'] or server.capabilities['OSSH'] or server.capabilities['FRONTED-MEEK'] or server.capabilities['FRONTED-MEEK-QUIC'] or server.capabilities['UNFRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] or server.capabilities['QUIC'] or server.capabilities['TLS'] or server.capabilities['SHADOWSOCKS'] or server.capabilities['TAPDANCE'] or server.capabilities['CONJURE'] or server.capabilities['INPROXY-WEBRTC-OSSH'] or server.capabilities['INPROXY-WEBRTC-QUIC-OSSH'] or server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH'] or server_runs_light(server):
        config['ObfuscatedSSHKey'] = server.ssh_obfuscated_key

    if server.capabilities['SHADOWSOCKS']:
        config['ShadowsocksKey'] = server.shadowsocks_key

    if server.capabilities['FRONTED-MEEK'] or server.capabilities['FRONTED-MEEK-QUIC'] or server.capabilities['UNFRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] or server.capabilities['FRONTED-MEEK-BROKER'] or server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH']:
        config['MeekCookieEncryptionPrivateKey'] = host.meek_cookie_encryption_private_key
        config['MeekObfuscatedKey'] = host.meek_server_obfuscated_key
        config['MeekCertificateCommonName'] = TCS_psiphond_config_values['MeekCertificateCommonName']
        config['MeekProhibitedHeaders'] = TCS_psiphond_config_values['MeekProhibitedHeaders']
        config['MeekProxyForwardedForHeaders'] = TCS_psiphond_config_values['MeekProxyForwardedForHeaders']

    if server.capabilities['TLS']:
        config['MeekObfuscatedKey'] = host.meek_server_obfuscated_key

    # Scale MaxConcurrentSSHHandshakes based on host memory.
    if host_memory_total_kb is not None:
        host_memory_gb = host_memory_total_kb / (1024 * 1024)
        config['MaxConcurrentSSHHandshakes'] = max(2000, int(host_memory_gb * 2000))
    else:
        config['MaxConcurrentSSHHandshakes'] = 2000

    # SSHBeginHandshakeTimeoutMillisecondsList/SSHHandshakeTimeoutMillisecondsList
    # should be Python lists of integer millisecond values.

    ssh_begin_handshake_timeouts = TCS_psiphond_config_values.get('SSHBeginHandshakeTimeoutMillisecondsList', None)
    if ssh_begin_handshake_timeouts is not None:
        assert(isinstance(ssh_begin_handshake_timeouts, list))
        config['SSHBeginHandshakeTimeoutMilliseconds'] = random.choice(ssh_begin_handshake_timeouts)

    ssh_handshake_timeouts = TCS_psiphond_config_values.get('SSHHandshakeTimeoutMillisecondsList', None)
    if ssh_handshake_timeouts is not None:
        assert(isinstance(ssh_handshake_timeouts, list))
        config['SSHHandshakeTimeoutMilliseconds'] = random.choice(ssh_handshake_timeouts)

    config['OwnEncodedServerEntries'] = own_encoded_server_entries

    if server.capabilities['FRONTED-MEEK-BROKER']:
        config['MeekServerRunInproxyBroker'] = True
        config['MeekServerInproxyBrokerOnly'] = len(config['TunnelProtocolPorts']) == 1
        config['InproxyBrokerSessionPrivateKey'] = host.inproxy_broker_session_private_key
        config['InproxyBrokerObfuscationRootSecret'] = host.inproxy_broker_obfuscation_root_secret
        config['InproxyBrokerServerEntrySignaturePublicKey'] = server_entry_signature_public_key
        config['MeekRequiredHeaders'] = TCS_psiphond_config_values['InproxyBrokerMeekRequiredHeaders']
        config['MeekRequiredHeadersNonStrict'] = True
        config['InproxyObfuscationAntiReplayHistorySize'] = -1
        
    if server.capabilities['INPROXY-WEBRTC-SSH'] or server.capabilities['INPROXY-WEBRTC-OSSH'] or server.capabilities['INPROXY-WEBRTC-QUIC-OSSH'] or server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH']:
        config['InproxyServerSessionPrivateKey'] = host.inproxy_server_session_private_key
        config['InproxyServerObfuscationRootSecret'] = host.inproxy_server_obfuscation_root_secret

    if server.capabilities['FRONTED-MEEK-TACTICS']:
        config['TacticsRequestPublicKey'] = host.tactics_request_public_key
        config['TacticsRequestPrivateKey'] = host.tactics_request_private_key
        config['TacticsRequestObfuscatedKey'] = host.tactics_request_obfuscated_key

    if server.capabilities['FRONTED-MEEK-BROKER']:
        config['LogFormat'] = 'protobuf'
    else:
        config['LogFormat'] = 'both'

    config['MetricSocketPath'] = TCS_psiphond_config_values['MetricSocketPath']
    config['LogDestinationPrefix'] = TCS_psiphond_config_values['LogDestinationPrefix']

    dsl_relay_service_address = TCS_psiphond_config_values.get('DSLRelayServiceAddress', None)
    if dsl_relay_service_address:
        config['DSLRelayServiceAddress'] = dsl_relay_service_address
        config['DSLRelayCACertificatesFilename'] = TCS_TLS_CA_PEM_FILE_NAME
        config['DSLRelayHostCertificateFilename'] = TCS_TLS_CERT_PEM_FILE_NAME
        config['DSLRelayHostKeyFilename'] = TCS_TLS_KEY_PEM_FILE_NAME

    config['ProxyProtocolHeaderCustomTLVs'] = TCS_psiphond_config_values.get('ProxyProtocolHeaderCustomTLVs', None)
    config['ProxyProtocolHeaderMACKeys'] = TCS_psiphond_config_values.get('ProxyProtocolHeaderMACKeys', None)

    return json.dumps(config)


# get_supported_protocol_ports returns a map of protocol name to protocol
# port with entries for each protocol supported on the host/server.
# Optional keyword args:
# - external_ports=True (the default) to get public ports,
#   or external_ports=False to get Docker ports.
# - quic_ports=True (the default) to include quic protocols,
#   or quic_ports=False to exclude quic protocols.
# - meek_ports=True (the default) to include meek protocols,
#   or meek_ports=False to exclude meek protocols.
def get_supported_protocol_ports(host, server, **kwargs):

    external_ports = kwargs['external_ports'] if 'external_ports' in kwargs else True
    quic_ports = kwargs['quic_ports'] if 'quic_ports' in kwargs else True
    meek_ports = kwargs['meek_ports'] if 'meek_ports' in kwargs else True

    TCS_protocols = [
        ('SSH', TCS_SSH_DOCKER_PORT),
        ('OSSH', TCS_OSSH_DOCKER_PORT),
        ('TLS-OSSH', TCS_TLS_OSSH_DOCKER_PORT),
        ('SHADOWSOCKS-OSSH', TCS_SHADOWSOCKS_OSSH_DOCKER_PORT),
        ('TAPDANCE-OSSH', TCS_TAPDANCE_OSSH_DOCKER_PORT),
        ('CONJURE-OSSH', TCS_CONJURE_OSSH_DOCKER_PORT),
        ('INPROXY-WEBRTC-SSH', TCS_INPROXY_WEBRTC_SSH_DOCKER_PORT),
        ('INPROXY-WEBRTC-OSSH', TCS_INPROXY_WEBRTC_OSSH_DOCKER_PORT),
        (LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL, TCS_LIGHT_TLS_SSH_DOCKER_PORT),
    ]

    if quic_ports:
        TCS_protocols += [
            ('QUIC-OSSH', TCS_QUIC_OSSH_DOCKER_PORT),
            ('INPROXY-WEBRTC-QUIC-OSSH', TCS_INPROXY_WEBRTC_QUIC_OSSH_DOCKER_PORT),
            (LIGHT_QUIC_LISTENER_TUNNEL_PROTOCOL, TCS_LIGHT_QUIC_SSH_DOCKER_PORT),
        ]

    if meek_ports:
        TCS_protocols += [
            ('FRONTED-MEEK-OSSH', TCS_FRONTED_MEEK_OSSH_DOCKER_PORT),
            ('UNFRONTED-MEEK-OSSH', TCS_UNFRONTED_MEEK_OSSH_DOCKER_PORT),
            ('FRONTED-MEEK-HTTP-OSSH', TCS_FRONTED_MEEK_HTTP_OSSH_DOCKER_PORT),
            ('UNFRONTED-MEEK-HTTPS-OSSH', TCS_UNFRONTED_MEEK_HTTPS_OSSH_DOCKER_PORT),
            ('UNFRONTED-MEEK-SESSION-TICKET-OSSH', TCS_UNFRONTED_MEEK_SESSION_TICKET_OSSH_DOCKER_PORT),
            ('FRONTED-MEEK-QUIC-OSSH', TCS_FRONTED_MEEK_QUIC_OSSH_DOCKER_PORT),
            ('INPROXY-WEBRTC-FRONTED-MEEK-OSSH', TCS_INPROXY_WEBRTC_FRONTED_MEEK_OSSH_DOCKER_PORT),
        ]

    supported_protocol_ports = {}

    # The support logic encodes special case rules. Some protocols
    # don't have corresponding server record capabilities or ports,
    # for example.

    for (protocol, docker_port) in TCS_protocols:
        if protocol == 'SSH' and server.capabilities['SSH']:
                supported_protocol_ports[protocol] = int(server.ssh_port) if external_ports else docker_port

        if protocol == 'OSSH' and server.capabilities['OSSH']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_port) if external_ports else docker_port

        if protocol == 'QUIC-OSSH' and server.capabilities['QUIC']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_quic_port) if external_ports else docker_port

        if protocol == 'TLS-OSSH' and server.capabilities['TLS']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_tls_port) if external_ports else docker_port

        if protocol == 'SHADOWSOCKS-OSSH' and server.capabilities['SHADOWSOCKS']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_shadowsocks_port) if external_ports else docker_port

        if protocol == 'TAPDANCE-OSSH' and server.capabilities['TAPDANCE']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_tapdance_port) if external_ports else docker_port

        if protocol == 'CONJURE-OSSH' and server.capabilities['CONJURE']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_conjure_port) if external_ports else docker_port

        if protocol == 'FRONTED-MEEK-OSSH' and (server.capabilities['FRONTED-MEEK'] or server.capabilities['FRONTED-MEEK-QUIC'] or server.capabilities['FRONTED-MEEK-BROKER']):
                supported_protocol_ports[protocol] = 443 if external_ports else docker_port

        if protocol == 'UNFRONTED-MEEK-OSSH' and server.capabilities['UNFRONTED-MEEK'] and not int(host.meek_server_port) == 443:
                supported_protocol_ports[protocol] = int(host.meek_server_port) if external_ports else docker_port

        if protocol == 'FRONTED-MEEK-HTTP-OSSH' and server.capabilities['FRONTED-MEEK'] and host.alternate_meek_server_fronting_hosts:
                supported_protocol_ports[protocol] = 80 if external_ports else docker_port

        if protocol == 'UNFRONTED-MEEK-HTTPS-OSSH' and server.capabilities['UNFRONTED-MEEK'] and int(host.meek_server_port) == 443:
                supported_protocol_ports[protocol] = int(host.meek_server_port) if external_ports else docker_port

        if protocol == 'UNFRONTED-MEEK-SESSION-TICKET-OSSH' and server.capabilities['UNFRONTED-MEEK-SESSION-TICKET']:
                supported_protocol_ports[protocol] = int(host.meek_server_port) if external_ports else docker_port

        if protocol == 'FRONTED-MEEK-QUIC-OSSH' and server.capabilities['FRONTED-MEEK-QUIC']:
                supported_protocol_ports[protocol] = 443 if external_ports else docker_port

        if protocol == 'INPROXY-WEBRTC-SSH' and server.capabilities['INPROXY-WEBRTC-SSH']:
                supported_protocol_ports[protocol] = int(server.ssh_inproxy_webrtc_port) if external_ports else docker_port

        if protocol == 'INPROXY-WEBRTC-OSSH' and server.capabilities['INPROXY-WEBRTC-OSSH']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_inproxy_webrtc_port) if external_ports else docker_port

        if protocol == 'INPROXY-WEBRTC-QUIC-OSSH' and server.capabilities['INPROXY-WEBRTC-QUIC-OSSH']:
                supported_protocol_ports[protocol] = int(server.ssh_obfuscated_quic_inproxy_webrtc_port) if external_ports else docker_port

        if protocol == 'INPROXY-WEBRTC-FRONTED-MEEK-OSSH' and server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH']:
                supported_protocol_ports[protocol] = 443 if external_ports else docker_port

        if protocol == LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL and server_runs_light_tls(server):
                supported_protocol_ports[protocol] = int(server.light_tls_ssh_port) if external_ports else docker_port

        if protocol == LIGHT_QUIC_LISTENER_TUNNEL_PROTOCOL and server_runs_light_quic(server):
                supported_protocol_ports[protocol] = int(server.light_quic_ssh_port) if external_ports else docker_port

    return supported_protocol_ports


def server_runs_light_tls(server):
    return bool(server.light_tls_ssh_port) and any(server.capabilities.get(protocol) for protocol in LIGHT_TLS_EGRESS_TUNNEL_PROTOCOLS)


def server_runs_light_quic(server):
    return bool(server.light_quic_ssh_port) and any(server.capabilities.get(protocol) for protocol in LIGHT_QUIC_EGRESS_TUNNEL_PROTOCOLS)


def server_runs_light(server):
    return server_runs_light_tls(server) or server_runs_light_quic(server)


def server_supports_passthrough(server, host):
    return server.capabilities['UNFRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] or server.capabilities['TLS']


def server_entry_capability_supports_passthrough(capability):
    return capability in ['UNFRONTED-MEEK-HTTPS', 'UNFRONTED-MEEK-SESSION-TICKET']


def tunnel_protocol_supports_passthrough(protocol):
    return protocol in ['UNFRONTED-MEEK-OSSH', 'UNFRONTED-MEEK-HTTPS-OSSH', 'UNFRONTED-MEEK-SESSION-TICKET-OSSH', 'TLS-OSSH']


# hosts_and_servers is a list of tuples: [(host, [server, ...]), ...]
def deploy_implementation_to_hosts(hosts_and_servers, own_encoded_server_entries_generator, server_entry_signature_public_key, discovery_strategy_value_hmac_key, dsl_server_ca_cert, plugins, TCS_psiphond_config_values):

    @retry_decorator_returning_exception
    def do_deploy_implementation(host_and_servers):
        try:
            host = host_and_servers[0]
            servers = host_and_servers[1]
            own_encoded_server_entries = own_encoded_server_entries_generator(host.id)
            deploy_implementation(host, servers, own_encoded_server_entries, server_entry_signature_public_key, discovery_strategy_value_hmac_key, dsl_server_ca_cert, plugins, TCS_psiphond_config_values)
        except:
            print('Error deploying implementation to host %s' % (host.id,))
            raise
        host.log('deploy implementation')

    run_in_parallel(20, do_deploy_implementation, hosts_and_servers)
    restart_psiphond_service_on_hosts([host for host in (host_and_servers[0] for host_and_servers in hosts_and_servers)
                                                        if host.is_TCS and host.TCS_type == 'DOCKER'])


def deploy_data(host, host_data, TCS_traffic_rules_set, TCS_OSL_config, TCS_tactics_config_template, TCS_blocklist_csv):

    print('deploy data to host %s%s...' % (host.id, " (TCS) " if host.is_TCS else "", ))

    ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)

    if host.is_TCS:
        deploy_TCS_data(ssh, host, host_data, TCS_traffic_rules_set, TCS_OSL_config, TCS_tactics_config_template, TCS_blocklist_csv)
    else:
        deploy_legacy_data(ssh, host, host_data)

    ssh.close()


def deploy_legacy_data(ssh, host, host_data):

    raise Exception('deploy_legacy_data is no longer supported')

    # Stop server, if running, before replacing data file (command may fail)
    # Disable restarting the server through psi-check-services first

    ssh.exec_command('touch %s' % (psi_config.HOST_SERVER_STOPPED_LOCK_FILE,))
    remote_init_file_path = posixpath.join(psi_config.HOST_INIT_DIR, 'psiphonv')
    ssh.exec_command('%s stop' % (remote_init_file_path,))

    # Copy data file
    # We upload a compartmentalized version of the master file
    # containing only the propagation channel IDs and confidential server
    # information required by each host.

    file = tempfile.NamedTemporaryFile(delete=False)
    try:
        file.write(host_data.encode())
        file.close()
        ssh.exec_command('mkdir -p %s' % (
                posixpath.split(psi_config.DATA_FILE_NAME)[0],))
        ssh.put_file(file.name, psi_config.DATA_FILE_NAME)
    finally:
        try:
            os.remove(file.name)
        except:
            pass

    # Restart server after data file updated

    ssh.exec_command('%s restart' % (remote_init_file_path,))

    # Allow psi-check-services to restart the server now that data has been successfully copied
    # and the server is running again

    ssh.exec_command('rm %s' % (psi_config.HOST_SERVER_STOPPED_LOCK_FILE,))


def deploy_TCS_data(ssh, host, host_data, TCS_traffic_rules_set, TCS_OSL_config, TCS_tactics_config_template, TCS_blocklist_csv):

    # Fetch all remote checksums in a single round-trip,
    # then skip any uploads whose content is unchanged.
    remote_checksums = get_remote_md5sums(ssh, [
        TCS_PSINET_FILE_NAME,
        TCS_TRAFFIC_RULES_FILE_NAME,
        TCS_OSL_CONFIG_FILE_NAME,
        TCS_TACTICS_CONFIG_FILE_NAME,
        TCS_BLOCKLIST_CSV_FILE_NAME])

    # Upload psinet file
    # We upload a compartmentalized version of the master file

    put_file_with_content(ssh, host_data, TCS_PSINET_FILE_NAME,
            skip_if_unchanged=True, remote_checksum=remote_checksums.get(TCS_PSINET_FILE_NAME))

    # Upload auxillary config files

    put_file_with_content(ssh, TCS_traffic_rules_set, TCS_TRAFFIC_RULES_FILE_NAME,
            skip_if_unchanged=True, remote_checksum=remote_checksums.get(TCS_TRAFFIC_RULES_FILE_NAME))

    put_file_with_content(ssh, TCS_OSL_config, TCS_OSL_CONFIG_FILE_NAME,
            skip_if_unchanged=True, remote_checksum=remote_checksums.get(TCS_OSL_CONFIG_FILE_NAME))

    put_file_with_content(ssh, TCS_tactics_config_template, TCS_TACTICS_CONFIG_FILE_NAME,
            skip_if_unchanged=True, remote_checksum=remote_checksums.get(TCS_TACTICS_CONFIG_FILE_NAME))

    put_file_with_content(ssh, TCS_blocklist_csv, TCS_BLOCKLIST_CSV_FILE_NAME,
            skip_if_unchanged=True, remote_checksum=remote_checksums.get(TCS_BLOCKLIST_CSV_FILE_NAME))

    ssh.exec_command(TCS_PSIPHOND_HOT_RELOAD_SIGNAL_COMMAND)

    # Enable and start psiphond service. It's disabled in the base image.
    # This is a one-time operation and otherwise has no effect on
    # subsequent invocations. Enable and start is done here and not
    # deploy_TCS_implementation since psiphond expects the psinet
    # and traffic rules to exist when it starts up.

    ssh.exec_command(TCS_PSIPHOND_START_COMMAND)


# Sentinel distinguishing "no precomputed remote checksum supplied" (fall back
# to a per-file md5sum) from "checksum known to be absent" (remote file missing
# -> must upload).
_REMOTE_CHECKSUM_UNKNOWN = object()


def get_remote_md5sums(ssh, destination_paths):

    # Compute md5 checksums for several remote files in a single round-trip, to
    # avoid a per-file exec when deploying to a large number of hosts. Returns
    # {path: md5hex} for files that exist and are readable; missing/unreadable
    # files are simply absent from the map (md5sum writes those errors to
    # stderr, which exec_command discards). Callers treat an absent path as
    # "unknown" and upload as normal. Assumes 'md5sum' is available on the host.
    if not destination_paths:
        return {}

    quoted_paths = ' '.join(shlex.quote(path) for path in destination_paths)
    output = ssh.exec_command('md5sum %s 2>/dev/null' % (quoted_paths,), muted=True)

    checksums = {}
    for line in output.splitlines():
        fields = line.split(None, 1)
        if len(fields) != 2:
            continue
        checksum, path = fields[0], fields[1]
        # md5sum separates the checksum from the filename with a space plus a
        # mode indicator (' ' text, '*' binary); strip a leading binary marker.
        if path.startswith('*'):
            path = path[1:]
        checksums[path] = checksum
    return checksums


def put_file_with_content(ssh, content, destination_path, skip_if_unchanged=False, remote_checksum=_REMOTE_CHECKSUM_UNKNOWN):

    # TODO-TCS: more robust to write to remote temp file and
    # rename only after successfully uploaded?

    # Optionally skip the upload when the remote file already has identical
    # content, to save transfer time/bandwidth when deploying unchanged data
    # to a large number of hosts. Assumes 'md5sum' is available on the host.
    # The remote checksum may be supplied by the caller (e.g. batched via
    # get_remote_md5sums); otherwise it is fetched here for this one file. A
    # missing/unreadable remote file yields no checksum, so we upload as normal.
    if skip_if_unchanged:
        local_checksum = hashlib.md5(content.encode()).hexdigest()
        if remote_checksum is _REMOTE_CHECKSUM_UNKNOWN:
            remote_fields = ssh.exec_command(
                'md5sum %s 2>/dev/null' % (shlex.quote(destination_path),), muted=True).split()
            remote_checksum = remote_fields[0] if remote_fields else None
        if remote_checksum is not None and remote_checksum == local_checksum:
            return

    file = tempfile.NamedTemporaryFile(delete=False)
    try:
        file.write(content.encode())
        file.close()
        ssh.put_file(file.name, destination_path)
    finally:
        try:
            os.remove(file.name)
        except:
            pass


def deploy_data_to_hosts(hosts, data_generator, TCS_traffic_rules_set, TCS_OSL_config, TCS_tactics_config_template, TCS_blocklist_csv):

    # TCS data is not unique per host, so only generate it once
    TCS_data = None
    TCS_hosts = [host for host in hosts if host.is_TCS]
    if TCS_hosts:
        TCS_data = data_generator(TCS_hosts[0].id, True)

    @retry_decorator_returning_exception
    def do_deploy_data(host_and_data_generator):
        host = host_and_data_generator[0]
        host_data = TCS_data if host.is_TCS and TCS_data else host_and_data_generator[1](host.id, host.is_TCS)
        try:
            deploy_data(host, host_data, TCS_traffic_rules_set, TCS_OSL_config, TCS_tactics_config_template, TCS_blocklist_csv)
        except Exception as e:
            sys.stderr.write('Error deploying data to host %s: %s\n' % (host.id, str(e)))
            raise

    run_in_parallel(100, do_deploy_data, [(host, data_generator) for host in hosts])


def deploy_build(host, build_filename):

    if host.is_TCS:
        # This is obsolete
        return

    print('deploy %s build to host %s...' % (build_filename, host.id,))

    ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)

    ssh.exec_command('mkdir -p %s' % (psi_config.UPGRADE_DOWNLOAD_PATH,))

    ssh.put_file(
        build_filename,
        posixpath.join(psi_config.UPGRADE_DOWNLOAD_PATH,
                       os.path.split(build_filename)[1]))

    ssh.close()


def deploy_build_to_hosts(hosts, build_filename):

    @retry_decorator_returning_exception
    def do_deploy_build(host):
        try:
            deploy_build(host, build_filename)
        except:
            print('Error deploying build to host %s' % (host.id,))
            raise

    run_in_parallel(10, do_deploy_build, hosts)


def restart_psiphond_service_on_hosts(hosts):

  @retry_decorator_returning_exception
  def do_service_restart(host):
    sleep(30)

    if not host.is_TCS:
      return

    try:
      print("restarting 'psiphond.service' on host: %s" % host.id)

      ssh = psi_ssh.SSH(
                      host.ip_address, host.ssh_port,
                      host.ssh_username, host.ssh_password,
                      host.ssh_host_key)
      ssh.exec_command("systemctl restart psiphond.service")

    except Exception as e:
      print("Error restarting 'psiphond.service' on host %s: %r" % (host.id, e))
      raise
    host.log("restarted psiphond.service")

  run_in_parallel(
      min(len(hosts)/10, 30) if len(hosts) > 10 else 1,
      do_service_restart,
      hosts)


def deploy_routes(host):

    if host.is_TCS:
        # This is obsolete
        return

    print('deploy routes to host %s...' % (host.id,))

    ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)
    ssh.exec_command('mkdir -p %s' % (psi_config.ROUTES_PATH,))

    target_filename = posixpath.join(
                            psi_config.ROUTES_PATH,
                            os.path.split(psi_routes.GEO_ROUTES_ARCHIVE_PATH)[1])

    ssh.put_file(psi_routes.GEO_ROUTES_ARCHIVE_PATH, target_filename)
    ssh.exec_command('tar xz -C %s -f %s' % (psi_config.ROUTES_PATH, target_filename))
    ssh.close()

    host.log('deploy routes')


def deploy_routes_to_hosts(hosts):

    @retry_decorator_returning_exception
    def do_deploy_routes(host):
        try:
            deploy_routes(host)
        except:
            print('Error deploying routes to host %s' % (host.id,))
            raise

    run_in_parallel(10, do_deploy_routes, hosts)


def deploy_geoip_database_autoupdates(host):

    geo_ip_config_file = 'GeoIP.conf'
    if os.path.isfile(geo_ip_config_file):

        print('deploy geoip database autoupdates to host %s...' % (host.id))

        ssh = psi_ssh.SSH(
                host.ip_address, host.ssh_port,
                host.ssh_username, host.ssh_password,
                host.ssh_host_key)

        ssh.put_file(os.path.join(os.path.abspath('.'), geo_ip_config_file),
                     posixpath.join('/usr/local/etc/', geo_ip_config_file))

        # Set up weekly updates
        cron_filename = '/etc/cron.weekly/update-geoip-db'

        cron_file_contents = None

        geoipupdate_filename = '/usr/local/bin/geoipupdate'

        # For TCS, use hot reload and don't restart service
        if host.is_TCS:

            cron_file_contents = textwrap.dedent('''#!/bin/sh

                sleep $((RANDOM %% 10000))
                %s
                %s''' % (geoipupdate_filename, TCS_PSIPHOND_HOT_RELOAD_SIGNAL_COMMAND,))

        else:

            cron_file_contents = textwrap.dedent('''#!/bin/sh

                    %s
                    %s restart''' % (geoipupdate_filename, posixpath.join(psi_config.HOST_INIT_DIR, 'psiphonv'),))

        ssh.exec_command('echo "%s" > %s' % (cron_file_contents, cron_filename))
        ssh.exec_command('chmod +x %s' % (cron_filename,))

        # Run the first update in the background
        ssh.exec_command(geoipupdate_filename + ' > /dev/null 2<&1 &')
        ssh.close()

        host.log('deploy geoip autoupdates')


def deploy_geoip_database_autoupdates_to_hosts(hosts):

    @retry_decorator_returning_exception
    def do_deploy_geoip_database_autoupdates(host):
        try:
            deploy_geoip_database_autoupdates(host)
        except:
            print('Error deploying geoip database autoupdates to host %s' % (host.id,))
            raise

    run_in_parallel(10, do_deploy_geoip_database_autoupdates, hosts)
