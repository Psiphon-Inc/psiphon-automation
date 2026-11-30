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

import re
import sys
import os
import io
import datetime
import pprint
import json
import textwrap
import binascii
import base64
import jsonpickle
import tempfile
import random
import optparse
import operator
import pickle
import gzip
import zlib
import copy
import subprocess
import traceback
import shutil
import csv
import hmac
import hashlib
import ipaddress
import time
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from pkg_resources import parse_version
from multiprocessing.pool import ThreadPool
from collections import defaultdict
from builtins import input

import psi_utils
import psi_ops_cms
import psi_ops_discovery
import psi_ops_mtls_tools

# Import library based on version
try:
    if sys.version_info < (3, 0):
        import urlparse
    else:
        import urllib.parse as urlparse
except ImportError as error:
    print(error)

# Import future library for Python 2/3 compatible codebase
try:
    if sys.version_info >= (3, 0):
        from builtins import dict, bytes, str

        def cmp(a, b):
            return (a > b) - (a < b)

except ImportError as error:
    print(error)

# Modules available only on the automation server

try:
    from collections import Counter
except ImportError as error:
    print(error)

try:
    from PIL import Image
except ImportError as error:
    print(error)

try:
    import website_generator
except ImportError as error:
    print(error)

try:
    import psi_ops_crypto_tools
except ImportError as error:
    print(error)

try:
    import psi_ssh
except ImportError as error:
    print(error)

try:
    import psi_linode_api4 as psi_linode
except ImportError as error:
    print(error)

try:
    import psi_digitalocean_apiv2 as psi_digitalocean
except ImportError as error:
    print(error)

try:
    import psi_vpsnet
except ImportError as error:
    print(error)

try:
    import psi_scaleway
except ImportError as error:
    print(error)

try:
    import psi_oci
except ImportError as error:
    print(error)

try:
    import psi_vultr
except ImportError as error:
    print(error)

try:
    import psi_hetzner
except ImportError as error:
    print(error)

try:
    import psi_lightsail
except ImportError as error:
    print(error)

try:
    pass
    # Remove elastichost library
    #import psi_elastichosts
except ImportError as error:
    print(error)

try:
    import psi_templates
except ImportError as error:
    print(error)

try:
    import psi_ops_s3
except ImportError as error:
    print(error)
except TypeError as te:
    print(te)

try:
    import psi_ops_install
except ImportError as error:
    print(error)

try:
    import psi_ops_deploy
except ImportError as error:
    print(error)

try:
    import psi_ops_build_windows
except ImportError as error:
    print(error)

try:
    import psi_ops_build_android
except ImportError as error:
    print(error)

try:
    import psi_ops_test_windows
except ImportError as error:
    print(error)

try:
    import psi_ops_test_tunnel_core
except ImportError as error:
    print(error)

try:
    import psi_ops_twitter
except ImportError as error:
    print(error)

try:
    import psi_routes
except ImportError as error:
    print(error)

try:
    import psi_ops_additional_parameters
except ImportError as error:
    print(error)

plugins = []
try:
    sys.path.insert(0, os.path.abspath('../../Plugins'))
    import psi_ops_plugins
    for (path, plugin) in psi_ops_plugins.PLUGINS:
        sys.path.insert(0, path)
        plugins.append(__import__(plugin))
except ImportError as error:
    print(error)


import local_repos_config
WEBSITE_PREBUILT_DIR = local_repos_config.WEBSITE_PREBUILT_ROOT


EMAIL_RESPONDER_CONFIG_BUCKET_KEY = 'EmailResponder/conf.json'


# NOTE: update compartmentalize() functions when adding fields

PropagationChannel = psi_utils.recordtype(
    'PropagationChannel',
    'id, name, propagation_mechanism_types, propagator_managed_upgrades, ' +
    'new_osl_discovery_servers_count, new_discovery_servers_count, new_propagation_servers_count, ' +
    'max_osl_discovery_server_age_in_days, max_discovery_server_age_in_days, max_propagation_server_age_in_days',
    default=None)

PropagationMechanism = psi_utils.recordtype(
    'PropagationMechanism',
    'type')

TwitterPropagationAccount = psi_utils.recordtype(
    'TwitterPropagationAccount',
    'name, consumer_key, consumer_secret, access_token_key, access_token_secret')

EmailPropagationAccount = psi_utils.recordtype(
    'EmailPropagationAccount',
    'email_address')

# website_banner and website_banner_link are separately optional (although it
# makes no sense to have the latter without the former).
# NOTE: page_view_regexes and https_request_regexes are obsolete
Sponsor = psi_utils.recordtype(
    'Sponsor',
    'id, name, banner, website_banner, website_banner_link, home_pages, mobile_home_pages, ' +
    'alert_action_urls, campaigns, page_view_regexes, https_request_regexes, ' +
    'use_data_from_sponsor_id',
    default=None)

SponsorHomePage = psi_utils.recordtype(
    'SponsorHomePage',
    'region, url')

# Note that `s3_bucket_name` has two different meanings/uses: Originally, each
# `SponsorCampaign` had its own S3 bucket, so `s3_bucket_name` really was the
# bucket name. But we hit the bucket limit, so we started storing the
# `SponsorCampaign` websites in a single bucket, with different key prefixes
# (like folders). So now `s3_bucket_name` is the bucket name and key prefix for
# the `SponsorCampaign`'s website.
SponsorCampaign = psi_utils.recordtype(
    'SponsorCampaign',
    'propagation_channel_id, propagation_mechanism_type, account, ' +
    's3_bucket_name, alternate_s3_bucket_name, languages, platforms, custom_download_site')

SponsorRegex = psi_utils.recordtype(
    'SponsorRegex',
    'regex, replace')

Host = psi_utils.recordtype(
    'Host',
    'id, is_TCS, TCS_type, provider, provider_id, ip_address, ssh_port, ssh_username, ssh_password, ssh_host_key, ' +
    'stats_ssh_username, stats_ssh_password, ' +
    'datacenter_name, region, ' +
    'ipmi_ip_address, ipmi_username, ipmi_password, ipmi_vpn_profile_location, ' +
    'server_entry_provider_id, fronting_provider_id, passthrough_address, passthrough_version, ' +
    'enable_gquic, limit_quic_versions, ' +
    'meek_server_port, meek_server_obfuscated_key, meek_server_fronting_domain, ' +
    'meek_server_fronting_host, alternate_meek_server_fronting_hosts, ' +
    'meek_cookie_encryption_public_key, meek_cookie_encryption_private_key, ' +
    'tactics_request_public_key, tactics_request_private_key, tactics_request_obfuscated_key, ' +
    'inproxy_broker_session_private_key, inproxy_broker_public_key, inproxy_broker_obfuscation_root_secret, ' +
    'inproxy_server_session_private_key, inproxy_server_public_key, inproxy_server_obfuscation_root_secret, ' +
    'is_inproxy, inproxy_proxy_session_private_key, inproxy_proxy_public_key, ' +
    'run_packet_manipulator, mtls_client_key, mtls_client_cert, ' +
    'light_certificate, light_private_key, light_root_obfuscation_secret, light_passthrough_address',
    default=None)

Server = psi_utils.recordtype(
    'Server',
    'id, host_id, ip_address, egress_ip_address, internal_ip_address, ' +
    'propagation_channel_id, is_embedded, is_permanent, discovery_date_range, capabilities, ' +
    'web_server_port, web_server_secret, web_server_certificate, web_server_private_key, ' +
    'ssh_port, ssh_username, ssh_password, ssh_host_key, TCS_ssh_private_key, ' +
    'ssh_obfuscated_port, ssh_obfuscated_quic_port, ssh_obfuscated_tls_port, ' +
    'ssh_obfuscated_shadowsocks_port, ssh_obfuscated_tapdance_port, ssh_obfuscated_conjure_port, ' +
    'ssh_inproxy_webrtc_port, ssh_obfuscated_inproxy_webrtc_port, ssh_obfuscated_quic_inproxy_webrtc_port, ' +
    'ssh_obfuscated_key, shadowsocks_key, alternate_ssh_obfuscated_ports, osl_ids, osl_discovery_date_range, ' +
    'configuration_version, light_tls_ssh_port, light_quic_ssh_port',
    default=None)

# Server.configuration_version is emitted as the configuration version field in
# server entries. This version field is used by clients when importing server
# entries, to determine when to replace existing entries. For certain server
# entry sources, any existing entry will be replaced only when its version is
# lower than this version field.
#
# All servers start at INITIAL_SERVER_CONFIGURATION_VERSION. When new capabilities
# or configuration is set for an existing, deployed server, increment its
# Server.configuration_version to ensure clients update their server entries.
INITIAL_SERVER_CONFIGURATION_VERSION = 0


def ServerCapabilities():
    capabilities = {}
    for capability in ('handshake', 'VPN', 'SSH', 'OSSH'):
        capabilities[capability] = True
    # These are disabled by default
    for capability in ('ssh-api-requests', 'FRONTED-MEEK', 'UNFRONTED-MEEK', 'UNFRONTED-MEEK-SESSION-TICKET', 'TLS', 'FRONTED-MEEK-TACTICS', 'QUIC', 'SHADOWSOCKS', 'TAPDANCE', 'CONJURE', 'FRONTED-MEEK-QUIC', 'FRONTED-MEEK-BROKER', 'INPROXY-WEBRTC-SSH', 'INPROXY-WEBRTC-OSSH', 'INPROXY-WEBRTC-QUIC-OSSH', 'INPROXY-WEBRTC-FRONTED-MEEK-OSSH') + psi_ops_deploy.LIGHT_TUNNEL_PROTOCOLS:
        capabilities[capability] = False
    return capabilities


def copy_server_capabilities(caps):
    capabilities = {}
    for capability in ('handshake', 'ssh-api-requests', 'VPN', 'SSH', 'OSSH', 'FRONTED-MEEK', 'UNFRONTED-MEEK', 'UNFRONTED-MEEK-SESSION-TICKET', 'TLS', 'FRONTED-MEEK-TACTICS', 'QUIC', 'SHADOWSOCKS', 'TAPDANCE', 'CONJURE', 'FRONTED-MEEK-QUIC', 'FRONTED-MEEK-BROKER', 'INPROXY-WEBRTC-SSH', 'INPROXY-WEBRTC-OSSH', 'INPROXY-WEBRTC-QUIC-OSSH', 'INPROXY-WEBRTC-FRONTED-MEEK-OSSH') + psi_ops_deploy.LIGHT_TUNNEL_PROTOCOLS:
        capabilities[capability] = caps[capability]
    return capabilities


# Light tunnel dial authorizations. Must match SignTunnelDialAuthorization in
# psiphon-tunnel-core psiphon/common/light/tunnel.go.

LIGHT_TUNNEL_DIAL_AUTHORIZATION_VERSION = 1
LIGHT_TUNNEL_DIAL_AUTHORIZATION_SIGNATURE_DOMAIN = b'Psiphon-Light-Tunnel-Dial-Authorization-v1\x00'
LIGHT_TUNNEL_DIAL_AUTHORIZATION_MAX_SIZE = 1024
LIGHT_ROOT_OBFUSCATION_SECRET_SIZE = 32


def _cbor_head(major_type, value):
    if value < 24:
        return bytes([(major_type << 5) | value])
    if value < 0x100:
        return bytes([(major_type << 5) | 24, value])
    if value < 0x10000:
        return bytes([(major_type << 5) | 25]) + value.to_bytes(2, 'big')
    if value < 0x100000000:
        return bytes([(major_type << 5) | 26]) + value.to_bytes(4, 'big')
    return bytes([(major_type << 5) | 27]) + value.to_bytes(8, 'big')


def _cbor_encode_int_keyed_map(fields):
    # Canonical CBOR for a Go "keyasint,omitempty" struct: zero values are
    # omitted and keys are in numeric order.
    items = [(key, value) for key, value in sorted(fields.items()) if value]
    encoded = _cbor_head(5, len(items))
    for key, value in items:
        assert(0 <= key < 24)
        encoded += _cbor_head(0, key)
        if isinstance(value, int):
            assert(value >= 0)
            encoded += _cbor_head(0, value)
        else:
            value = bytes(value)
            encoded += _cbor_head(2, len(value)) + value
    return encoded


def sign_light_dial_authorization(base64_private_key, ip_address, verify_pin, root_obfuscation_secret, tls_port, quic_port):
    assert(len(ip_address) in (4, 16))
    assert(len(verify_pin) == 32)
    assert(len(root_obfuscation_secret) == LIGHT_ROOT_OBFUSCATION_SECRET_SIZE)
    assert(tls_port or quic_port)
    assert(0 <= tls_port <= 65535 and 0 <= quic_port <= 65535)
    private_key = base64.b64decode(base64_private_key)
    assert(len(private_key) == 64)
    payload = _cbor_encode_int_keyed_map({
        1: LIGHT_TUNNEL_DIAL_AUTHORIZATION_VERSION,
        2: ip_address,
        3: verify_pin,
        4: root_obfuscation_secret,
        5: tls_port,
        6: quic_port})
    signature = ed25519.Ed25519PrivateKey.from_private_bytes(private_key[:32]).sign(
        LIGHT_TUNNEL_DIAL_AUTHORIZATION_SIGNATURE_DOMAIN + payload)
    encoded = _cbor_encode_int_keyed_map({1: signature, 2: payload})
    assert(len(encoded) <= LIGHT_TUNNEL_DIAL_AUTHORIZATION_MAX_SIZE)
    return encoded


ClientVersion = psi_utils.recordtype(
    'ClientVersion',
    'version, description')

AwsAccount = psi_utils.recordtype(
    'AwsAccount',
    'access_id, secret_key',
    default=None)
  
providers = ['linode', 'digitalocean', 'vpsnet', 'scaleway', 'oci', 'vultr', 'hetzner', 'lightsail']

ProviderRank = psi_utils.recordtype(
    'ProviderRank',
    'provider, rank, propagation_channel_id',
    default=None)
ProviderRank.provider_values = tuple(providers)

LinodeAccount = psi_utils.recordtype(
    'LinodeAccount',
    'api_key, base_id, base_ip_address, base_ssh_port, ' +
    'base_root_password, base_stats_username, base_host_public_key, ' +
    'base_known_hosts_entry, base_rsa_private_key, base_rsa_public_key, ' +
    'base_tarball_path, tcs_base_root_password, tcs_base_host_public_key, api_token',
    default=None)

DigitalOceanAccount = psi_utils.recordtype(
    'DigitalOceanAccount',
    'client_id, api_key, base_id, base_size_id, base_region_id, ' +
    'base_ssh_port, base_stats_username, base_host_public_key, ' +
    'base_rsa_private_key, ssh_key_template_id, ' +
    'oauth_token, base_size_slug',
    default=None)

VPSNetAccount = psi_utils.recordtype(
    'VPSNetAccount',
    'account_id, api_key, api_base_url, base_ssh_port, ' +
    'base_root_password, base_stats_username, ' +
    'base_ssh_private_key, base_ssh_key_id, base_host_public_key, ' +
    'base_cloud_id, base_system_template, base_ssd_plan',
    default=None)

VPS247Account = psi_utils.recordtype(
    'VPS247Account',
    'account_id, api_key, api_base_url, base_ssh_port, ' +
    'base_root_password, base_stats_username, base_rsa_private_key, ' +
    'base_region_id, base_package_id',
    default=None)

ScalewayAccount = psi_utils.recordtype(
    'ScalewayAccount',
    'api_token, regions, base_ssh_port, ' +
    'organization_id, project_id, ' +
    'base_rsa_private_key',
    default=None)

RamnodeAccount = psi_utils.recordtype(
    'RamnodeAccount',
    'available_regions, project_id, api_username, ' +
    'api_password, api_default, tcs_base_root_password, ' +
    'tcs_base_host_public_key, base_ssh_port',
    default=None)

OracleAccount = psi_utils.recordtype(
    'OracleAccount',
    'oci_user, oci_user_ssh_key, oci_user_ssh_key_fingerprint, ' +
    'oci_tenancy_id, oci_compartment_id, ' +
    'regions, oci_bucket_image_url, ' +
    'base_image_root_password, base_image_ssh_port, ' +
    'base_image_ssh_public_keys, base_image_rsa_private_key',
    default=None)
    
VultrAccount = psi_utils.recordtype(
    'VultrAccount',
    'api_key, base_image_ssh_port, ' +
    'base_image_root_password, base_image_ssh_private_key, ' +
    'base_image_ssh_public_key, base_image_ssh_key_id',
    default=None)

HetznerAccount = psi_utils.recordtype(
    'HetznerAccount',
    'api_token, regions, datacenters, ' +
    'base_image_ssh_port, default_base_image_id, ' +
    'dafault_base_image_ssh_key_name, default_base_image_ssh_private_key',
    default=None)

LightsailAccount = psi_utils.recordtype(
    'LightsailAccount',
    'aws_access_key_id, aws_secret_access_key, ' +
    'base_rsa_private_key, base_ssh_root_password, ' +
    'base_ssh_port, regions, key_pair_name',
    default=None)

ElasticHostsAccount = psi_utils.recordtype(
    'ElasticHostsAccount',
    'zone, uuid, api_key, base_drive_id, cpu, mem, base_host_public_key, ' +
    'root_username, base_root_password, base_ssh_port, stats_username, rank',
    default=None)
ElasticHostsAccount.zone_values = ('ELASTICHOSTS_US1',  # sat-p
                                   'ELASTICHOSTS_UK1',  # lon-p
                                   'ELASTICHOSTS_UK2')  # lon-b

StatsServerAccount = psi_utils.recordtype(
    'StatsServerAccount',
    'ip_address, ssh_port, ssh_username, ssh_password, ssh_host_key',
    default=None)

SpeedTestURL = psi_utils.recordtype(
    'SpeedTestURL',
    'server_address, server_port, request_path')

RemoteServerSigningKeyPair = psi_utils.recordtype(
    'RemoteServerSigningKeyPair',
    'pem_key_pair')

# The RemoteServerSigningKeyPair record is stored in the secure management
# database, so we don't require a secret key pair wrapping password
REMOTE_SERVER_SIGNING_KEY_PAIR_PASSWORD = 'none'

FeedbackEncryptionKeyPair = psi_utils.recordtype(
    'FeedbackEncryptionKeyPair',
    'pem_key_pair, password')

FeedbackUploadInfo = psi_utils.recordtype(
    'FeedbackUploadInfo',
    'upload_server, upload_path, upload_server_headers')

UpgradePackageSigningKeyPair = psi_utils.recordtype(
    'UpgradePackageSigningKeyPair',
    'pem_key_pair')

# The UpgradePackageSigningKeyPair record is stored in the secure management
# database, so we don't require a secret key pair wrapping password
UPGRADE_PACKAGE_SIGNING_KEY_PAIR_PASSWORD = 'none'

RoutesSigningKeyPair = psi_utils.recordtype(
    'RoutesSigningKeyPair',
    'pem_key_pair, password')

MtlsCaKeyPair = psi_utils.recordtype(
    'MtlsCaKeyPair',
    'key, cert')


CLIENT_PLATFORM_WINDOWS = 'Windows'
CLIENT_PLATFORM_ANDROID = 'Android'
CLIENT_PLATFORM_IOS = 'iOS'

class PsiphonNetwork(psi_ops_cms.PersistentObject):

    def __init__(self, initialize_plugins=True):
        super(PsiphonNetwork, self).__init__()
        # TODO: what is this __version for?
        self.__version = '1.0'
        self.__sponsors = {}
        self.__propagation_mechanisms = {
            'twitter': PropagationMechanism('twitter'),
            'email-autoresponder': PropagationMechanism('email-autoresponder'),
            'static-download': PropagationMechanism('static-download')
        }
        self.__propagation_channels = {}
        self.__hosts = {}
        self.__deleted_hosts = []
        self.__servers = {}
        self.__deleted_servers = {}
        self.__paused_hosts = {}
        self.__paused_servers = {}
        self.__hosts_to_remove_from_providers = set()
        self.__client_versions = {
            CLIENT_PLATFORM_WINDOWS: [],
            CLIENT_PLATFORM_ANDROID: []
        }
        self.__stats_server_account = StatsServerAccount()
        self.__aws_account = AwsAccount()
        self.__provider_ranks = []
        self.__linode_account = LinodeAccount()
        self.__digitalocean_account = DigitalOceanAccount()
        self.__vpsnet_account = VPSNetAccount()
        self.__vps247_account = VPS247Account()
        self.__scaleway_account = ScalewayAccount()
        self.__ramnode_account = RamnodeAccount()
        self.__oci_account = OracleAccount()
        self.__vultr_account = VultrAccount()
        self.__hetzner_account = HetznerAccount()
        self.__elastichosts_accounts = []
        self.__deploy_implementation_required_for_hosts = set()
        self.__deploy_data_required_for_all = False
        self.__deploy_builds_required_for_campaigns = {
            CLIENT_PLATFORM_WINDOWS: set(),
            CLIENT_PLATFORM_ANDROID: set()
        }
        self.__deploy_stats_config_required = False
        self.__deploy_email_config_required = False
        self.__speed_test_urls = []
        self.__remote_server_list_signing_key_pair = None
        self.__feedback_encryption_key_pair = None
        self.__feedback_upload_info = None
        self.__alternate_feedback_upload_urls = set()
        self.__upgrade_package_signing_key_pair = None
        self.__default_email_autoresponder_account = None
        self.__deploy_website_required_for_sponsors = set()
        self.__deploy_pave_osls_required_for_propagation_channels = set()
        self.__automation_bucket = None
        self.__discovery_strategy_value_hmac_key = binascii.b2a_hex(os.urandom(32))
        self.__android_home_tab_url_exclusions = set()
        self.__alternate_meek_fronting_addresses = defaultdict(set)
        self.__alternate_meek_fronting_addresses_regex = defaultdict(str)
        self.__meek_fronting_disable_SNI = defaultdict(bool)
        self.__routes_signing_key_pair = None
        self.__routes_signing_public_key = None
        self.__TCS_traffic_rules_set = None
        self.__TCS_OSL_config = None
        self.__TCS_tactics_config_template = None
        self.__TCS_psiphond_config_values = None
        self.__TCS_blocklist_csv = None
        self.__default_sponsor_id = None
        self.__alternate_s3_bucket_domains = set()
        self.__global_https_request_regexes = []
        self.__default_alert_action_urls = {}
        self.__s3_download_fronting_specs = []
        self.__s3_upload_fronting_specs = []

        # Generate a server entry signing key pair using
        # https://github.com/Psiphon-Labs/psiphon-tunnel-core/tree/master/psiphon/common/protocol/signer
        # and store as a tuple (<public-key>, <private-key>)
        self.__server_entry_signing_key_pair = None

        # Generate mtls ca using psi_ops_mtls_tools
        # and store as an MtlsCaKeyPair
        self.__mtls_ca_key_pair = None
        self.__dsl_server_ca_cert = None

        # (<base64 public key>, <base64 private key>) for signing Light dial
        # authorizations. Light proxies are configured with the public key.
        self.__light_dial_authorization_signing_key_pair = None

        self.__exchange_obfuscation_key = base64.b64encode(os.urandom(32)).decode()

        self.__ssh_ip_address_whitelist = []
        self.__TCS_iptables_output_rules = []

        self.__server_entry_provider_id_aliases = {}

        self.__fronting_provider_id_aliases = {}

        self.__passthrough_addresses = []

        self.__standard_ossh_ports = set()

        if initialize_plugins:
            self.initialize_plugins()

    class_version = '0.86'

    def upgrade(self):
        if cmp(parse_version(self.version), parse_version('0.1')) < 0:
            self.__provider_ranks = []
            self.__elastichosts_accounts = []
            self.version = '0.1'
        if cmp(parse_version(self.version), parse_version('0.2')) < 0:
            for server in self.__servers.values():
                server.ssh_obfuscated_port = None
                server.ssh_obfuscated_key = None
            self.version = '0.2'
        if cmp(parse_version(self.version), parse_version('0.3')) < 0:
            for host in self.__hosts.values():
                host.provider = None
            self.version = '0.3'
        if cmp(parse_version(self.version), parse_version('0.4')) < 0:
            for sponsor in self.__sponsors.values():
                sponsor.page_view_regexes = []
                sponsor.https_request_regexes = []
            self.version = '0.4'
        if cmp(parse_version(self.version), parse_version('0.5')) < 0:
            self.__speed_test_urls = []
            self.version = '0.5'
        if cmp(parse_version(self.version), parse_version('0.6')) < 0:
            for propagation_channel in self.__propagation_channels.values():
                propagation_channel.new_discovery_servers_count = 0
                propagation_channel.new_propagation_servers_count = 0
                propagation_channel.max_discovery_server_age_in_days = 0
                propagation_channel.max_propagation_server_age_in_days = 0
            self.version = '0.6'
        if cmp(parse_version(self.version), parse_version('0.7')) < 0:
            self.__remote_server_list_signing_key_pair = None
            self.version = '0.7'
        if cmp(parse_version(self.version), parse_version('0.8')) < 0:
            self.__client_versions = {
                CLIENT_PLATFORM_WINDOWS: self.__client_versions,
                CLIENT_PLATFORM_ANDROID: []
            }
            self.__deploy_builds_required_for_campaigns = {
                CLIENT_PLATFORM_WINDOWS: self.__deploy_builds_required_for_campaigns,
                CLIENT_PLATFORM_ANDROID: set()
            }
            self.version = '0.8'
        if cmp(parse_version(self.version), parse_version('0.9')) < 0:
            for host in self.__hosts.values():
                host.datacenter_name = ""
            self.__upgrade_host_datacenter_names()
            self.__deleted_hosts = []
            self.__deleted_servers = {}
            self.version = '0.9'
        if cmp(parse_version(self.version), parse_version('0.10')) < 0:
            for server in self.__servers.values():
                server.internal_ip_address = server.ip_address
                server.capabilities = ServerCapabilities()
            for server in self.__deleted_servers.values():
                server.internal_ip_address = server.ip_address
                server.capabilities = ServerCapabilities()
            self.version = '0.10'
        if cmp(parse_version(self.version), parse_version('0.11')) < 0:
            for server in self.__servers.values():
                server.capabilities['OSSH'] = server.capabilities['SSH+']
                server.capabilities.pop('SSH+')
            for server in self.__deleted_servers.values():
                server.capabilities['OSSH'] = server.capabilities['SSH+']
                server.capabilities.pop('SSH+')
            self.version = '0.11'
        if cmp(parse_version(self.version), parse_version('0.12')) < 0:
            self.__feedback_encryption_key_pair = None
            self.version = '0.12'
        if cmp(parse_version(self.version), parse_version('0.13')) < 0:
            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    campaign.languages = None
            self.version = '0.13'
        if cmp(parse_version(self.version), parse_version('0.14')) < 0:
            self.__feedback_upload_info = None
            self.version = '0.14'
        if cmp(parse_version(self.version), parse_version('0.15')) < 0:
            for server in self.__servers.values():
                server.is_permanent = False
            for server in self.__deleted_servers.values():
                server.is_permanent = False
            self.version = '0.15'
        if cmp(parse_version(self.version), parse_version('0.16')) < 0:
            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    campaign.custom_download_site = False
            self.version = '0.16'
        if cmp(parse_version(self.version), parse_version('0.17')) < 0:
            self.__upgrade_package_signing_key_pair = None
            self.version = '0.17'
        if cmp(parse_version(self.version), parse_version('0.18')) < 0:
            self.__default_email_autoresponder_account = None
            self.version = '0.18'
        if cmp(parse_version(self.version), parse_version('0.19')) < 0:
            self.__hosts_to_remove_from_providers = set()
            self.version = '0.19'
        if cmp(parse_version(self.version), parse_version('0.20')) < 0:
            for host in self.__hosts.values():
                host.region = ''
            for host in self.__deleted_hosts:
                host.region = ''
            self.version = '0.20'
        if cmp(parse_version(self.version), parse_version('0.21')) < 0:
            for propagation_channel in self.__propagation_channels.values():
                propagation_channel.propagator_managed_upgrades = False
            self.version = '0.21'
        if cmp(parse_version(self.version), parse_version('0.22')) < 0:
            self.__deploy_website_required_for_sponsors = set()
            for sponsor in self.__sponsors.values():
                sponsor.website_banner = None
                sponsor.website_banner_link = None
            self.version = '0.22'
        if cmp(parse_version(self.version), parse_version('0.23')) < 0:
            self.__automation_bucket = None
            self.version = '0.23'
        if cmp(parse_version(self.version), parse_version('0.24')) < 0:
            self.__digitalocean_account = DigitalOceanAccount()
            self.version = '0.24'
        if cmp(parse_version(self.version), parse_version('0.25')) < 0:
            for server in self.__servers.values():
                server.alternate_ssh_obfuscated_ports = []
            for server in self.__deleted_servers.values():
                server.alternate_ssh_obfuscated_ports = []
            self.version = '0.25'
        if cmp(parse_version(self.version), parse_version('0.26')) < 0:
            self.__discovery_strategy_value_hmac_key = binascii.b2a_hex(os.urandom(32))
            for host in self.__hosts.values():
                host.meek_server_port = None
                host.meek_server_obfuscated_key = None
                host.meek_server_fronting_domain = None
                host.meek_server_fronting_host = None
                host.meek_cookie_encryption_public_key = None
                host.meek_cookie_encryption_private_key = None
            for host in self.__deleted_hosts:
                host.meek_server_port = None
                host.meek_server_obfuscated_key = None
                host.meek_server_fronting_domain = None
                host.meek_server_fronting_host = None
                host.meek_cookie_encryption_public_key = None
                host.meek_cookie_encryption_private_key = None
            for host in self.__hosts_to_remove_from_providers:
                host.meek_server_port = None
                host.meek_server_obfuscated_key = None
                host.meek_server_fronting_domain = None
                host.meek_server_fronting_host = None
                host.meek_cookie_encryption_public_key = None
                host.meek_cookie_encryption_private_key = None
            for server in self.__servers.values():
                if server.capabilities:
                    server.capabilities['FRONTED-MEEK'] = False
                    server.capabilities['UNFRONTED-MEEK'] = False
            for server in self.__deleted_servers.values():
                if server.capabilities:
                    server.capabilities['FRONTED-MEEK'] = False
                    server.capabilities['UNFRONTED-MEEK'] = False
            self.version = '0.26'
        if cmp(parse_version(self.version), parse_version('0.27')) < 0:
            for sponsor in self.__sponsors.values():
                sponsor.mobile_home_pages = {}
            self.version = '0.27'
        if cmp(parse_version(self.version), parse_version('0.28')) < 0:
            self.__android_home_tab_url_exclusions = set()
            self.version = '0.28'
        if cmp(parse_version(self.version), parse_version('0.29')) < 0:
            self.__alternate_meek_fronting_addresses = defaultdict(set)
            self.version = '0.29'
        if cmp(parse_version(self.version), parse_version('0.30')) < 0:
            self.__routes_signing_key_pair = None
            self.version = '0.30'
        if cmp(parse_version(self.version), parse_version('0.31')) < 0:
            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    campaign.platforms = None
            self.version = '0.31'
        if cmp(parse_version(self.version), parse_version('0.32')) < 0:
            for sponsor in self.__sponsors.values():
                sponsor.use_data_from_sponsor_id = None
            self.version = '0.32'
        if cmp(parse_version(self.version), parse_version('0.33')) < 0:
            self.__alternate_meek_fronting_addresses_regex = defaultdict(str)
            self.version = '0.33'
        if cmp(parse_version(self.version), parse_version('0.34')) < 0:
            for sponsor in self.__sponsors.values():
                if sponsor.banner:
                    try:
                        pngdata = io.BytesIO()
                        Image.open(io.BytesIO(base64.b64decode(sponsor.banner))).save(pngdata, 'png')
                        sponsor.banner = base64.b64encode(pngdata.getvalue()).decode()
                    except Exception as e:
                        print('Corrupt banner image found for sponsor %s; unable to convert' % sponsor.id)
            self.version = '0.34'
        if cmp(parse_version(self.version), parse_version('0.35')) < 0:
            self.__meek_fronting_disable_SNI = defaultdict(bool)
            for host in self.__hosts.values():
                host.alternate_meek_server_fronting_hosts = None
            for host in self.__deleted_hosts:
                host.alternate_meek_server_fronting_hosts = None
            for host in self.__hosts_to_remove_from_providers:
                host.alternate_meek_server_fronting_hosts = None
            self.version = '0.35'
        if cmp(parse_version(self.version), parse_version('0.36')) < 0:
            self.__vpsnet_account = VPSNetAccount()
            self.version = '0.36'
        if cmp(parse_version(self.version), parse_version('0.37')) < 0:

            # This version adds TCS compatibility

            # No existing hosts use the TCS stack
            for host in self.__hosts.values():
                host.is_TCS = False
            for host in self.__deleted_hosts:
                host.is_TCS = False
            for host in self.__hosts_to_remove_from_providers:
                host.is_TCS = False

            # No existing servers have TCS keys
            for server in self.__servers.values():
                server.TCS_ssh_private_key = None
            for server in self.__deleted_servers.values():
                server.TCS_ssh_private_key = None

            # No existing servers have TCS capabilities
            for server in self.__servers.values():
                if server.capabilities:
                    server.capabilities['ssh-api-requests'] = False
            for server in self.__deleted_servers.values():
                if server.capabilities:
                    server.capabilities['ssh-api-requests'] = False

            # Stub in valid, empty defaults
            self.__linode_account.tcs_base_root_password = ''
            self.__linode_account.tcs_base_host_public_key = ''
            self.__TCS_traffic_rules_set = "{}"
            self.__TCS_psiphond_config_values = {}
            self.version = '0.37'
        if cmp(parse_version(self.version), parse_version('0.38')) < 0:
            self.__TCS_OSL_config = "{}"
            self.version = '0.38'
        if cmp(parse_version(self.version), parse_version('0.39')) < 0:
            self.__default_sponsor_id = None
            self.version = '0.39'
        if cmp(parse_version(self.version), parse_version('0.40')) < 0:
            for server in self.__servers.values():
                if server.capabilities:
                    server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] = False
            for server in self.__deleted_servers.values():
                if server.capabilities:
                    server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] = False
            self.version = '0.40'
        if cmp(parse_version(self.version), parse_version('0.41')) < 0:
            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    campaign.alternate_s3_bucket_name = None
            self.version = '0.41'
        if cmp(parse_version(self.version), parse_version('0.42')) < 0:
            self.__deploy_pave_osls_required_for_propagation_channels = set()
            self.version = '0.42'
        if cmp(parse_version(self.version), parse_version('0.43')) < 0:
            for server in self.__servers.values():
                server.osl_ids = None
                server.osl_discovery_date_range = None
            for server in self.__deleted_servers.values():
                server.osl_ids = None
                server.osl_discovery_date_range = None
            self.version = '0.43'
        if cmp(parse_version(self.version), parse_version('0.44')) < 0:
            # Existing TCS hosts use docker
            for host in self.__hosts.values():
                host.TCS_type = 'DOCKER' if host.is_TCS else None
            for host in self.__deleted_hosts:
                host.TCS_type = 'DOCKER' if host.is_TCS else None
            for host in self.__hosts_to_remove_from_providers:
                host.TCS_type = 'DOCKER' if host.is_TCS else None
            self.version = '0.44'
        if cmp(parse_version(self.version), parse_version('0.45')) < 0:
            self.__alternate_s3_bucket_domains = set()
            self.version = '0.45'
        if cmp(parse_version(self.version), parse_version('0.46')) < 0:
            self.__global_https_request_regexes = []
            self.version = '0.46'
        if cmp(parse_version(self.version), parse_version('0.47')) < 0:
            self.__vps247_account = VPS247Account()
            self.version = '0.47'
        if cmp(parse_version(self.version), parse_version('0.48')) < 0:
            for propagation_channel in self.__propagation_channels.values():
                propagation_channel.new_osl_discovery_servers_count = 0
                propagation_channel.max_osl_discovery_server_age_in_days = 0
            self.version = '0.48'
        if cmp(parse_version(self.version), parse_version('0.49')) < 0:
            # Note: this tactics config template is for illustration only
            self.__TCS_tactics_config_template = '''
            {
              "RequestPublicKey" : "%s",
              "RequestPrivateKey" : "%s",
              "RequestObfuscatedKey" : "%s",
              "DefaultTactics" : {
                "TTL" : "1s",
                "Probability" : 1.0,
                "Parameters" : {
                }
              }
            }
            '''
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.tactics_request_public_key = None
                host.tactics_request_private_key = None
                host.tactics_request_obfuscated_key = None
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['FRONTED-MEEK-TACTICS'] = False
                server.configuration_version = INITIAL_SERVER_CONFIGURATION_VERSION
            for server in self.__servers.values():
                if server.capabilities['FRONTED-MEEK']:
                    server.capabilities['FRONTED-MEEK-TACTICS'] = True
                    server.configuration_version = INITIAL_SERVER_CONFIGURATION_VERSION + 1
                    host = self.__hosts[server.host_id]
                    public_key, private_key = self.generate_nacl_keypair()
                    host.tactics_request_public_key = public_key
                    host.tactics_request_private_key = private_key
                    host.tactics_request_obfuscated_key = self.generate_obfuscated_key(base64_encode=True)
            self.version = '0.49'
        if cmp(parse_version(self.version), parse_version('0.50')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['QUIC'] = False
                server.ssh_obfuscated_quic_port = None
            self.version = '0.50'
        if cmp(parse_version(self.version), parse_version('0.51')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['TAPDANCE'] = False
                server.ssh_obfuscated_tapdance_port = None
            self.version = '0.51'
        if cmp(parse_version(self.version), parse_version('0.52')) < 0:
            self.__TCS_blocklist_csv = ""
            self.version = '0.52'
        if cmp(parse_version(self.version), parse_version('0.53')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['FRONTED-MEEK-QUIC'] = False
            self.version = '0.53'
        if cmp(parse_version(self.version), parse_version('0.54')) < 0:
            self.__server_entry_signing_key_pair = None
            self.__exchange_obfuscation_key = base64.b64encode(os.urandom(32)).decode()
            self.version = '0.54'
        if cmp(parse_version(self.version), parse_version('0.55')) < 0:
            self.__routes_signing_public_key = None
            self.version = '0.55'
        if cmp(parse_version(self.version), parse_version('0.56')) < 0:
            self.__linode_account.api_token = ''
            self.version = '0.56'
        if cmp(parse_version(self.version), parse_version('0.57')) < 0:
            self.__ssh_ip_address_whitelist = []
            self.version = '0.57'
        if cmp(parse_version(self.version), parse_version('0.58')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.fronting_provider_id = None
            self.__fronting_provider_id_aliases = {}
            self.version = '0.58'
        if cmp(parse_version(self.version), parse_version('0.59')) < 0:
            self.__TCS_iptables_output_rules = []
            self.version = '0.59'
        if cmp(parse_version(self.version), parse_version('0.60')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.passthrough_address = None
            self.__passthrough_addresses = []
            self.version = '0.60'
        if cmp(parse_version(self.version), parse_version('0.61')) < 0:
            self.__standard_ossh_ports = set()
            self.__standard_ossh_ports.add(443)
            self.version = '0.61'
        if cmp(parse_version(self.version), parse_version('0.62')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.run_packet_manipulator = None
            self.version = '0.62'
        if cmp(parse_version(self.version), parse_version('0.63')) < 0:
            self.__alternate_feedback_upload_urls = set()
            self.version = '0.63'
        if cmp(parse_version(self.version), parse_version('0.64')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['CONJURE'] = False
                server.ssh_obfuscated_conjure_port = None
            self.version = '0.64'
        if cmp(parse_version(self.version), parse_version('0.65')) < 0:
            self.__scaleway_account = ScalewayAccount()
            self.version = '0.65'
        if cmp(parse_version(self.version), parse_version('0.66')) < 0:
            self.__ramnode_account = RamnodeAccount()
            self.version = '0.66'
        if cmp(parse_version(self.version), parse_version('0.67')) < 0:
            for sponsor in self.__sponsors.values():
                sponsor.alert_action_urls = {}
            self.__default_alert_action_urls = {}
            self.version = '0.67'
        if cmp(parse_version(self.version), parse_version('0.68')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.passthrough_version = None
                host.enable_gquic = True
                host.limit_quic_versions = None
            self.version = '0.68'
        if cmp(parse_version(self.version), parse_version('0.69')) < 0:
            self.__scaleway_account.organization_id = ''
            self.__scaleway_account.project_id = ''
            self.version = '0.69'
        if cmp(parse_version(self.version), parse_version('0.70')) < 0:
            self.__oci_account = OracleAccount()
            self.version = '0.70'
        if cmp(parse_version(self.version), parse_version('0.71')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.ipmi_ip_address = ""
                host.ipmi_username = ""
                host.ipmi_password = ""
                host.ipmi_vpn_profile_location = None
            self.version = '0.71'
        if cmp(parse_version(self.version), parse_version('0.72')) < 0:
            self.__s3_download_fronting_specs = []
            self.__s3_upload_fronting_specs = []
            self.version = '0.72'
        if cmp(parse_version(self.version), parse_version('0.73')) < 0:
            self.__server_entry_provider_id_aliases = {}
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                self.add_server_entry_provider_id_to_host(host)
            self.version = '0.73'
        if cmp(parse_version(self.version), parse_version('0.74')) < 0:
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.inproxy_broker_session_private_key = None
                host.inproxy_broker_public_key = None
                host.inproxy_broker_obfuscation_root_secret = None
                host.inproxy_server_session_private_key = None
                host.inproxy_server_public_key = None
                host.inproxy_server_obfuscation_root_secret = None
                host.is_inproxy = False
                host.inproxy_proxy_session_private_key = None
                host.inproxy_proxy_public_key = None
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['FRONTED-MEEK-BROKER'] = False
                server.capabilities['INPROXY-WEBRTC-OSSH'] = False
                server.capabilities['INPROXY-WEBRTC-QUIC-OSSH'] = False
                server.ssh_obfuscated_inproxy_webrtc_port = None
                server.ssh_obfuscated_quic_inproxy_webrtc_port = None
            self.version = '0.74'
        if cmp(parse_version(self.version), parse_version('0.75')) < 0:
            self.__paused_hosts = {}
            self.__paused_servers = {}
            self.version = '0.75'
        if cmp(parse_version(self.version), parse_version('0.76')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()) + list(self.__paused_servers.values()):
                server.capabilities['INPROXY-WEBRTC-SSH'] = False
                server.ssh_inproxy_webrtc_port = None
            self.version = '0.76'
        if cmp(parse_version(self.version), parse_version('0.77')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()) + list(self.__paused_servers.values()):
                server.capabilities['TLS'] = False
                server.ssh_obfuscated_tls_port = None
            self.version = '0.77'
        if cmp(parse_version(self.version), parse_version('0.78')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()) + list(self.__paused_servers.values()):
                server.capabilities['SHADOWSOCKS'] = False
                server.ssh_obfuscated_shadowsocks_port = None
                server.shadowsocks_key = None
            self.version = '0.78'
        if cmp(parse_version(self.version), parse_version('0.79')) < 0:
            self.__vultr_account = VultrAccount()
            self.version = '0.79'
        if cmp(parse_version(self.version), parse_version('0.80')) < 0:
            self.__hetzner_account = HetznerAccount()
            self.version = '0.80'
        if cmp(parse_version(self.version), parse_version('0.81')) < 0:
            for pr in self.__provider_ranks:
                if not hasattr(pr, 'propagation_channel_id'):
                    pr.propagation_channel_id = None
            self.version = '0.81'
        if cmp(parse_version(self.version), parse_version('0.82')) < 0:
            self.__vpsnet_account.base_ssh_private_key = ''
            self.__vpsnet_account.base_ssh_key_id = 0
            self.__vpsnet_account.base_host_public_key = ''
            self.version = '0.82'
        if cmp(parse_version(self.version), parse_version('0.83')) < 0:
            self.__lightsail_account = LightsailAccount()
            self.version = '0.83'
        if cmp(parse_version(self.version), parse_version('0.84')) < 0:
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()):
                server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH'] = False
            self.version = '0.84'
        if cmp(parse_version(self.version), parse_version('0.85')) < 0:
            self.__mtls_ca_key_pair = None
            self.__dsl_server_ca_cert = None
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers):
                host.mtls_client_key = None
                host.mtls_client_cert = None
            self.version = '0.85'
        if cmp(parse_version(self.version), parse_version('0.86')) < 0:
            self.__light_dial_authorization_signing_key_pair = None
            for host in list(self.__hosts.values()) + list(self.__deleted_hosts) + list(self.__hosts_to_remove_from_providers) + list(self.__paused_hosts.values()):
                host.light_certificate = None
                host.light_private_key = None
                host.light_root_obfuscation_secret = None
                host.light_passthrough_address = None
            for server in list(self.__servers.values()) + list(self.__deleted_servers.values()) + list(self.__paused_servers.values()):
                for capability in psi_ops_deploy.LIGHT_TUNNEL_PROTOCOLS:
                    server.capabilities[capability] = False
                server.light_tls_ssh_port = None
                server.light_quic_ssh_port = None
            self.version = '0.86'


    def initialize_plugins(self):
        for plugin in plugins:
            if hasattr(plugin, 'initialize'):
                plugin.initialize(self)

    def show_status(self):
        # NOTE: verbose mode prints credentials to stdout
        print(textwrap.dedent('''
            Sponsors:               %d
            Channels:               %d
            Twitter Campaigns:      %d
            Email Campaigns:        %d
            Total Campaigns:        %d
            Hosts:                  %d (VPN: %d, TCS: %d)
            Servers:                %d
            Providers:              %d
            Regions:                %d
            Automation Bucket:      %s
            Stats Server:           %s
            Windows Client Version: %s %s
            Android Client Version: %s %s
            AWS Account:            %s
            Provider Ranks:         %s
            Linode Account:         %s
            DigitalOcean Account:   %s
            VPSNet Account          %s
            VPS247 Account          %s
            ElasticHosts Account:   %s
            Deploys Pending:        Host Implementations    %d
                                    Host Data               %s
                                    Windows Campaign Builds %d
                                    Android Campaign Builds %d
                                    Stats Server Config     %s
                                    Email Server Config     %s
                                    Websites                %d
                                    Pave OSLs               %d
            ''') % (
                len(self.__sponsors),
                len(self.__propagation_channels),
                sum([len(list(filter(lambda x:x.propagation_mechanism_type == 'twitter', sponsor.campaigns)))
                     for sponsor in self.__sponsors.values()]),
                sum([len(list(filter(lambda x:x.propagation_mechanism_type == 'email-autoresponder', sponsor.campaigns)))
                     for sponsor in self.__sponsors.values()]),
                sum([len(sponsor.campaigns)
                     for sponsor in self.__sponsors.values()]),
                len(self.__hosts), len([s for s in self.__servers.values() if s.capabilities['VPN'] == True]), len([h for h in self.__hosts.values() if h.is_TCS == True and h.TCS_type == 'NATIVE']),
                len(self.__servers),
                len(set([h.provider for h in self.__hosts.values()])),
                len(set([h.region for h in self.__hosts.values()])),
                self.__automation_bucket if self.__automation_bucket else 'None',
                self.__stats_server_account.ip_address if self.__stats_server_account else 'None',
                self.__client_versions[CLIENT_PLATFORM_WINDOWS][-1].version if self.__client_versions[CLIENT_PLATFORM_WINDOWS] else 'None',
                self.__client_versions[CLIENT_PLATFORM_WINDOWS][-1].description if self.__client_versions[CLIENT_PLATFORM_WINDOWS] else '',
                self.__client_versions[CLIENT_PLATFORM_ANDROID][-1].version if self.__client_versions[CLIENT_PLATFORM_ANDROID] else 'None',
                self.__client_versions[CLIENT_PLATFORM_ANDROID][-1].description if self.__client_versions[CLIENT_PLATFORM_ANDROID] else '',
                'Configured' if self.__aws_account.access_id else 'None',
                'Configured' if self.__provider_ranks else 'None',
                'Configured' if self.__linode_account.api_key else 'None',
                'Configured' if self.__digitalocean_account.client_id and self.__digitalocean_account.api_key else 'None',
                'Configured' if self.__vpsnet_account.account_id and self.__vpsnet_account.api_key else 'None',
                'Configured' if self.__vps247_account.account_id and self.__vps247_account.api_key else 'None',
                'Configured' if self.__elastichosts_accounts else 'None',
                len(self.__deploy_implementation_required_for_hosts),
                'Yes' if self.__deploy_data_required_for_all else 'No',
                len(self.__deploy_builds_required_for_campaigns[CLIENT_PLATFORM_WINDOWS]),
                len(self.__deploy_builds_required_for_campaigns[CLIENT_PLATFORM_ANDROID]),
                'Yes' if self.__deploy_stats_config_required else 'No',
                'Yes' if self.__deploy_email_config_required else 'No',
                len(self.__deploy_website_required_for_sponsors),
                len(self.__deploy_pave_osls_required_for_propagation_channels),
                ))

    def show_providers(self):
        providers_counter = Counter([h.provider for h in self.__hosts.values()]).most_common()
        print_text = textwrap.dedent('''
                Total Providers:        %d
                Servers per Providers:''') % (
                    len(set([h.provider for h in self.__hosts.values()])),
                )

        for provider, number in providers_counter:
            print_text = print_text + '''
                %s:    %d''' % (provider.capitalize(), number)

        print(print_text)

    def show_regions(self):
        regions_counter = Counter([h.region for h in self.__hosts.values()]).most_common()
        print_text = textwrap.dedent('''
                Total Regions:          %d
                Servers per Regions:''') % (
                    len(set([h.region for h in self.__hosts.values()])),
                )

        for region, number in regions_counter:
            print_text = print_text + '''
                %s:     %d''' % (region, number)

        print(print_text)

    def show_providers_per_region(self, region_p='ALL'):
        if region_p == 'ALL':
            hosts = [(h.region, h.provider) for h in self.__hosts.values()]
        else:
            hosts = [(h.region, h.provider) for h in self.__hosts.values() if h.region == region_p]
        providers_per_region = dict()

        for region, provider in hosts:
            if region not in providers_per_region:
                providers_per_region[region] = {}

            if provider not in providers_per_region[region]:
                providers_per_region[region][provider] = 0

            providers_per_region[region][provider] += 1

        print_text = textwrap.dedent('''
            Servers per Providers per region:''')

        for region in providers_per_region:
            print_text = print_text + '''
                %s:''' % (region)
            for provider in providers_per_region[region]:
                print_text = print_text + '''
                    %s: %d''' % (provider.capitalize(), providers_per_region[region][provider])

        print(print_text)

    def get_providers(self):
        return list(set([host.provider for host in self.__hosts.values()]))

    def get_regions(self):
        return list(set([host.region for host in self.__hosts.values()]))
    
    def show_regions_per_provider(self, provider_p='ALL'):
        if provider_p == 'ALL':
            hosts = [(h.provider, h.region) for h in self.__hosts.values()]
        else:
            hosts = [(h.provider, h.region) for h in self.__hosts.values() if h.provider == provider_p]
        providers_per_region = dict()

        for provider, region in hosts:
            if provider not in providers_per_region:
                providers_per_region[provider] = {}

            if region not in providers_per_region[provider]:
                providers_per_region[provider][region] = 0

            providers_per_region[provider][region] += 1

        print_text = textwrap.dedent('''
            Servers per Providers per region:''')

        for provider in providers_per_region:
            print_text = print_text + '''
                %s:''' % (provider.capitalize())
            for region in providers_per_region[provider]:
                print_text = print_text + '''
                    %s: %d''' % (region, providers_per_region[provider][region])

        print(print_text)

    def show_client_versions(self):
        for platform in self.__client_versions:
            print(platform)
            for client_version in self.__client_versions[platform]:
                print(client_version.logs[0][0], client_version.version, client_version.description)

    def __show_logs(self, obj):
        for timestamp, message in obj.get_logs():
            print('%s: %s' % (timestamp.isoformat(), message))
        print('')

    def show_sponsors(self):
        for s in self.__sponsors.values():
            self.show_sponsor(s.name)

    def show_sponsor(self, sponsor_name, verbose=True):
        s = self.get_sponsor_by_name(sponsor_name)
        print(textwrap.dedent('''
            ID:                      %(id)s
            Name:                    %(name)s
            Home Pages:              %(home_pages)s
            Mobile Home Pages:       %(mobile_home_pages)s
            Campaigns:               %(campaigns)s
            ''') % {
                    'id': s.id,
                    'name': s.name,
                    'home_pages': '\n                         '.join(['%s: %s' % (region.ljust(5) if region else 'All',
                                                         '\n                                '.join([h.url for h in home_pages]))
                                                         for region, home_pages in sorted(s.home_pages.items())]),
                    'mobile_home_pages': '\n                         '.join(['%s: %s' % (region.ljust(5) if region else 'All',
                                                         '\n                                '.join([h.url for h in mobile_home_pages]))
                                                         for region, mobile_home_pages in sorted(s.mobile_home_pages.items())]),
                    'campaigns': '\n                         '.join(['%s %s %s %s' % (
                                                             self.__propagation_channels[c.propagation_channel_id].name,
                                                             c.propagation_mechanism_type,
                                                             c.account[0] if c.account else 'None',
                                                             c.s3_bucket_name)
                                            for c in s.campaigns])
                    })
        if verbose:
            self.__show_logs(s)

    def show_campaigns_on_propagation_channel(self, propagation_channel_name):
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        for sponsor in self.__sponsors.values():
            for campaign in sponsor.campaigns:
                if campaign.propagation_channel_id == propagation_channel.id:
                    print(textwrap.dedent('''
                            Sponsor:                %s
                            Propagation Mechanism:  %s
                            Account:                %s
                            Bucket Name:            %s''') % (
                                sponsor.name,
                                campaign.propagation_mechanism_type,
                                campaign.account[0] if campaign.account else 'None',
                                campaign.s3_bucket_name))

    def show_propagation_channels(self, verbose=True):
        for p in self.__propagation_channels.values():
            self.show_propagation_channel(p.name, verbose=verbose)

    def show_propagation_channel(self, propagation_channel_name, now=None, verbose=True):
        if now == None:
            now = datetime.datetime.now()
        p = self.get_propagation_channel_by_name(propagation_channel_name)
        embedded_servers = [server.id + (' (permanent)' if server.is_permanent else '') for server in self.__servers.values()
                            if server.propagation_channel_id == p.id and server.is_embedded]
        old_propagation_servers = [server.id for server in self.__servers.values()
                                   if server.propagation_channel_id == p.id and
                                   not server.is_embedded and not server.discovery_date_range]
        current_discovery_servers = ['%s - %s : %s' % (server.discovery_date_range[0].isoformat(),
                                                       server.discovery_date_range[1].isoformat(),
                                                       server.id)
                                     for server in self.__servers.values()
                                     if server.propagation_channel_id == p.id and server.discovery_date_range and
                                     (server.discovery_date_range[0] <= now < server.discovery_date_range[1])]
        current_discovery_servers.sort()
        future_discovery_servers = ['%s - %s : %s' % (server.discovery_date_range[0].isoformat(),
                                                      server.discovery_date_range[1].isoformat(),
                                                      server.id)
                                    for server in self.__servers.values()
                                    if server.propagation_channel_id == p.id and server.discovery_date_range and
                                       server.discovery_date_range[0] > now]
        future_discovery_servers.sort()
        old_discovery_servers = ['%s - %s : %s' % (server.discovery_date_range[0].isoformat(),
                                                   server.discovery_date_range[1].isoformat(),
                                                   server.id)
                                 for server in self.__servers.values()
                                 if server.propagation_channel_id == p.id and server.discovery_date_range and
                                    now >= server.discovery_date_range[1]]
        old_discovery_servers.sort()

        print(textwrap.dedent('''
            ID:                                  %s
            Name:                                %s
            Propagation Mechanisms:              %s
            Propagator Managed Upgrades          %s
            New Propagation Servers:             %s
            Max Propagation Server Age (days):   %s
            New Discovery Servers:               %s
            Max Discovery Server Age (days):     %s
            New OSL Discovery Servers:           %s
            Max OSL Discovery Server Age (days): %s
            ''') % (
                p.id,
                p.name,
                '\n                                   '.join(p.propagation_mechanism_types),
                p.propagator_managed_upgrades,
                str(p.new_propagation_servers_count),
                str(p.max_propagation_server_age_in_days),
                str(p.new_discovery_servers_count),
                str(p.max_discovery_server_age_in_days),
                str(p.new_osl_discovery_servers_count),
                str(p.max_osl_discovery_server_age_in_days)))

        if verbose:
            print(textwrap.dedent('''
                Embedded Servers:                  %s
                Discovery Servers:                 %s
                Future Discovery Servers:          %s
                Old Propagation Servers:           %s
                Old Discovery Servers:             %s
                ''') % (
                    '\n                                   '.join(embedded_servers),
                    '\n                                   '.join(current_discovery_servers),
                    '\n                                   '.join(future_discovery_servers),
                    '\n                                   '.join(old_propagation_servers),
                    '\n                                   '.join(old_discovery_servers)))
            self.__show_logs(p)

    def show_servers(self):
        for s in self.__servers.values():
            self.show_server(s.id)

    def show_servers_on_host(self, host_id):
        for s in self.__servers.values():
            if s.host_id == host_id:
                self.show_server(s.id)

    def show_server(self, server_id):
        s = self.__servers[server_id]
        print(textwrap.dedent('''
            Server:                   %s
            Host:                     %s%s %s %s / %s
            IP Address:               %s
            Region:                   %s
            Propagation Channel:      %s
            Is Embedded:              %s
            Is Permanent:             %s
            Discovery Date Range:     %s
            OSL Discovery Date Range: %s
            Capabilities:             %s
            Configuration Version:    %d
            ''') % (
                s.id,
                s.host_id,
                " (TCS " + self.__hosts[s.host_id].TCS_type + ")" if self.__hosts[s.host_id].is_TCS else "",
                self.__hosts[s.host_id].ip_address,
                self.__hosts[s.host_id].ssh_username,
                self.__hosts[s.host_id].ssh_password,
                s.ip_address,
                self.__hosts[s.host_id].region,
                self.__propagation_channels[s.propagation_channel_id].name if s.propagation_channel_id else 'None',
                s.is_embedded,
                s.is_permanent,
                ('%s - %s' % (s.discovery_date_range[0].isoformat(),
                            s.discovery_date_range[1].isoformat())) if s.discovery_date_range else 'None',
                ('%s - %s' % (s.osl_discovery_date_range[0].isoformat(),
                            s.osl_discovery_date_range[1].isoformat())) if s.osl_discovery_date_range else 'None',
                ', '.join([capability for capability, enabled in s.capabilities.items() if enabled]),
                s.configuration_version if s.configuration_version else 0))
        self.__show_logs(s)

    def show_server_by_diagnostic_id(self, diagnostic_id):
        for s in self.__servers.values():
            if diagnostic_id == self.__get_server_tag(s)[0:8]:
                self.show_server(s.id)

    def show_host(self, host_id, show_logs=False):
        host = self.__hosts[host_id]
        servers = [self.__servers[s].id + (' (permanent)' if self.__servers[s].is_permanent else '')
                   for s in self.__servers
                   if self.__servers[s].host_id == host_id]

        print(textwrap.dedent('''
            Host ID:                 %(id)s%(is_TCS)s
            Provider:                %(provider)s (%(provider_id)s)
            Datacenter:              %(datacenter_name)s
            IP Address:              %(ip_address)s
            Region:                  %(region)s
            SSH:                     %(ssh_port)s %(ssh_username)s / %(ssh_password)s
            IPMI:                    %(ipmi_ip_address)s / %(ipmi_username)s / %(ipmi_password)s / %(ipmi_vpn_profile_location)s
            Stats User:              %(stats_ssh_username)s / %(stats_ssh_password)s
            Servers:                 %(servers)s
            ''') % {
                    'id': host.id,
                    'is_TCS' : " (TCS " + host.TCS_type + ")" if host.is_TCS else "",
                    'provider': host.provider,
                    'provider_id': host.provider_id,
                    'datacenter_name': host.datacenter_name,
                    'ip_address': host.ip_address,
                    'region': host.region,
                    'ssh_port': host.ssh_port,
                    'ssh_username': host.ssh_username,
                    'ssh_password': host.ssh_password,
                    'ipmi_ip_address': host.ipmi_ip_address,
                    'ipmi_username': host.ipmi_username,
                    'ipmi_password': host.ipmi_password,
                    'ipmi_vpn_profile_location': host.ipmi_vpn_profile_location if host.ipmi_vpn_profile_location else 'No VPN Needed',
                    'stats_ssh_username': host.stats_ssh_username,
                    'stats_ssh_password': host.stats_ssh_password,
                    'servers': '\n                         '.join(servers)
                    })

        if show_logs:
            self.__show_logs(host)

    def show_provider_ranks(self):
        for r in self.__provider_ranks:
            propagation_channel_name = 'Default'
            if r.propagation_channel_id:
                channel = self.__propagation_channels.get(r.propagation_channel_id)
                propagation_channel_name = channel.name if channel else r.propagation_channel_id
            print(textwrap.dedent('''
                Provider:   %s
                Rank:       %s
                Channel:    %s
                ''') % (r.provider, r.rank, propagation_channel_name))

    def __generate_id(self):
        count = 16
        chars = '0123456789ABCDEF'
        return ''.join([chars[ord(os.urandom(1)) % len(chars)] for i in range(count)])

    def get_propagation_channel_by_name(self, name):
        matches = list(filter(lambda x: x.name == name,
                         self.__propagation_channels.values()))
        return matches[0] if matches else None

    def get_propagation_channel_by_id(self, id):
        return self.__propagation_channels[id] if id in self.__propagation_channels else None

    def add_propagation_channel(self, name, propagation_mechanism_types, propagator_managed_upgrades=False):
        assert(self.is_locked)
        self.import_propagation_channel(self.__generate_id(), name, propagation_mechanism_types, propagator_managed_upgrades)

    def import_propagation_channel(self, id, name, propagation_mechanism_types, propagator_managed_upgrades):
        assert(self.is_locked)
        for type in propagation_mechanism_types:
            assert(type in self.__propagation_mechanisms)
        propagation_channel = PropagationChannel(id, name, propagation_mechanism_types, propagator_managed_upgrades, 0, 0, 0, 0, 0, 0)
        assert(id not in self.__propagation_channels)
        assert(not list(filter(lambda x: x.name == name, self.__propagation_channels.values())))
        self.__propagation_channels[id] = propagation_channel

    def set_propagation_channel_new_osl_discovery_servers_count(self, propagation_channel_name, count):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.new_osl_discovery_servers_count = count
        propagation_channel.log('New OSL discovery servers count set to %d' % (count,))

    def set_propagation_channel_new_discovery_servers_count(self, propagation_channel_name, count):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.new_discovery_servers_count = count
        propagation_channel.log('New discovery servers count set to %d' % (count,))

    def set_propagation_channel_new_propagation_servers_count(self, propagation_channel_name, count):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.new_propagation_servers_count = count
        propagation_channel.log('New propagation servers count set to %d' % (count,))

    def set_propagation_channel_max_osl_discovery_server_age_in_days(self, propagation_channel_name, age):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.max_osl_discovery_server_age_in_days = age
        propagation_channel.log('Max OSL discovery server age set to %d days' % (age,))

    def set_propagation_channel_max_discovery_server_age_in_days(self, propagation_channel_name, age):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.max_discovery_server_age_in_days = age
        propagation_channel.log('Max discovery server age set to %d days' % (age,))

    def set_propagation_channel_max_propagation_server_age_in_days(self, propagation_channel_name, age):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_channel.max_propagation_server_age_in_days = age
        propagation_channel.log('Max propagation server age set to %d days' % (age,))

    def get_sponsor_by_name(self, name):
        matches = list(filter(lambda x: x.name == name,
                         self.__sponsors.values()))
        return matches[0] if matches else None

    def get_sponsor_by_id(self, id):
        return self.__sponsors[id] if id in self.__sponsors else None

    def add_sponsor(self, name):
        assert(self.is_locked)
        self.import_sponsor(self.__generate_id(), name)

    def import_sponsor(self, id, name):
        assert(self.is_locked)
        sponsor = Sponsor(id, name, None, None, None, {}, {}, {}, [], [], [])
        assert(id not in self.__sponsors)
        assert(not list(filter(lambda x: x.name == name, self.__sponsors.values())))
        self.__sponsors[id] = sponsor

    def set_sponsor_banner(self, name, banner_filename):
        assert(self.is_locked)
        with open(banner_filename, 'rb') as file:
            banner = file.read()
        # Ensure that the banner is a PNG
        assert(banner[:8] == b'\x89PNG\r\n\x1a\n')
        sponsor = self.get_sponsor_by_name(name)
        sponsor.banner = base64.b64encode(banner).decode()
        sponsor.log('set banner')
        for campaign in sponsor.campaigns:
            for platform in self.__deploy_builds_required_for_campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                    (campaign.propagation_channel_id, sponsor.id))
            campaign.log('marked for build and publish (new banner)')

    def set_sponsor_website_banner(self, name, website_banner_filename, website_banner_link):
        assert(self.is_locked)
        with open(website_banner_filename, 'rb') as file:
            website_banner = file.read()
        # Ensure that the banner is a PNG
        assert(website_banner[:8] == '\x89PNG\r\n\x1a\n')
        sponsor = self.get_sponsor_by_name(name)
        sponsor.website_banner = base64.b64encode(website_banner).decode()
        sponsor.website_banner_link = website_banner_link
        self.__deploy_website_required_for_sponsors.add(sponsor.id)
        sponsor.log('set website_banner, marked for publish')

    def flag_website_updated(self):
        assert(self.is_locked)
        for sponsor in self.__sponsors.values():
            self.__deploy_website_required_for_sponsors.add(sponsor.id)
            sponsor.log('website updated, marked for publish')

    def add_sponsor_email_campaign(self, sponsor_name, propagation_channel_name, email_account):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_mechanism_type = 'email-autoresponder'
        assert(propagation_mechanism_type in propagation_channel.propagation_mechanism_types)
        # TODO: assert(email_account not in ...)
        campaign = SponsorCampaign(propagation_channel.id,
                                   propagation_mechanism_type,
                                   EmailPropagationAccount(email_account),
                                   None,
                                   None,
                                   None,
                                   None,
                                   False)
        if campaign not in sponsor.campaigns:
            sponsor.campaigns.append(campaign)
            sponsor.log('add email campaign %s' % (email_account,))
            for platform in self.__deploy_builds_required_for_campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                        (campaign.propagation_channel_id, sponsor.id))
            self.__deploy_pave_osls_required_for_propagation_channels.add(propagation_channel.id)
            campaign.log('marked for build and publish (new campaign)')

    def set_default_email_autoresponder_account(self, email_account):
        assert(self.is_locked)

        # TODO: Make sure the sponsor campaign that provides this address isn't
        # deleted. Right now we don't have a "delete sponsor campaign" function.

        # Make sure the email address exists in a campaign.
        exists = False
        for sponsor in self.__sponsors.values():
            for campaign in sponsor.campaigns:
                if type(campaign.account) == EmailPropagationAccount \
                        and campaign.account.email_address == email_account:
                    exists = True
                    break

            if exists:
                break
        assert(exists)

        self.__default_email_autoresponder_account = EmailPropagationAccount(email_account)

    def add_sponsor_twitter_campaign(self, sponsor_name,
                                     propagation_channel_name,
                                     twitter_account_name,
                                     twitter_account_consumer_key,
                                     twitter_account_consumer_secret,
                                     twitter_account_access_token_key,
                                     twitter_account_access_token_secret):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_mechanism_type = 'twitter'
        assert(propagation_mechanism_type in propagation_channel.propagation_mechanism_types)
        campaign = SponsorCampaign(propagation_channel.id,
                                   propagation_mechanism_type,
                                   TwitterPropagationAccount(
                                        twitter_account_name,
                                        twitter_account_consumer_key,
                                        twitter_account_consumer_secret,
                                        twitter_account_access_token_key,
                                        twitter_account_access_token_secret),
                                   None,
                                   None,
                                   None,
                                   None,
                                   False)
        if campaign not in sponsor.campaigns:
            sponsor.campaigns.append(campaign)
            sponsor.log('add twitter campaign %s' % (twitter_account_name,))
            for platform in self.__deploy_builds_required_for_campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                        (campaign.propagation_channel_id, sponsor.id))
            self.__deploy_pave_osls_required_for_propagation_channels.add(propagation_channel.id)
            campaign.log('marked for build and publish (new campaign)')

    def add_sponsor_static_download_campaign(self, sponsor_name, propagation_channel_name):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        propagation_mechanism_type = 'static-download'
        assert(propagation_mechanism_type in propagation_channel.propagation_mechanism_types)
        campaign = SponsorCampaign(propagation_channel.id,
                                   propagation_mechanism_type,
                                   None,
                                   None,
                                   None,
                                   None,
                                   None,
                                   False)
        if campaign not in sponsor.campaigns:
            sponsor.campaigns.append(campaign)
            sponsor.log('add static download campaign')
            for platform in self.__deploy_builds_required_for_campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                        (campaign.propagation_channel_id, sponsor.id))
            self.__deploy_pave_osls_required_for_propagation_channels.add(propagation_channel.id)
            campaign.log('marked for build and publish (new campaign)')

    def set_sponsor_campaign_s3_bucket_name(self, sponsor_name,
                                            propagation_channel_name, account,
                                            s3_bucket_name):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        for campaign in sponsor.campaigns:
            if (campaign.propagation_channel_id == propagation_channel.id and
                ((campaign.account == None and account == None) or campaign.account[0] == account)):
                    campaign.s3_bucket_name = s3_bucket_name
                    campaign.log('set campaign s3 bucket name to %s' % (s3_bucket_name,))
                    for platform in self.__deploy_builds_required_for_campaigns:
                        self.__deploy_builds_required_for_campaigns[platform].add(
                            (campaign.propagation_channel_id, sponsor.id))
                    self.__deploy_pave_osls_required_for_propagation_channels.add(propagation_channel.id)
                    campaign.log('marked for build and publish (modified campaign)')

    def set_sponsor_campaign_custom_download_site(self, sponsor_name, propagation_channel_name, account, is_custom):
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        for campaign in sponsor.campaigns:
            if (campaign.propagation_channel_id == propagation_channel.id and
                ((campaign.account == None and account == None) or campaign.account[0] == account)):
                campaign.custom_download_site = is_custom
                campaign.log('set campaign custom_download_site to %s' % is_custom)
                if not is_custom:
                    self.__deploy_website_required_for_sponsors.add(sponsor.id)
                    campaign.log('marked sponsor website as needing new deploy')

    def set_sponsor_home_page(self, sponsor_name, region, url):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        home_page = SponsorHomePage(region, url)
        if region not in sponsor.home_pages:
            sponsor.home_pages[region] = []
        if home_page not in sponsor.home_pages[region]:
            sponsor.home_pages[region].append(home_page)
            sponsor.log('set home page %s for %s' % (url, region if region else 'All'))
            self.__deploy_data_required_for_all = True
            sponsor.log('marked all hosts for data deployment')

    def set_sponsor_mobile_home_page(self, sponsor_name, region, url):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        mobile_home_page = SponsorHomePage(region, url)
        if region not in sponsor.mobile_home_pages:
            sponsor.mobile_home_pages[region] = []
        if mobile_home_page not in sponsor.mobile_home_pages[region]:
            sponsor.mobile_home_pages[region].append(mobile_home_page)
            sponsor.log('set mobile home page %s for %s' % (url, region if region else 'All'))
            self.__deploy_data_required_for_all = True
            sponsor.log('marked all hosts for data deployment')

    def remove_sponsor_home_page(self, sponsor_name, region, url):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        home_page = SponsorHomePage(region, url)
        if (region in sponsor.home_pages
            and home_page in sponsor.home_pages[region]):
            sponsor.home_pages[region].remove(home_page)
            sponsor.log('deleted home page %s for %s' % (url, region))
            self.__deploy_data_required_for_all = True
            sponsor.log('marked all hosts for data deployment')

    def set_sponsor_name(self, sponsor_name, new_sponsor_name):
        assert(self.is_locked)
        assert(not list(filter(lambda x: x.name == new_sponsor_name, self.__sponsors.values())))
        sponsor = self.get_sponsor_by_name(sponsor_name)
        sponsor.name = (new_sponsor_name)
        self.__deploy_stats_config_required = True
        sponsor.log('set sponsor name from \'%s\' to \'%s\'' % (sponsor_name, new_sponsor_name))

    def set_sponsor_override_data_sponsor_id(self, sponsor_name, use_data_from_sponsor_name):
        assert(self.is_locked)
        sponsor = self.get_sponsor_by_name(sponsor_name)
        override_sponsor = self.get_sponsor_by_name(use_data_from_sponsor_name)
        sponsor.use_data_from_sponsor_id = override_sponsor.id
        for campaign in sponsor.campaigns:
            for platform in self.__deploy_builds_required_for_campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                    (campaign.propagation_channel_id, sponsor.id))
            campaign.log('marked for build and publish (new banner override)')
        self.__deploy_data_required_for_all = True
        self.__deploy_website_required_for_sponsors.add(sponsor.id)
        sponsor.log('set use data from sponsor \'%s\'' % (use_data_from_sponsor_name))

    def get_server_by_ip_address(self, ip_address):
        servers = list(filter(lambda x: x.ip_address == ip_address, self.__servers.values()))
        if len(servers) == 1:
            return servers[0]
        return None

    def get_server_by_internal_ip_address(self, ip_address):
        servers = list(filter(lambda x: x.internal_ip_address == ip_address, self.__servers.values()))
        if len(servers) == 1:
            return servers[0]
        return None

    def get_deleted_server_by_ip_address(self, ip_address):
        servers = list(filter(lambda x: x.ip_address == ip_address, self.__deleted_servers.values()))
        if len(servers) == 1:
            return servers[0]
        return None

    def get_deleted_server_by_host_id(self, host_id):
        servers = list(filter(lambda x: x.host_id == host_id, self.__deleted_servers.values()))
        if len(servers) == 1:
            return servers[0]
        return None

    def get_deleted_host_by_ip_address(self, ip_address):
        hosts = list(filter(lambda x: x.ip_address == ip_address, self.__deleted_hosts))
        if len(hosts) == 1:
            return hosts[0]
        return None

    def get_deleted_host_by_host_id(self, host_id):
        hosts = list(filter(lambda x: x.id == host_id, self.__deleted_hosts))
        if len(hosts) == 1:
            return hosts[0]
        return None

    def get_host_object(self, id, is_TCS, TCS_type, provider, provider_id, ip_address, ssh_port, ssh_username, ssh_password, ssh_host_key,
                        stats_ssh_username, stats_ssh_password, datacenter_name, region,
                        ipmi_ip_address, ipmi_username, ipmi_password, ipmi_vpn_profile_location,
                        server_entry_provider_id,
                        fronting_provider_id, passthrough_address, passthrough_version,
                        enable_gquic, limit_quic_versions,
                        meek_server_port, meek_server_obfuscated_key, meek_server_fronting_domain, meek_server_fronting_host,
                        alternate_meek_server_fronting_hosts, meek_cookie_encryption_public_key,
                        meek_cookie_encryption_private_key,
                        tactics_request_public_key, tactics_request_private_key, tactics_request_obfuscated_key,
                        inproxy_broker_session_private_key, inproxy_broker_public_key, inproxy_broker_obfuscation_root_secret,
                        inproxy_server_session_private_key, inproxy_server_public_key, inproxy_server_obfuscation_root_secret,
                        is_inproxy, inproxy_proxy_session_private_key, inproxy_proxy_public_key,
                        run_packet_manipulator, mtls_client_key, mtls_client_cert,
                        light_certificate, light_private_key, light_root_obfuscation_secret, light_passthrough_address):
        return Host(id,
                    is_TCS,
                    TCS_type,
                    provider,
                    provider_id,
                    ip_address,
                    ssh_port,
                    ssh_username,
                    ssh_password,
                    ssh_host_key,
                    stats_ssh_username,
                    stats_ssh_password,
                    datacenter_name,
                    region,
                    ipmi_ip_address,
                    ipmi_username,
                    ipmi_password,
                    ipmi_vpn_profile_location,
                    server_entry_provider_id,
                    fronting_provider_id,
                    passthrough_address,
                    passthrough_version,
                    enable_gquic,
                    limit_quic_versions,
                    meek_server_port,
                    meek_server_obfuscated_key,
                    meek_server_fronting_domain,
                    meek_server_fronting_host,
                    alternate_meek_server_fronting_hosts,
                    meek_cookie_encryption_public_key,
                    meek_cookie_encryption_private_key,
                    tactics_request_public_key,
                    tactics_request_private_key,
                    tactics_request_obfuscated_key,
                    inproxy_broker_session_private_key,
                    inproxy_broker_public_key,
                    inproxy_broker_obfuscation_root_secret,
                    inproxy_server_session_private_key,
                    inproxy_server_public_key,
                    inproxy_server_obfuscation_root_secret,
                    is_inproxy,
                    inproxy_proxy_session_private_key,
                    inproxy_proxy_public_key,
                    run_packet_manipulator,
                    mtls_client_key,
                    mtls_client_cert,
                    light_certificate,
                    light_private_key,
                    light_root_obfuscation_secret,
                    light_passthrough_address
                    )

    def get_server_object(self, id, host_id, ip_address, egress_ip_address, internal_ip_address, propagation_channel_id,
                        is_embedded, is_permanent, discovery_date_range, capabilities, web_server_port, web_server_secret,
                        web_server_certificate, web_server_private_key, ssh_port, ssh_username, ssh_password,
                        ssh_host_key, TCS_ssh_private_key, ssh_obfuscated_port, ssh_obfuscated_quic_port,
                        ssh_obfuscated_tls_port, ssh_obfuscated_shadowsocks_port, ssh_obfuscated_tapdance_port, ssh_obfuscated_conjure_port,
                        ssh_inproxy_webrtc_port, ssh_obfuscated_inproxy_webrtc_port, ssh_obfuscated_quic_inproxy_webrtc_port,
                        ssh_obfuscated_key, shadowsocks_key, alternate_ssh_obfuscated_ports, osl_ids, osl_discovery_date_range, configuration_version,
                        light_tls_ssh_port, light_quic_ssh_port):
        return Server(id,
                    host_id,
                    ip_address,
                    egress_ip_address,
                    internal_ip_address,
                    propagation_channel_id,
                    is_embedded,
                    is_permanent,
                    discovery_date_range,
                    capabilities,
                    web_server_port,
                    web_server_secret,
                    web_server_certificate,
                    web_server_private_key,
                    ssh_port,
                    ssh_username,
                    ssh_password,
                    ssh_host_key,
                    TCS_ssh_private_key,
                    ssh_obfuscated_port,
                    ssh_obfuscated_quic_port,
                    ssh_obfuscated_tls_port,
                    ssh_obfuscated_shadowsocks_port,
                    ssh_obfuscated_tapdance_port,
                    ssh_obfuscated_conjure_port,
                    ssh_inproxy_webrtc_port,
                    ssh_obfuscated_inproxy_webrtc_port,
                    ssh_obfuscated_quic_inproxy_webrtc_port,
                    ssh_obfuscated_key,
                    shadowsocks_key,
                    alternate_ssh_obfuscated_ports,
                    osl_ids,
                    osl_discovery_date_range,
                    configuration_version,
                    light_tls_ssh_port,
                    light_quic_ssh_port)

    def export_host_and_server(self, host_id_list):

        exp_entry = list()

        for host_id in host_id_list:
            host = self.__hosts[host_id]
            servers = [s for s in self.get_servers() if s.host_id == host.id]
            exp_servers_entry = list()

            exp_host = (host.id,
                        host.is_TCS,
                        host.TCS_type,
                        host.provider,
                        host.provider_id,
                        host.ip_address,
                        host.ssh_port,
                        host.ssh_username,
                        host.ssh_password,
                        host.ssh_host_key,
                        host.stats_ssh_username,
                        host.stats_ssh_password,
                        host.datacenter_name,
                        host.region,
                        host.ipmi_ip_address,
                        host.ipmi_username,
                        host.ipmi_password,
                        host.ipmi_vpn_profile_location,
                        host.server_entry_provider_id,
                        host.fronting_provider_id,
                        host.passthrough_address,
                        host.passthrough_version,
                        host.enable_gquic,
                        host.limit_quic_versions,
                        host.meek_server_port,
                        host.meek_server_obfuscated_key,
                        host.meek_server_fronting_domain,
                        host.meek_server_fronting_host,
                        host.alternate_meek_server_fronting_hosts,
                        host.meek_cookie_encryption_public_key,
                        host.meek_cookie_encryption_private_key,
                        host.tactics_request_public_key,
                        host.tactics_request_private_key,
                        host.tactics_request_obfuscated_key,
                        host.inproxy_broker_session_private_key,
                        host.inproxy_broker_public_key,
                        host.inproxy_broker_obfuscation_root_secret,
                        host.inproxy_server_session_private_key,
                        host.inproxy_server_public_key,
                        host.inproxy_server_obfuscation_root_secret,
                        host.is_inproxy,
                        host.inproxy_proxy_session_private_key,
                        host.inproxy_proxy_public_key,
                        host.run_packet_manipulator,
                        host.mtls_client_key,
                        host.mtls_client_cert,
                        host.light_certificate,
                        host.light_private_key,
                        host.light_root_obfuscation_secret,
                        host.light_passthrough_address)
            for server in servers:
                exp_server = (server.id,
                                server.host_id,
                                server.ip_address,
                                server.egress_ip_address,
                                server.internal_ip_address,
                                server.propagation_channel_id,
                                server.is_embedded,
                                server.is_permanent,
                                server.discovery_date_range,
                                server.capabilities,
                                server.web_server_port,
                                server.web_server_secret,
                                server.web_server_certificate,
                                server.web_server_private_key,
                                server.ssh_port,
                                server.ssh_username,
                                server.ssh_password,
                                server.ssh_host_key,
                                server.TCS_ssh_private_key,
                                server.ssh_obfuscated_port,
                                server.ssh_obfuscated_quic_port,
                                server.ssh_obfuscated_tls_port,
                                server.ssh_obfuscated_shadowsocks_port,
                                server.ssh_obfuscated_tapdance_port,
                                server.ssh_obfuscated_conjure_port,
                                server.ssh_inproxy_webrtc_port,
                                server.ssh_obfuscated_inproxy_webrtc_port,
                                server.ssh_obfuscated_quic_inproxy_webrtc_port,
                                server.ssh_obfuscated_key,
                                server.shadowsocks_key,
                                server.alternate_ssh_obfuscated_ports,
                                server.osl_ids,
                                server.osl_discovery_date_range,
                                server.configuration_version,
                                server.light_tls_ssh_port,
                                server.light_quic_ssh_port)
                exp_servers_entry.append(exp_server)

            exp_entry.append([exp_host, exp_servers_entry])

        with open("entries.txt", 'ab') as export_file:
            pickle.dump(exp_entry, export_file, protocol=2)

    def import_host_and_server(self):

        assert(self.is_locked)

        host_id_list = list()
        with open("entries.txt", "rb") as import_file:
            entries_list = pickle.load(import_file)

            for imp_entry in entries_list:

                host = Host(*imp_entry[0])
                assert(host.id not in self.__hosts)
                self.__hosts[host.id] = host
                host_id_list.append(host.id)

                for imp_server in imp_entry[1]:
                    server = Server(*imp_server)
                    assert(server.id not in self.__servers)
                    self.__servers[server.id] = server

        return host_id_list

    # obsolete
    def import_host(self, id, is_TCS, TCS_type, provider, provider_id, ip_address, ssh_port, ssh_username, ssh_password, ssh_host_key,
                    stats_ssh_username, stats_ssh_password):
        assert(self.is_locked)
        host = Host(
                id,
                is_TCS,
                TCS_type,
                provider,
                provider_id,
                ip_address,
                ssh_port,
                ssh_username,
                ssh_password,
                ssh_host_key,
                stats_ssh_username,
                stats_ssh_password)

        assert(host.id not in self.__hosts)
        self.__hosts[host.id] = host

    # obsolete
    def import_server(self, server_id, host_id, ip_address, egress_ip_address, internal_ip_address,
                      propagation_channel_id, is_embedded, is_permanent, discovery_date_range, capabilities, web_server_port,
                      web_server_secret, web_server_certificate, web_server_private_key, ssh_port, ssh_username,
                      ssh_password, ssh_host_key):
        assert(self.is_locked)
        server = Server(
                    server_id,
                    host_id,
                    ip_address,
                    egress_ip_address,
                    internal_ip_address,
                    propagation_channel_id,
                    is_embedded,
                    is_permanent,
                    discovery_date_range,
                    capabilities,
                    web_server_port,
                    web_server_secret,
                    web_server_certificate,
                    web_server_private_key,
                    ssh_port,
                    ssh_username,
                    ssh_password,
                    ssh_host_key,
                    None)

        assert(server.id not in self.__servers)
        self.__servers[server.id] = server

    def __disable_host(self, host_id):
        assert(self.is_locked)
        host = self.__hosts[host_id]
        servers = [s for s in self.__servers.values() if s.host_id == host_id]
        # Prevent users from establishing new connections to this host,
        # while allowing existing connections to be maintained.
        for server in servers:
            server.capabilities['handshake'] = False
            server.capabilities['SSH'] = False
            server.capabilities['OSSH'] = False
            server.capabilities['QUIC'] = False
            server.capabilities['TLS'] = False
            server.capabilities['SHADOWSOCKS'] = False
            server.capabilities['UNFRONTED-MEEK'] = False
            server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] = False
            server.capabilities['FRONTED-MEEK'] = False
            server.capabilities['FRONTED-MEEK-QUIC'] = False

        if host.is_TCS:
            psi_ops_install.install_TCS_psi_limit_load(host, disable_permanently=True)
        else:
            psi_ops_install.install_firewall_rules(host, servers, None, self.__ssh_ip_address_whitelist, None, plugins, False) # No need to update the malware blacklist
        # NOTE: caller is responsible for saving now
        #self.save()

    def __count_users_on_host(self, host_id):
        host = self.__hosts[host_id]
        if host.is_TCS:
            return int(self.run_command_on_host(host,
                'tac /var/log/psiphond/psiphond.log | grep -m1 \\"establish_tunnels\\": | python -c \'import sys, json; print (json.loads(sys.stdin.read())["ALL"]["established_clients"])\''))
        else:
            vpn_users = int(self.run_command_on_host(host,
                                                 'ifconfig | grep ppp | wc -l'))
            ssh_users = int(self.run_command_on_host(host,
                                                 'ps ax | grep ssh | grep psiphon | wc -l')) / 2
            return int(vpn_users + ssh_users)

    def __check_host_is_accepting_tunnels(self, host_id):
        host = self.__hosts[host_id]
        if host.is_TCS:
            return 'True' == self.run_command_on_host(host,
                'tac /var/log/psiphond/psiphond.log | grep -m1 \\"establish_tunnels\\": | python -c \'import sys, json; print (json.loads(sys.stdin.read())["establish_tunnels"])\'').strip()
        else:
            raise Exception("not implemented")

    def __upgrade_host_datacenter_names(self):
        #TODO: need to upgrade this function to use new APIv4
        if self.__linode_account.api_key:
            linode_datacenter_names = psi_linode.get_datacenter_names(self.__linode_account)
            for host in self.__hosts.values():
                if host.provider.lower() == 'linode':
                    host.datacenter_name = str(linode_datacenter_names[host.provider_id])
                else:
                    host.datacenter_name = str(host.provider)

    def __prune_servers(self, servers):
        removal_threshold = 10
        disable_threshold = 35
        # Safety limit: disable at most this percent of the hosts passed in.
        # Hosts over the limit stay candidates and are considered next run.
        # Removals are not limited.
        max_disable_percent = 4
        users_on_hosts = {}
        hosts_disabled = set()
        hosts_failed = set()

        # Step 1: count users on each candidate host, in parallel. Nothing is
        # changed yet. A host can have more than one server, so de-dupe.
        host_ids = list(set(server.host_id for server in servers))

        def _count_users(host_id):
            try:
                users_on_hosts[host_id] = self.__count_users_on_host(host_id)
            except:
                hosts_failed.add(host_id)

        pool = ThreadPool(100)
        pool.map(_count_users, host_ids)

        hosts_to_remove = [host_id for host_id, users in users_on_hosts.items()
                           if users <= removal_threshold]
        hosts_to_disable = [host_id for host_id, users in users_on_hosts.items()
                            if removal_threshold < users < disable_threshold]

        # Step 2: apply the limit, disabling the least-used hosts first.
        # Round up, so short lists can still disable at least one host.
        max_to_disable = (len(host_ids) * max_disable_percent + 99) // 100
        if len(hosts_to_disable) > max_to_disable:
            hosts_to_disable.sort(key=lambda host_id: users_on_hosts[host_id])
            sys.stderr.write('Prune disable limit reached: disabling %d of %d candidate hosts (%d%% of %d)\n' %
                             (max_to_disable, len(hosts_to_disable), max_disable_percent, len(host_ids)))
            hosts_to_disable = hosts_to_disable[:max_to_disable]

        def _disable_host(host_id):
            try:
                self.__disable_host(host_id)
                hosts_disabled.add(host_id)
            except:
                hosts_failed.add(host_id)

        pool.map(_disable_host, hosts_to_disable)
        pool.close()
        pool.join()

        number_removed = 0
        for host_id in hosts_to_remove:
            self.remove_host(host_id)
            number_removed += 1

        for host_id in hosts_failed:
            sys.stderr.write('Failure when checking host for pruning: %s\n' % (host_id))

        return number_removed, len(hosts_disabled)

    def prune_propagation_channel_servers(self, propagation_channel_name,
                                          max_osl_discovery_server_age_in_days=None,
                                          max_discovery_server_age_in_days=None,
                                          max_propagation_server_age_in_days=None):
        assert(self.is_locked)

        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        now = datetime.datetime.now()
        today = datetime.datetime(now.year, now.month, now.day)

        # Remove old servers with low activity
        number_removed = 0
        number_disabled = 0

        if max_osl_discovery_server_age_in_days == None:
            max_osl_discovery_server_age_in_days = propagation_channel.max_osl_discovery_server_age_in_days
        if max_osl_discovery_server_age_in_days > 0:
            old_osl_discovery_servers = [server for server in self.__servers.values()
                if server.propagation_channel_id == propagation_channel.id
                and server.osl_discovery_date_range
                and server.osl_discovery_date_range[1] < (today - datetime.timedelta(days=max_osl_discovery_server_age_in_days))
                and self.__hosts[server.host_id].provider in providers]
            removed, disabled = self.__prune_servers(old_osl_discovery_servers)
            number_removed += removed
            number_disabled += disabled

        if max_discovery_server_age_in_days == None:
            max_discovery_server_age_in_days = propagation_channel.max_discovery_server_age_in_days
        if max_discovery_server_age_in_days > 0:
            old_discovery_servers = [server for server in self.__servers.values()
                if server.propagation_channel_id == propagation_channel.id
                and server.discovery_date_range
                and server.discovery_date_range[1] < (today - datetime.timedelta(days=max_discovery_server_age_in_days))
                and self.__hosts[server.host_id].provider in providers]
            removed, disabled = self.__prune_servers(old_discovery_servers)
            number_removed += removed
            number_disabled += disabled

        if max_propagation_server_age_in_days == None:
            max_propagation_server_age_in_days = propagation_channel.max_propagation_server_age_in_days
        if max_propagation_server_age_in_days > 0:
            old_propagation_servers = [server for server in self.__servers.values()
                if server.propagation_channel_id == propagation_channel.id
                and not server.osl_discovery_date_range
                and not server.discovery_date_range
                and not server.is_embedded
                and server.logs[0][0] < (today - datetime.timedelta(days=max_propagation_server_age_in_days))
                and self.__hosts[server.host_id].provider in providers]
            removed, disabled = self.__prune_servers(old_propagation_servers)
            number_removed += removed
            number_disabled += disabled

        # This deploy will update the stats server, so it doesn't try to pull stats from
        # hosts that no longer exist
        # NOTE: This will also call save() only if a host has been removed and
        # __deploy_stats_config_required is set. If hosts have only been disabled, a save()
        # might not occur.
        # NEW: caller is responsible for deploy(), to reduce the number of save()'s when
        # this is called in a loop.
        #self.deploy()

        if number_removed > 0 or number_disabled > 0:
            self.save()

        return number_removed, number_disabled

    def replace_propagation_channel_servers(self, propagation_channel_name,
                                            new_osl_discovery_servers_count=None,
                                            new_discovery_servers_count=None,
                                            new_propagation_servers_count=None):
        assert(self.is_locked)

        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        now = datetime.datetime.now()
        today = datetime.datetime(now.year, now.month, now.day)
        tomorrow = today + datetime.timedelta(days=1)

        # Use a default 7 day discovery date range.
        new_discovery_date_range = (tomorrow, tomorrow + datetime.timedelta(days=7))
        # Use a default 15 day osl discovery date range.
        new_osl_discovery_date_range = (today, today + datetime.timedelta(days=15))

        if new_osl_discovery_servers_count == None:
            new_osl_discovery_servers_count = propagation_channel.new_osl_discovery_servers_count
        if new_discovery_servers_count == None:
            new_discovery_servers_count = propagation_channel.new_discovery_servers_count
        if new_propagation_servers_count == None:
            new_propagation_servers_count = propagation_channel.new_propagation_servers_count

        poolsize = 20
        def _launch_new_server(count):
            try:
                is_TCS = True
                time.sleep(random.randrange(poolsize))
                return self.launch_new_server(is_TCS, propagation_channel=propagation_channel)
            except:
                return None

        pool = ThreadPool(poolsize)
        new_servers = pool.map(_launch_new_server, [count for count in range(new_osl_discovery_servers_count + new_discovery_servers_count + new_propagation_servers_count)])

        failure = None

        if new_osl_discovery_servers_count > 0:
            try:
                self.add_servers(new_servers[:new_osl_discovery_servers_count], propagation_channel_name, new_osl_discovery_date_range, None, False)
            except Exception as ex:
                for line in traceback.format_exc().split('\n'):
                    print(line)
                failure = ex

        if new_discovery_servers_count > 0:
            try:
                self.add_servers(new_servers[new_osl_discovery_servers_count:new_osl_discovery_servers_count + new_discovery_servers_count], propagation_channel_name, None, new_discovery_date_range, False)
            except Exception as ex:
                for line in traceback.format_exc().split('\n'):
                    print(line)
                failure = ex

        if new_propagation_servers_count > 0:
            try:
                self.add_servers(new_servers[new_osl_discovery_servers_count + new_discovery_servers_count:], propagation_channel_name, None, None)
            except Exception as ex:
                for line in traceback.format_exc().split('\n'):
                    print(line)
                failure = ex

        if failure:
            raise failure

    def get_existing_server_ids(self):
        return [server.id for server in self.__servers.values()] + \
               [deleted_server.id for deleted_server in self.__deleted_servers.values()] + \
               [paused_server.id for paused_server in self.__paused_servers.values()]

    def add_server_to_host(self, host, new_servers):

        existing_servers = [server for server in self.get_servers() if server.host_id == host.id]
        servers_on_host = existing_servers + new_servers

        psi_ops_install.install_host(host, servers_on_host, self.get_existing_server_ids(), self.__TCS_psiphond_config_values, self.__ssh_ip_address_whitelist, self.__TCS_iptables_output_rules, plugins)
        host.log('install with new servers')

        assert(host.id in self.__hosts)

        for server in new_servers:
            assert(server.id not in self.__servers)
            self.__servers[server.id] = server
            # If the Host is TCS, the Server should have this capability
            if host.is_TCS:
                server.capabilities['ssh-api-requests'] = True

        psi_ops_deploy.deploy_data(
                            host,
                            self.__compartmentalize_data_for_host(host.id, host.is_TCS),
                            self.__TCS_traffic_rules_set,
                            self.__TCS_OSL_config,
                            self.__TCS_tactics_config_template,
                            self.__TCS_blocklist_csv)

        for server in servers_on_host:
            self.test_server(server.id, ['handshake'])

    def add_server_entry_provider_id_to_host(self, host):
        assert(host.provider != None)
        server_entry_provider_id_alias = host.provider.lower()

        if server_entry_provider_id_alias not in self.__server_entry_provider_id_aliases:
            self.__server_entry_provider_id_aliases[server_entry_provider_id_alias] = self.__generate_id()

        host.server_entry_provider_id = self.__server_entry_provider_id_aliases[server_entry_provider_id_alias]

    def setup_fronted_inproxy_for_server(self, server_id, fronting_provider_alias, meek_server_fronting_domain, meek_server_fronting_host):
        server = self.__servers[server_id]
        host = self.__hosts[server.host_id]
        assert(host.meek_server_port == None or host.meek_server_port != 443)

        host.fronting_provider_id = self.__fronting_provider_id_aliases[fronting_provider_alias]

        server.capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH'] = True
        host.meek_server_fronting_domain = meek_server_fronting_domain
        host.meek_server_fronting_host = meek_server_fronting_host
        self.setup_meek_parameters_for_host(host, None)

        self.install_meek_for_host(host)

    def create_light_dial_authorization_signing_key_pair(self):
        # Run once: a new key pair invalidates deployed dial authorizations.
        assert(self.__light_dial_authorization_signing_key_pair is None)
        private_key = ed25519.Ed25519PrivateKey.generate()
        seed = private_key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        public_key = private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        # Go ed25519.PrivateKey encoding: seed followed by public key.
        self.__light_dial_authorization_signing_key_pair = (
            base64.b64encode(public_key).decode(),
            base64.b64encode(seed + public_key).decode())

    def get_light_dial_authorization_public_key(self):
        if self.__light_dial_authorization_signing_key_pair is None:
            return None
        return self.__light_dial_authorization_signing_key_pair[0]

    def setup_light_for_server(self, server_id, light_tls_ssh_port=None, light_quic_ssh_port=None):
        # Enables the Light TLS and/or QUIC listener on a TCS server.
        server = self.__servers[server_id]
        host = self.__hosts[server.host_id]
        assert(host.is_TCS)
        assert(light_tls_ssh_port or light_quic_ssh_port)
        assert(self.__light_dial_authorization_signing_key_pair is not None)

        light_listeners = (psi_ops_deploy.LIGHT_TLS_LISTENER_TUNNEL_PROTOCOL, psi_ops_deploy.LIGHT_QUIC_LISTENER_TUNNEL_PROTOCOL)
        other_ports = [(protocol, port) for protocol, port in psi_ops_deploy.get_supported_protocol_ports(host, server).items() if protocol not in light_listeners]
        used_udp_ports = set([int(port) for protocol, port in other_ports if 'QUIC' in protocol])
        used_tcp_ports = set([int(port) for protocol, port in other_ports if 'QUIC' not in protocol])
        if server.capabilities['handshake']:
            used_tcp_ports.add(int(server.web_server_port))

        if light_tls_ssh_port:
            light_tls_ssh_port = int(light_tls_ssh_port)
            assert(light_tls_ssh_port not in used_tcp_ports)
            assert(light_tls_ssh_port != int(host.ssh_port))
            assert(len(self.__passthrough_addresses) > 0)
            host.light_passthrough_address = random.choice(self.__passthrough_addresses) + ':' + str(light_tls_ssh_port)
            server.light_tls_ssh_port = light_tls_ssh_port
            for capability in psi_ops_deploy.LIGHT_TLS_EGRESS_TUNNEL_PROTOCOLS:
                server.capabilities[capability] = True

        if light_quic_ssh_port:
            light_quic_ssh_port = int(light_quic_ssh_port)
            assert(light_quic_ssh_port not in used_udp_ports)
            server.light_quic_ssh_port = light_quic_ssh_port
            for capability in psi_ops_deploy.LIGHT_QUIC_EGRESS_TUNNEL_PROTOCOLS:
                server.capabilities[capability] = True

        if not host.light_certificate:
            host.light_certificate, host.light_private_key = psi_ops_install.generate_self_signed_certificate()
        if not host.light_root_obfuscation_secret:
            host.light_root_obfuscation_secret = binascii.hexlify(os.urandom(LIGHT_ROOT_OBFUSCATION_SECRET_SIZE)).decode()

        # Server entry changed.
        server.configuration_version += 1

        self.install_meek_for_host(host)

    def setup_fronting_for_server(self, server_id, fronting_provider_alias, meek_server_fronting_domain, meek_server_fronting_host):
        server = self.__servers[server_id]
        host = self.__hosts[server.host_id]
        assert(host.meek_server_port == None)

        host.fronting_provider_id = self.__fronting_provider_id_aliases[fronting_provider_alias]

        server.capabilities['FRONTED-MEEK'] = True
        host.meek_server_fronting_domain = meek_server_fronting_domain
        host.meek_server_fronting_host = meek_server_fronting_host
        self.setup_meek_parameters_for_host(host, 443)

        server.capabilities['FRONTED-MEEK-TACTICS'] = True
        if not host.tactics_request_public_key or not host.tactics_request_private_key:
            public_key, private_key = self.generate_nacl_keypair()
            host.tactics_request_public_key = public_key
            host.tactics_request_private_key = private_key
        if not host.tactics_request_obfuscated_key:
            host.tactics_request_obfuscated_key = self.generate_obfuscated_key(base64_encode=True)

        self.install_meek_for_host(host)

    def setup_unfronted_meek_for_server(self, server_id):
        server = self.__servers[server_id]
        host = self.__hosts[server.host_id]
        assert(host.meek_server_port == None)

        server.capabilities['handshake'] = False
        server.capabilities['VPN'] = False
        server.capabilities['SSH'] = False
        server.capabilities['OSSH'] = False
        server.capabilities['FRONTED-MEEK'] = False
        server.capabilities['UNFRONTED-MEEK'] = True
        self.setup_meek_parameters_for_host(host, 80)
        self.install_meek_for_host(host)

    def setup_unfronted_meek_session_ticket_for_server(self, server_id):
        server = self.__servers[server_id]
        host = self.__hosts[server.host_id]
        assert(host.meek_server_port == None)
        assert(host.is_TCS)

        server.capabilities['handshake'] = False
        server.capabilities['VPN'] = False
        server.capabilities['SSH'] = False
        server.capabilities['OSSH'] = False
        server.capabilities['FRONTED-MEEK'] = False
        server.capabilities['UNFRONTED-MEEK'] = False
        server.capabilities['UNFRONTED-MEEK-SESSION-TICKET'] = True
        self.setup_meek_parameters_for_host(host, 443)
        self.install_meek_for_host(host)

    def generate_obfuscated_key(self, base64_encode=False):
        obfuscated_key = os.urandom(psi_ops_install.SSH_OBFUSCATED_KEY_BYTE_LENGTH)
        return base64.b64encode(obfuscated_key).decode() if base64_encode else binascii.hexlify(obfuscated_key).decode()

    def generate_nacl_keypair(self):
        keygenerator_binary = 'keygenerator.exe'
        if os.name == 'posix':
            keygenerator_binary = 'keygenerator'
        keypair = json.loads(subprocess.Popen([os.path.join('.', keygenerator_binary)], stdout=subprocess.PIPE).communicate()[0])
        return keypair['publicKey'], keypair['privateKey']

    def setup_meek_parameters_for_host(self, host, meek_server_port):
        if (meek_server_port):
            assert(host.meek_server_port == None)
            host.meek_server_port = meek_server_port
        if not host.meek_server_obfuscated_key:
            host.meek_server_obfuscated_key = self.generate_obfuscated_key()
        if not host.meek_cookie_encryption_public_key or not host.meek_cookie_encryption_private_key:
            public_key, private_key = self.generate_nacl_keypair()
            host.meek_cookie_encryption_public_key = public_key
            host.meek_cookie_encryption_private_key = private_key

    def install_meek_for_host(self, host):
        servers = [s for s in self.__servers.values() if s.host_id == host.id]
        psi_ops_install.install_firewall_rules(host, servers, self.__TCS_psiphond_config_values, self.__ssh_ip_address_whitelist, self.__TCS_iptables_output_rules, plugins, False) # No need to update the malware blacklist
        psi_ops_install.install_psi_limit_load(host, servers)
        psi_ops_deploy.deploy_implementation(
                            host,
                            servers,
                            self.__get_own_encoded_server_entries_for_host(host.id),
                            self.__server_entry_signing_key_pair[0],
                            self.__discovery_strategy_value_hmac_key,
                            self.__dsl_server_ca_cert,
                            plugins,
                            self.__TCS_psiphond_config_values)
        psi_ops_deploy.deploy_data(
                            host,
                            self.__compartmentalize_data_for_host(host.id, host.is_TCS),
                            self.__TCS_traffic_rules_set,
                            self.__TCS_OSL_config,
                            self.__TCS_tactics_config_template,
                            self.__TCS_blocklist_csv)

    def setup_server_install(self, host, servers):
        existing_server_ids = None
        for server in servers:
            if server.id is None:
                existing_server_ids = self.get_existing_server_ids()
                break

        # Install Psiphon 3 and generate configuration values
        psi_ops_install.install_host(host, servers, existing_server_ids, self.__TCS_psiphond_config_values, self.__ssh_ip_address_whitelist, self.__TCS_iptables_output_rules, plugins)
        host.log('install')
        psi_ops_install.change_weekly_crontab_runday(host, None)
        # Update database

        # Add new server (we also add a host; here, the host and server are
        # one-to-one, but legacy networks have many servers per host and we
        # retain support for this in the data model and general functionality)
        # Note: this must be done before deploy_data otherwise the deployed
        # data will not include this host and server
        assert(host.id not in self.__hosts)
        self.__hosts[host.id] = host

        for server in servers:
            assert(server.id not in self.__servers)
            self.__servers[server.id] = server
            # If the Host is TCS, the Server should have this capability
            if host.is_TCS:
                server.capabilities['ssh-api-requests'] = True

    def setup_server_deploy(self, host, servers, TCS_data):
        # Deploy will upload web server source database data and client builds
        # (Only deploying for the new host, not broadcasting info yet...)
        psi_ops_deploy.deploy_implementation(
                            host,
                            servers,
                            self.__get_own_encoded_server_entries_for_host(host.id),
                            self.__server_entry_signing_key_pair[0],
                            self.__discovery_strategy_value_hmac_key,
                            self.__dsl_server_ca_cert,
                            plugins,
                            self.__TCS_psiphond_config_values)
        psi_ops_deploy.deploy_geoip_database_autoupdates(host)
        psi_ops_deploy.deploy_data(
                            host,
                            TCS_data if host.is_TCS else self.__compartmentalize_data_for_host(host.id, host.is_TCS),
                            self.__TCS_traffic_rules_set,
                            self.__TCS_OSL_config,
                            self.__TCS_tactics_config_template,
                            self.__TCS_blocklist_csv)
        psi_ops_deploy.deploy_routes(host)
        self.run_command_on_host(host, 'shutdown -r 10')
        host.log('initial deployment')

    def launch_new_server(self, is_TCS, provider=None, multi_ip=True, propagation_channel=None):
        if provider == None:
            provider_ranks = self.__get_provider_ranks_for_propagation_channel(propagation_channel)
            provider = self._weighted_random_choice(provider_ranks).provider

        if provider.lower() in providers:
            provider_controller = globals()["psi_{}".format(provider.lower())]
            provider_account = vars(self)["_PsiphonNetwork__{}_account".format(provider.lower())]
            provider_launch_new_server = provider_controller.launch_new_server
        else:
            raise ValueError('bad provider value: %s' % provider)

        print('starting %s process (up to 20 minutes)...' % provider)

        # Create a new cloud VPS
        def provider_launch_new_server_with_retries(is_TCS):
            raised_exception = None
            for _ in range(3):
                try:
                    return provider_launch_new_server(provider_account, is_TCS, plugins, multi_ip)
                except Exception as ex:
                    print(str(ex))
                    raised_exception = ex
            raise raised_exception

        server_info = provider_launch_new_server_with_retries(is_TCS)
        return server_info[0:3] + (provider.lower(),) + server_info[4:]

    def add_servers(self, server_infos, propagation_channel_name, osl_discovery_date_range, discovery_date_range, replace_others=True, server_capabilities=None, manual_deploy=False):
        if manual_deploy != True:
            assert(self.is_locked)

        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)

        # Embedded servers (aka "propagation servers") are embedded in client
        # builds, where as discovery servers are only revealed when clients
        # connect to a server.
        is_embedded_server = (osl_discovery_date_range is None and discovery_date_range is None)

        # The following changes will be saved if at least one server is successfully added

        if replace_others:
            # If we are creating new propagation servers, stop embedding the old ones
            # (they are still active, but not embedded in builds or discovered)
            # NEW: don't replace servers marked with is_permanent
            if is_embedded_server:
                for old_server in self.__servers.values():
                    if (old_server.propagation_channel_id == propagation_channel.id and
                        old_server.is_embedded and
                        not old_server.is_permanent):
                        old_server.is_embedded = False
                        old_server.log('unembedded')
            # If we are creating new discovery servers, stop discovering existing ones
            elif discovery_date_range:
                self.__replace_propagation_channel_discovery_servers(propagation_channel.id)
            else:
                raise Exception("not implemented")

        osl_ids = None
        if osl_discovery_date_range:
            osl_propagation_channel_ids, osl_ids = self.get_current_propagation_channel_and_osl_ids_for_scheme(0)
            for channel_id in osl_propagation_channel_ids:
                self.__deploy_pave_osls_required_for_propagation_channels.add(channel_id)

        if discovery_date_range:
            self.__deploy_data_required_for_all = True

        self.__deploy_stats_config_required = True

        # Unless the node is reserved for discovery, release it through
        # the campaigns associated with the propagation channel
        # TODO: recover from partially complete state...
        if is_embedded_server:
            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    if campaign.propagation_channel_id == propagation_channel.id:
                        # Only schedule Android builds when new servers are created
                        for platform in [CLIENT_PLATFORM_ANDROID]:
                            self.__deploy_builds_required_for_campaigns[platform].add(
                                    (campaign.propagation_channel_id, sponsor.id))
                        # Don't log this, too much noise
                        #campaign.log('marked for build and publish (new embedded server)')

        new_server_error = ''
        existing_server_ids = self.get_existing_server_ids()
        hosts_and_servers_to_deploy = []
        for new_server_number in range(len(server_infos)):
            server_info = server_infos[new_server_number]
            if type(server_info) != tuple:
                continue

            sys.stderr.write('[add_servers] Working on server (' + \
                str(new_server_number+1) + '/' + str(len(server_infos)) + '): ' + \
                ' host_id: ' + server_info[0] + \
                ' provider: ' + server_info[3] + \
                ' internal_id: ' + str(server_info[4]) + '\n')
            internal_ip = server_info[-1]
            egress_ip = server_info[-2]
            host = Host(*server_info[:-2])

            if not host.region:
                new_server_error += "Empty host region\n"
                continue

            if host.id in self.__hosts:
                new_server_error += "Duplicate host id\n"
                continue

            self.add_server_entry_provider_id_to_host(host)
            host.mtls_client_key, host.mtls_client_cert = psi_ops_mtls_tools.generate_host_client_credentials(
                *self.__get_mtls_ca_key_pair(), host.id)

            # NOTE: jsonpickle will serialize references to discovery_date_range, which can't be
            # resolved when unpickling, if discovery_date_range is used directly.
            # So create a copy instead.
            discovery = self.__copy_date_range(discovery_date_range) if discovery_date_range else None
            osl_discovery = self.__copy_date_range(osl_discovery_date_range) if osl_discovery_date_range else None

            ssh_port = '22'
            assert(self.__standard_ossh_ports)
            ossh_port = random.choice(list(self.__standard_ossh_ports))
            capabilities = ServerCapabilities()

            if server_capabilities:
                capabilities = copy_server_capabilities(server_capabilities)
            elif discovery or osl_discovery:
                # Discovery servers will either be OSSH-only or UNFRONTED-MEEK-only
                capabilities['handshake'] = False
                capabilities['VPN'] = False
                if random.random() < 0.5:
                    capabilities['SSH'] = False
                if random.random() < 0.5:
                    capabilities['OSSH'] = False
                    capabilities['UNFRONTED-MEEK'] = True
            elif new_server_number % 4 == 1:
                # We would like every other new propagation server created to be somewhat obfuscated
                capabilities['handshake'] = False
                capabilities['VPN'] = False
                capabilities['SSH'] = False
                ossh_ports = list(range(1,1023))
                ossh_ports.remove(15)
                ossh_ports.remove(25)
                ossh_ports.remove(80)
                ossh_ports.remove(135)
                ossh_ports.remove(136)
                ossh_ports.remove(137)
                ossh_ports.remove(138)
                ossh_ports.remove(139)
                ossh_ports.remove(515)
                ossh_ports.remove(593)
                ossh_port = random.choice(ossh_ports)
            else:
                # Regular propagation servers also have UNFRONTED-MEEK
                capabilities['UNFRONTED-MEEK'] = True
                if random.random() < 0.33:
                    host.run_packet_manipulator = True

            if capabilities['UNFRONTED-MEEK']:
                random_number = random.random()
                if random_number < 0.33:
                    self.setup_meek_parameters_for_host(host, 80)
                elif random_number < 0.66:
                    ossh_port = random.choice([53, 554])
                    assert(host.is_TCS)
                    capabilities['UNFRONTED-MEEK'] = False
                    capabilities['TLS'] = True
                    if not host.meek_server_obfuscated_key:
                        host.meek_server_obfuscated_key = self.generate_obfuscated_key()
                elif random_number < 0.83:
                    ossh_port = random.choice([53, 554])
                    self.setup_meek_parameters_for_host(host, 443)
                else:
                    ossh_port = random.choice([53, 554])
                    assert(host.is_TCS)
                    capabilities['UNFRONTED-MEEK'] = False
                    capabilities['UNFRONTED-MEEK-SESSION-TICKET'] = True
                    self.setup_meek_parameters_for_host(host, 443)

            # All and only TCS servers support SSH API requests
            capabilities['ssh-api-requests'] = host.is_TCS

            # TCS servers do not support VPN
            if host.is_TCS:
                capabilities['handshake'] = False
                capabilities['VPN'] = False

            tls_port = None
            if capabilities['TLS']:
                tls_port = 443

            quic_port = ossh_port
            random_number = random.random()
            if random_number < 0.25:
                quic_port = 443
            elif random_number < 0.75:
                quic_port = 53
            elif quic_port in [68, 123] or random.random() < 0.1:
                quic_port = ssh_port

            if host.is_TCS:
                capabilities['QUIC'] = capabilities['OSSH']

                # When host.enable_gquic is False, __get_encoded_server_entry
                # will tweak the capability and render it as "QUICv1" instead
                # of "QUIC". This masks the capability from older clients so
                # that they don't attempt to dial the server using gQUIC
                # versions. Newer clients will recognize the tweaked
                # capability and only try QUICv1 QUIC versions.
                host.enable_gquic = random.random() > 0.75

                if ((capabilities['TLS'] and int(tls_port) == 443) or
                    (capabilities['UNFRONTED-MEEK-SESSION-TICKET'] and int(host.meek_server_port) == 443)) and not capabilities['OSSH'] and random.random() > 0.33:
                    capabilities['QUIC'] = True
                    quic_port = 443
                    host.passthrough_version = 2
                    host.enable_gquic = False
                    host.limit_quic_versions = ['QUICv1', 'RANDOMIZED-QUICv1']
                    host.run_packet_manipulator = False

            server = Server(
                        None,
                        host.id,
                        host.ip_address,
                        egress_ip if egress_ip else host.ip_address,
                        internal_ip if internal_ip else host.ip_address,
                        propagation_channel.id,
                        is_embedded_server,
                        False,
                        discovery,
                        capabilities,
                        str(random.randrange(8000, 9000)),
                        None,
                        None,
                        None,
                        ssh_port,
                        None,
                        None,
                        None,
                        None,
                        ossh_port,
                        quic_port,
                        tls_port,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        INITIAL_SERVER_CONFIGURATION_VERSION)

            server.osl_ids = list(osl_ids) if osl_ids else None
            server.osl_discovery_date_range = osl_discovery

            supports_passthrough = psi_ops_deploy.server_supports_passthrough(server, host)
            if supports_passthrough and len(self.__passthrough_addresses) > 0:
                host.passthrough_address = random.choice(self.__passthrough_addresses) + ':' + (str(tls_port) if capabilities['TLS'] else str(host.meek_server_port))
                if (capabilities['TLS'] or
                    (int(host.meek_server_port) == 443 and not host.passthrough_version and random.random() > 0.25)):
                    host.passthrough_version = 2

            server.id = psi_ops_install.generate_unique_server_id(existing_server_ids)
            existing_server_ids.append(server.id)
            hosts_and_servers_to_deploy.append((host, server))

        successfully_installed = set()
        failed_to_install = set()
        def _setup_server_install(params):
            try:
                self.setup_server_install(params[0], [params[1]])
                successfully_installed.add(params)
            except Exception as ex:
                failed_to_install.add(params)

        pool = ThreadPool(25)
        pool.map(_setup_server_install, hosts_and_servers_to_deploy)

        for params in failed_to_install:
            try:
                self.remove_host(params[0].id)
            except:
                pass

        successfully_deployed = set()
        failed_to_deploy = set()
        TCS_data = self.__compartmentalize_data_for_tcs()
        def _setup_server_deploy(params):
            try:
                self.setup_server_deploy(params[0], [params[1]], TCS_data)
                successfully_deployed.add(params)
            except Exception as ex:
                failed_to_deploy.add(params)

        pool.map(_setup_server_deploy, list(successfully_installed))

        for params in failed_to_deploy:
            self.remove_host(params[0].id)

        if successfully_deployed and (manual_deploy != True):
            self.save()

        if new_server_error:
            raise Exception(new_server_error)

        # The save() above ensures new server configuration is saved to CMS before deploying new
        # server info to the network

        # This deploy will broadcast server info, propagate builds, and update
        # the stats and email server
        # NEW: deploy() is called by another process
        #self.deploy()

    def remove_hosts_from_providers(self):
        assert(self.is_locked)

        params_list = []
        need_to_save = False
        for host in self.__hosts_to_remove_from_providers.copy():
            # Only hosts that can be removed via an API are removed here.
            # Others must be manually removed.
            provider_remove_host = None
            if host.provider in providers:
                provider_controller = globals()["psi_{}".format(host.provider)]
                provider_account = vars(self)["_PsiphonNetwork__{}_account".format(host.provider)]
                provider_remove_host = provider_controller.remove_server
            if provider_remove_host:
                params_list.append((provider_remove_host, provider_account, host))
                self.__hosts_to_remove_from_providers.remove(host)
                need_to_save = True
                # It is safe to call provider_remove_host() for a host that has
                # already been removed, so there is no need to save() yet.

        poolsize = 20
        @psi_ops_deploy.retry_decorator_returning_exception
        def remove_host_from_provider(params):
            provider_remove_host = params[0]
            provider_account = params[1]
            host = params[2]
            # avoid hitting API rate-limits
            time.sleep(random.randrange(poolsize))
            # Remove the actual host through the provider's API
            provider_remove_host(provider_account, host.provider_id)

        pool = ThreadPool(poolsize)
        results = pool.map(remove_host_from_provider, params_list)
        
        # special case: clean up digitalocean floating IPs no longer associated with a droplet
        server_ips = self.get_provider_server_ips('digitalocean')
        psi_digitalocean.remove_orphan_ips(self.__digitalocean_account, server_ips)

        for result in results:
            if result:
                raise result

        if need_to_save:
            self.save()

    def remove_host(self, host_id):
        assert(self.is_locked)
        host = self.__hosts[host_id]
        host_copy = Host(
                        host.id,
                        host.is_TCS,
                        host.TCS_type,
                        host.provider,
                        host.provider_id,
                        host.ip_address,
                        host.ssh_port,
                        host.ssh_username,
                        host.ssh_password,
                        host.ssh_host_key,
                        host.stats_ssh_username,
                        host.stats_ssh_password,
                        host.datacenter_name,
                        host.region,
                        host.ipmi_ip_address,
                        host.ipmi_username,
                        host.ipmi_password,
                        host.ipmi_vpn_profile_location,
                        host.server_entry_provider_id,
                        host.fronting_provider_id,
                        host.passthrough_address,
                        host.passthrough_version,
                        host.enable_gquic,
                        host.limit_quic_versions,
                        host.meek_server_port,
                        host.meek_server_obfuscated_key,
                        host.meek_server_fronting_domain,
                        host.meek_server_fronting_host,
                        host.alternate_meek_server_fronting_hosts,
                        host.meek_cookie_encryption_public_key,
                        host.meek_cookie_encryption_private_key,
                        host.tactics_request_public_key,
                        host.tactics_request_private_key,
                        host.tactics_request_obfuscated_key,
                        host.inproxy_broker_session_private_key,
                        host.inproxy_broker_public_key,
                        host.inproxy_broker_obfuscation_root_secret,
                        host.inproxy_server_session_private_key,
                        host.inproxy_server_public_key,
                        host.inproxy_server_obfuscation_root_secret,
                        host.is_inproxy,
                        host.inproxy_proxy_session_private_key,
                        host.inproxy_proxy_public_key,
                        host.run_packet_manipulator,
                        host.mtls_client_key,
                        host.mtls_client_cert,
                        host.light_certificate,
                        host.light_private_key,
                        host.light_root_obfuscation_secret,
                        host.light_passthrough_address)
        self.__hosts_to_remove_from_providers.add(host_copy)

        # Mark host and its servers as deleted in the database. We keep the
        # records around for historical info and to ensure we never recycle
        # server IDs
        server_ids_on_host = []
        for server in self.__servers.values():
            if server.host_id == host.id:
                server_ids_on_host.append(server.id)
        for server_id in server_ids_on_host:
            assert(server_id not in self.__deleted_servers)
            deleted_server = self.__servers.pop(server_id)
            # Clear some unneeded data that might be contributing to a MemoryError
            deleted_server.web_server_certificate = None
            deleted_server.web_server_secret = None
            deleted_server.web_server_private_key = None
            deleted_server.ssh_password = None
            deleted_server.ssh_host_key = None
            deleted_server.ssh_obfuscated_key = None
            deleted_server.shadowsocks_key = None
            deleted_server.TCS_ssh_private_key = None
            # Add deleted log to deleted server
            deleted_server.log("deleted")
            self.__deleted_servers[server_id] = deleted_server
        # We don't assign host IDs and can't guarentee uniqueness, so not
        # archiving deleted host keyed by ID.
        deleted_host = self.__hosts.pop(host.id)
        # Don't archive "deploy" logs.  They are noisy, and may contribute to
        # a MemoryError we have observed when serializing the PsiphonNetwork object
        for log in copy.copy(deleted_host.logs):
            if 'deploy' in log[1]:
                deleted_host.logs.remove(log)
        # Add deleted log to deleted host
        deleted_host.log("deleted")
        self.__deleted_hosts.append(deleted_host)

        # Clear flags that include this host id.  Update stats config.
        if host.id in self.__deploy_implementation_required_for_hosts:
            self.__deploy_implementation_required_for_hosts.remove(host.id)
        self.__deploy_stats_config_required = True
        # NOTE: If host was currently discoverable or will be in the future,
        #       host data should be updated.
        # NOTE: If host was currently embedded, new campaign builds are needed.

        # NOTE: caller is responsible for saving now
        #self.save()

    def pause_host(self, host_id, pause_server_id='all'):
        assert(self.is_locked)
        host = self.__hosts[host_id]

        server_ids_on_host = []
        for server in self.__servers.values():
            if server.host_id == host.id and pause_server_id == server.id:
                server_ids_on_host.append(server.id)
                break
            elif server.host_id == host.id and pause_server_id == 'all':
                server_ids_on_host.append(server.id)
        for server_id in server_ids_on_host:
            assert(server_id not in self.__paused_servers)
            paused_server = self.__servers.pop(server_id)
            paused_server.log("paused")
            self.__paused_servers[server_id] = paused_server
        
        if pause_server_id == 'all':
            paused_host = self.__hosts.pop(host.id)
            paused_host.log("paused")
            self.__paused_hosts[host.id] = paused_host
        else:
            paused_host = None
        
        if paused_host != None and host.id in self.__deploy_implementation_required_for_hosts:
            self.__deploy_implementation_required_for_hosts.remove(host.id)
        self.__deploy_stats_config_required = True
    
    def restore_paused_host(self, host_id):
        assert(self.is_locked)

        if host_id in self.__paused_hosts.keys():
            paused_host = self.__paused_hosts.pop(host_id)
        
        paused_servers = [self.__paused_servers[server_id] for server_id in self.__paused_servers.keys() if self.__paused_servers[server_id].host_id == host_id]

        if paused_host != None:
            for log in copy.copy(paused_host.logs):
                if 'paused' in log[1]:
                    paused_host.logs.remove(log)
            assert(paused_host not in self.__hosts)
            self.__hosts[paused_host.id] = paused_host

        if len(paused_servers) > 0:
            for paused_server in paused_servers:
                for log in copy.copy(paused_server.logs):
                    if 'paused' in log[1]:
                        paused_server.logs.remove(log)
                self.__servers[paused_server.id] = paused_server
                self.__paused_servers.pop(paused_server.id)
        
    def backup_and_restore_for_migrate(self, action, host):
        if type(host) == str:
            host = self.__hosts[host]

        if action == 'backup':
            ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)
            ssh.exec_command('tar czvf /root/etc.tar.gz /etc/*')
            ssh.get_file('/root/etc.tar.gz', './Migration/' + host.ip_address + '-etc.tar.gz')
        elif action == 'restore':
            if host.provider == 'digitalocean':
                ssh = psi_ssh.SSH(
                        host.ip_address, host.ssh_port,
                        host.ssh_username, None, None,
                        self.__digitalocean_account.base_rsa_private_key)
                ssh.exec_command('echo "root:%s" | chpasswd' % (host.ssh_password))
            elif host.provider == 'linode':
                ssh = psi_ssh.SSH(
                        host.ip_address, host.ssh_port,
                        host.ssh_username, host.ssh_password,
                        self.__linode_account.tcs_base_host_public_key)
            import shlex
            subprocess.Popen(shlex.split('mkdir ./Migration/' + host.ip_address))
            subprocess.Popen(shlex.split('tar xzvf ./Migration/' + host.ip_address + '-etc.tar.gz -C ./Migration/' + host.ip_address))

            for dirpath, dirnames, filenames in os.walk('./Migration/' + host.ip_address + '/etc/ssh/'):
                remote_path = '/etc/ssh/'
                # make remote directory ...
                for filename in filenames:
                    local_path = os.path.join(dirpath, filename)
                    remote_fliepath = os.path.join(remote_path, filename)
                    # put file
                    ssh.put_file(local_path, remote_fliepath)
            ssh.exec_command('sed -i -e "/^PasswordAuthentication no/s/^.*$/PasswordAuthentication yes/" /etc/ssh/sshd_config')
            ssh.exec_command('sed -i -e "/PasswordAuthentication yes/s/^#//" /etc/ssh/sshd_config')
            ssh.exec_command('service ssh restart')
        else:
            print('Action is not supported, please use "backup" or "restore"')
            return

    # Migrating Legacy host to TCS host
    def migrate_to_TCS_entry(self, host, TCS_type):
        if type(host) == str:
            host = self.__hosts[host]

        server = self.get_server_by_ip_address(host.ip_address)

        server.web_server_certificate = re.sub("(.{64})", "\\1\n", server.web_server_certificate, 0, re.DOTALL)
        server.web_server_private_key = re.sub("(.{64})", "\\1\n", server.web_server_private_key, 0, re.DOTALL)

        server.capabilities['ssh-api-requests'] = True
        server.capabilities['VPN'] = False
        server.capabilities['handshake'] = False

        server.web_server_certificate = '-----BEGIN CERTIFICATE-----\n' + server.web_server_certificate + '\n-----END CERTIFICATE-----\n'
        server.web_server_private_key = '-----BEGIN RSA PRIVATE KEY-----\n' + server.web_server_private_key + '\n-----END RSA PRIVATE KEY-----\n'
        server.TCS_ssh_private_key = self.run_command_on_host(host, 'cat /etc/ssh/ssh_host_rsa_key.psiphon_ssh_%s' % (host.ip_address))

        if host.is_TCS == True:
            migrated_from = 'TCS Docker'
        else:
            migrated_from = 'Legacy'

        server.log('Migrated' + ' from ' + migrated_from + ' to TCS ' + TCS_type)

        host.is_TCS = True
        host.TCS_type = TCS_type

        return (host, server)

    # Change hostname and stats users information
    def migrate_hostname_and_users(self, host):
        if type(host) == str:
            host = self.__hosts[host]

        self.run_command_on_host(host, 'useradd -M -d /var/log -s /bin/sh -g adm %s' % (host.stats_ssh_username))
        self.run_command_on_host(host, 'echo "%s:%s" | chpasswd' % (host.stats_ssh_username, host.stats_ssh_password))
        self.run_command_on_host(host, 'hostnamectl set-hostname %s' % (host.id))

        self.run_command_on_host(host, 'service ssh restart')

    def reinstall_host(self, host_id):
        assert(self.is_locked)
        host = self.__hosts[host_id]
        servers = [server for server in self.__servers.values() if server.host_id == host_id]
        psi_ops_install.install_host(host, servers, self.get_existing_server_ids(), self.__TCS_psiphond_config_values, self.__ssh_ip_address_whitelist, self.__TCS_iptables_output_rules, plugins)
        psi_ops_install.change_weekly_crontab_runday(host, None)
        psi_ops_deploy.deploy_implementation(
                            host,
                            servers,
                            self.__get_own_encoded_server_entries_for_host(host.id),
                            self.__server_entry_signing_key_pair[0],
                            self.__discovery_strategy_value_hmac_key,
                            self.__dsl_server_ca_cert,
                            plugins,
                            self.__TCS_psiphond_config_values)
        psi_ops_deploy.deploy_geoip_database_autoupdates(host)
        # New data might have been generated
        # NOTE that if the client version has been incremented but a full deploy has not yet been run,
        # this following psi_ops_deploy.deploy_data call is not safe.  Data will specify a new version
        # that is not yet available on servers (infinite download loop).
        psi_ops_deploy.deploy_data(
                            host,
                            self.__compartmentalize_data_for_host(host.id, host.is_TCS),
                            self.__TCS_traffic_rules_set,
                            self.__TCS_OSL_config,
                            self.__TCS_tactics_config_template,
                            self.__TCS_blocklist_csv)

        host.log('reinstall')

    def reinstall_hosts(self):
        assert(self.is_locked)
        psi_ops_deploy.run_in_parallel(25, self.reinstall_host, [host.id for host in self.__hosts.values()])

    def set_servers_propagation_channel_and_discovery_date_range(self, server_names, propagation_channel_name, discovery_date_range, replace_others=True):
        assert(self.is_locked)
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)

        if replace_others:
            self.__replace_propagation_channel_discovery_servers(propagation_channel.id)

        for server_name in server_names:
            server = self.__servers[server_name]
            server.propagation_channel_id = propagation_channel.id
            server.discovery_date_range = self.__copy_date_range(discovery_date_range)
            server.log('propagation channel set to %s' % (propagation_channel.id,))
            server.log('discovery_date_range set to %s - %s' % (server.discovery_date_range[0].isoformat(),
                                                                server.discovery_date_range[1].isoformat()))

        self.__deploy_data_required_for_all = True

    def get_provider_server_ips(self, provider):
        assert(provider in providers)
        return set([server.ip_address for server in self.get_servers() if self.__hosts[server.host_id].provider==provider and server.ip_address] +
                   [server.egress_ip_address for server in self.get_servers() if self.__hosts[server.host_id].provider==provider and server.egress_ip_address])

    def list_orphans(self, provider):
        provider_controller = globals()["psi_{}".format(provider)]
        provider_account = vars(self)["_PsiphonNetwork__{}_account".format(provider)]
        
        running_machines = provider_controller.get_servers(provider_account) # This method returns a list of provider id
        existing_hosts = [str(host.provider_id) for host in self.get_hosts() if host.provider == provider]
        to_be_removed_hosts = [str(host.provider_id) for host in self._PsiphonNetwork__hosts_to_remove_from_providers if host.provider == provider]
        
        orphans = [o for o in running_machines if str(o[0]) not in existing_hosts + to_be_removed_hosts]
        
        return orphans
    
    def list_orphan_ips(self, provider):
        provider_controller = globals()["psi_{}".format(provider)]
        provider_account = vars(self)["_PsiphonNetwork__{}_account".format(provider)]

        server_ips = self.get_provider_server_ips(provider)
        orphan_ips = provider_controller.get_orphan_ips(provider_account, server_ips)
        return orphan_ips

    def find_orphans(self):
        for provider in providers:
            orphans = self.list_orphans(provider)
            sys.stderr.write(provider + ' orphans:\n' + pprint.pformat(orphans) + '\n\n')

        for provider in ["scaleway", "digitalocean"]:
            orphan_ips = self.list_orphan_ips(provider)
            sys.stderr.write(provider + ' orphan IPs:\n' + pprint.pformat(orphan_ips) + '\n\n')
        
    def delete_orphans(self, provider, hosts_provider_id_list):
        pending_deletion = []
        provider_controller = globals()["psi_{}".format(provider)]
        provider_account = vars(self)["_PsiphonNetwork__{}_account".format(provider)]

        for host_provider_id, host_name in hosts_provider_id_list:
            # TODO: safety check to avoid delete production servers
            orphan = provider_controller.get_server(provider_account, host_provider_id)
            orphan_id = orphan['zone'] + '_' + orphan['id'] if provider == 'scaleway' else \
                        orphan['id'] if provider == 'vultr' else \
                        host_provider_id if provider == 'vpsnet' else \
                        host_provider_id if provider == 'lightsail' else \
                        orphan.id
            print(textwrap.dedent('''
                  Provider ID:             %s
                  Host Name/Labe:          %s
                  Status:                  %s
                  Created At:              %s
                  IP Address:              %s
                  Region:                  %s
                  Tags:                    %s
                  ''') % ((
                      orphan_id,
                      orphan['name'],
                      orphan['state'],
                      orphan['creation_date'],
                      orphan['public_ip']['address'] if orphan['public_ip'] else "-",
                      orphan['zone'],
                      str(orphan['tags'])
                  ) if provider == 'scaleway' else (
                      orphan_id,
                      orphan['label'],
                      orphan['power_status'],
                      orphan['date_created'],
                      orphan['main_ip'],
                      orphan['region'],
                      orphan['tag']
                  ) if provider == 'vultr' else (
                      orphan_id,
                      orphan['name'],
                      orphan['state']['name'],
                      orphan['createdAt'].strftime('%Y-%m-%dT%H:%M:%S'),
                      orphan['publicIpAddress'],
                      orphan['location']['availabilityZone'],
                      '; '.join([f'{tag["key"]}: {tag["value"]}' for tag in orphan['tags']])
                  ) if provider == 'lightsail' else (
                      str(orphan_id),
                      orphan.display_name,
                      orphan.lifecycle_state,
                      orphan.time_created.strftime('%Y-%m-%dT%H:%M:%S'),
                      provider_controller.get_server_ip_addresses(provider_account, orphan.id)[0],
                      orphan.region,
                      orphan.freeform_tags
                  ) if provider == 'oci' else (
                      str(host_provider_id),
                      orphan['hostname'],
                      orphan['suspended'],
                      orphan['ip_addresses'][0]['ip_address']['created_at'],
                      orphan['ip_addresses'][0]['ip_address']['address'],
                      'No Region infomation',
                      'VPS.net node has no tags'
                  ) if provider == 'vpsnet' else ( 
                      str(orphan_id),
                      orphan.name,
                      orphan.status,
                      orphan.created_at,
                      orphan.networks['v4'][0]['ip_address'],
                      orphan.region['slug'],
                      str(orphan.tags)
                  ) if provider == 'digitalocean' else (
                      str(orphan_id),
                      orphan.name,
                      orphan.status,
                      orphan.created.strftime('%Y-%m-%dT%H:%M:%S'),
                      orphan.public_net.ipv4.ip,
                      orphan.datacenter.description,
                      orphan.labels
                  ) if provider == 'hetzner' else (
                      str(orphan_id),
                      orphan.label,
                      orphan.status,
                      orphan.created.strftime('%Y-%m-%dT%H:%M:%S'),
                      orphan.ipv4[0],
                      orphan.region.id,
                      str(orphan.tags)
                  )))
            user_response = input("Do you want to delete this orphan host? ")
            if user_response in ['yes', 'y', 'Y', 'Yes']:
                print('Adding host to deletion list - the host: {}'.format(host_name))
                pending_deletion.append(orphan_id)
                #provider_controller.remove_server(provider_account, host_provider_id) # method delete server through API
            else:
                print("Do Nothing")

        user_confirm = input('Start deleting following orphan hosts: \n{}\nDo you want to process? '.format(pending_deletion))
        if user_confirm in ['yes', 'y', 'Y', 'Yes']:
            for i in pending_deletion:
                print("Deleting: {}".format(i))
                provider_controller.remove_server(provider_account, i) # method delete server through API
        else:
            print("Abort the delete orphans job.")


    def __copy_date_range(self, date_range):
        return (datetime.datetime(date_range[0].year,
                                  date_range[0].month,
                                  date_range[0].day,
                                  date_range[0].hour,
                                  date_range[0].minute),
                datetime.datetime(date_range[1].year,
                                  date_range[1].month,
                                  date_range[1].day,
                                  date_range[1].hour,
                                  date_range[1].minute))

    def __replace_propagation_channel_discovery_servers(self, propagation_channel_id):
        assert(self.is_locked)
        now = datetime.datetime.now()
        for old_server in self.__servers.values():
            # NOTE: don't instantiate today outside of this loop, otherwise jsonpickle will
            # serialize references to it (for all but the first server in this loop) which
            # are not unpickle-able
            today = datetime.datetime(now.year, now.month, now.day)
            if (old_server.propagation_channel_id == propagation_channel_id and
                old_server.discovery_date_range and
                (old_server.discovery_date_range[0] <= today < old_server.discovery_date_range[1])):
                old_server.discovery_date_range = (old_server.discovery_date_range[0], today)
                old_server.log('replaced')

    def _weighted_random_choice(self, choices):
        '''
        Assumes that each choice has a "rank" attribute, and that the rank is an integer.
        Returns the chosen members of the choices iterable.
        '''
        if not choices:
            raise ValueError('choices must not be empty')

        rank_total = sum([choice.rank for choice in choices])
        rand = random.randrange(rank_total)
        rank_accum = 0
        for choice in choices:
            rank_accum += choice.rank
            if rank_accum > rand:
                break
        return choice

    def __get_mtls_ca_key_pair(self):
        if not self.__mtls_ca_key_pair:
            assert(self.is_locked)
            key, cert = psi_ops_mtls_tools.generate_ca()
            self.__mtls_ca_key_pair = MtlsCaKeyPair(key, cert)

        return self.__mtls_ca_key_pair.key, self.__mtls_ca_key_pair.cert

    def __get_remote_server_list_signing_key_pair(self):
        if not self.__remote_server_list_signing_key_pair:
            assert(self.is_locked)
            self.__remote_server_list_signing_key_pair = \
                RemoteServerSigningKeyPair(
                    psi_ops_crypto_tools.generate_key_pair(
                        REMOTE_SERVER_SIGNING_KEY_PAIR_PASSWORD))

        return self.__remote_server_list_signing_key_pair

    def create_feedback_encryption_key_pair(self):
        '''
        Generate a feedback encryption key pair and wrapping password.
        Overwrites any existing values.
        '''

        assert(self.is_locked)

        if self.__feedback_encryption_key_pair:
            print('WARNING: You are overwriting the previous value')

        password = psi_utils.generate_password()

        self.__feedback_encryption_key_pair = \
            FeedbackEncryptionKeyPair(
                psi_ops_crypto_tools.generate_key_pair(password),
                password)

    def get_feedback_encryption_key_pair(self):
        '''
        Retrieves the feedback encryption keypair and wrapping password.
        Generates those values if they don't already exist.
        '''

        if not self.__feedback_encryption_key_pair:
            self.create_feedback_encryption_key_pair()

        return self.__feedback_encryption_key_pair

    def create_routes_signing_key_pair(self):
        '''
        Generate a routes signing key pair and wrapping password.
        Overwrites any existing values.
        '''

        assert(self.is_locked)

        if self.__routes_signing_key_pair:
            print('WARNING: You are overwriting the previous value')

        password = psi_utils.generate_password()

        self.__routes_signing_key_pair = \
            RoutesSigningKeyPair(
                psi_ops_crypto_tools.generate_key_pair(password),
                password)

    def get_routes_signing_key_pair(self):
        '''
        Retrieves the routes signing keypair and wrapping password.
        Generates those values if they don't already exist.
        '''

        if not self.__routes_signing_key_pair:
            self.create_routes_signing_key_pair()

        return self.__routes_signing_key_pair

    def get_feedback_upload_info(self):
        assert(self.__feedback_upload_info)
        return self.__feedback_upload_info

    def set_feedback_upload_info(self, upload_server, upload_path, upload_server_headers):
        assert(self.is_locked)
        if not self.__feedback_upload_info:
            self.__feedback_upload_info = FeedbackUploadInfo(upload_server, upload_path, upload_server_headers)
            self.__feedback_upload_info.log('FeedbackUploadInfo set for first time to: "%s", "%s", "%s"' % (upload_server, upload_path, upload_server_headers))
        else:
            self.__feedback_upload_info.upload_server = upload_server
            self.__feedback_upload_info.upload_path = upload_path
            self.__feedback_upload_info.upload_server_headers = upload_server_headers
            self.__feedback_upload_info.log('FeedbackUploadInfo modified to: "%s", "%s", "%s"' % (upload_server, upload_path, upload_server_headers))

    def get_feedback_upload_urls(self, include_fronting_specs=False):
        feedback_upload_info = self.get_feedback_upload_info()

        feedback_upload_urls = []

        if include_fronting_specs and len(self.get_s3_upload_fronting_specs()) > 0:
            feedback_upload_urls.append({'URL': base64.b64encode(('https://' + feedback_upload_info.upload_server).encode()).decode(),
                                         'RequestHeaders': dict(header.split(':') for header in feedback_upload_info.upload_server_headers.splitlines()),
                                         'OnlyAfterAttempts': 0,
                                         'SkipVerify': False,
                                         'FrontingSpecs': self.get_s3_upload_fronting_specs()})

        feedback_upload_urls.append({'URL': base64.b64encode(('https://' + feedback_upload_info.upload_server + feedback_upload_info.upload_path).encode()).decode(),
                                     'RequestHeaders': dict(header.split(':') for header in feedback_upload_info.upload_server_headers.splitlines()),
                                     'OnlyAfterAttempts': 1 if len(feedback_upload_urls) > 0 else 0,
                                     'SkipVerify': False})

        number_of_alternate_feedback_upload_urls = 3
        if self.__alternate_feedback_upload_urls:
            if len(self.__alternate_feedback_upload_urls) > number_of_alternate_feedback_upload_urls:
                alternate_feedback_upload_urls = random.sample(sorted(self.__alternate_feedback_upload_urls), number_of_alternate_feedback_upload_urls)
            else:
                alternate_feedback_upload_urls = self.__alternate_feedback_upload_urls

            for url in alternate_feedback_upload_urls:
                feedback_upload_urls.append({'URL': base64.b64encode(url.encode()).decode(),
                                             'RequestHeaders': dict(header.split(':') for header in feedback_upload_info.upload_server_headers.splitlines()),
                                             'OnlyAfterAttempts': 2,
                                             'SkipVerify': True})

        return feedback_upload_urls

    def download_urls(self, url_split, alternate_download_url_domains, 
                      include_fronting_specs=False, 
                      skipVerifyFirstDownloadURL=False):
        urls = []

        if include_fronting_specs and len(self.get_s3_download_fronting_specs()) > 0 and url_split.path.startswith('/psiphon/'):
            urls.append({
                'URL': base64.b64encode(urlparse.urlunsplit(url_split._replace(path=url_split.path.split('/psiphon/')[1])).encode()).decode(),
                'OnlyAfterAttempts': 0,
                'SkipVerify': skipVerifyFirstDownloadURL,
                'FrontingSpecs': self.get_s3_download_fronting_specs()
            })

        urls.append({'URL': base64.b64encode(urlparse.urlunsplit(url_split).encode()).decode(),
                     'OnlyAfterAttempts': 1 if len(urls) > 0 else 0,
                     'SkipVerify': skipVerifyFirstDownloadURL})
        if alternate_download_url_domains and url_split.path.startswith('/psiphon/'):
            for domain in alternate_download_url_domains:
                urls.append({'URL': base64.b64encode(('https://' + domain + url_split.path.split('/psiphon')[1]).encode()).decode(),
                             'OnlyAfterAttempts': 2,
                             'SkipVerify': True})
        return urls

    def make_fronting_spec(self, fronting_provider_id, addresses, disable_sni, 
                           skip_verify, verify_server_name, verify_pins, host):
        assert(isinstance(fronting_provider_id, str))
        assert(isinstance(addresses, list))
        assert(isinstance(disable_sni, bool))
        assert(isinstance(skip_verify, bool))
        assert(isinstance(verify_server_name, str))
        assert(isinstance(verify_pins, list))
        assert(isinstance(host, str))

        fronting_spec = {
            'FrontingProviderID': fronting_provider_id,
            'Addresses': addresses,
            'DisableSNI': disable_sni,
            'SkipVerify': skip_verify,
            'VerifyServerName': verify_server_name,
            'VerifyPins': verify_pins,
            'Host': host
        }

        return fronting_spec

    def add_s3_download_fronting_spec(self, fronting_provider_id, addresses, 
                                      disable_sni, skip_verify,
                                      verify_server_name, verify_pins, host):
        assert(self.is_locked)
        assert(isinstance(self.__s3_download_fronting_specs, list))

        fronting_spec = self.make_fronting_spec(fronting_provider_id, 
                                                addresses, disable_sni, 
                                                skip_verify,
                                                verify_server_name, 
                                                verify_pins, host)

        self.__s3_download_fronting_specs.append(fronting_spec)

    def get_s3_download_fronting_specs(self):
        assert(isinstance(self.__s3_download_fronting_specs, list))
        return self.__s3_download_fronting_specs

    def add_s3_upload_fronting_spec(self, fronting_provider_id, addresses, 
                                    disable_sni, skip_verify,
                                    verify_server_name, verify_pins, host):
        assert(self.is_locked)
        assert(isinstance(self.__s3_upload_fronting_specs, list))

        fronting_spec = self.make_fronting_spec(fronting_provider_id, 
                                                addresses, disable_sni,
                                                skip_verify,
                                                verify_server_name, 
                                                verify_pins, host)

        self.__s3_upload_fronting_specs.append(fronting_spec)

    def get_s3_upload_fronting_specs(self):
        assert(isinstance(self.__s3_upload_fronting_specs, list))
        return self.__s3_upload_fronting_specs

    def __get_upgrade_package_signing_key_pair(self):
        if not self.__upgrade_package_signing_key_pair:
            assert(self.is_locked)
            self.__upgrade_package_signing_key_pair = \
                UpgradePackageSigningKeyPair(
                    psi_ops_crypto_tools.generate_key_pair(
                        UPGRADE_PACKAGE_SIGNING_KEY_PAIR_PASSWORD))

        return self.__upgrade_package_signing_key_pair

    def __split_tunnel_url_format(self):
        return 'https://s3.amazonaws.com/psiphon/routes/%s.route.zlib.json' # TODO get it from psi_ops_s3

    def __split_tunnel_signature_public_key(self):
        if self.__routes_signing_public_key:
            return self.__routes_signing_public_key

        return psi_ops_crypto_tools.get_base64_der_public_key(
                self.get_routes_signing_key_pair().pem_key_pair,
                self.get_routes_signing_key_pair().password)

    def __split_tunnel_dns_server(self):
        return '8.8.4.4'  # TODO get it from psinet?

    def build(
            self,
            propagation_channel_name,
            sponsor_name,
            remote_server_list_url_split,
            OSL_root_url_split,
            info_link_url,
            upgrade_url_split,
            get_new_version_url,
            get_new_version_email,
            faq_url,
            privacy_policy_url,
            platforms=None,
            test=False):
        if not platforms:
            platforms = [CLIENT_PLATFORM_WINDOWS, CLIENT_PLATFORM_ANDROID]

        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        sponsor = self.get_sponsor_by_name(sponsor_name)

        remote_server_list_signature_public_key = \
            psi_ops_crypto_tools.get_base64_der_public_key(
                self.__get_remote_server_list_signing_key_pair().pem_key_pair,
                REMOTE_SERVER_SIGNING_KEY_PAIR_PASSWORD)

        feedback_encryption_public_key = \
            psi_ops_crypto_tools.get_base64_der_public_key(
                self.get_feedback_encryption_key_pair().pem_key_pair,
                self.get_feedback_encryption_key_pair().password)

        feedback_upload_info = self.get_feedback_upload_info()

        upgrade_signature_public_key = \
            psi_ops_crypto_tools.get_base64_der_public_key(
                self.__get_upgrade_package_signing_key_pair().pem_key_pair,
                UPGRADE_PACKAGE_SIGNING_KEY_PAIR_PASSWORD)

        builders = {
            CLIENT_PLATFORM_WINDOWS: psi_ops_build_windows.build_client,
            CLIENT_PLATFORM_ANDROID: psi_ops_build_android.build_client
        }

        for plugin in plugins:
            if hasattr(plugin, 'build_android_client'):
                builders[CLIENT_PLATFORM_ANDROID] = plugin.build_android_client

        sponsor_banner = sponsor.banner
        if sponsor.use_data_from_sponsor_id:
            sponsor_banner = self.__sponsors[sponsor.use_data_from_sponsor_id].banner

        # The *_urls_json params supercede the legacy *_url_split params

        alternate_download_url_domains = None
        number_of_alternate_download_url_domains = 3
        if self.__alternate_s3_bucket_domains:
            if len(self.__alternate_s3_bucket_domains) > number_of_alternate_download_url_domains:
                alternate_download_url_domains = random.sample(sorted(self.__alternate_s3_bucket_domains), number_of_alternate_download_url_domains)
            else:
                alternate_download_url_domains = self.__alternate_s3_bucket_domains

        remote_server_list_urls = self.download_urls(remote_server_list_url_split, alternate_download_url_domains)
        OSL_root_urls = self.download_urls(OSL_root_url_split, alternate_download_url_domains)
        upgrade_urls = self.download_urls(upgrade_url_split, alternate_download_url_domains)

        additional_parameters = {
            'RemoteServerListURLs': self.download_urls(remote_server_list_url_split, alternate_download_url_domains, True),
            'ObfuscatedServerListRootURLs': self.download_urls(OSL_root_url_split, alternate_download_url_domains, True),
            'UpgradeDownloadURLs': self.download_urls(upgrade_url_split, alternate_download_url_domains, True),
            'FeedbackUploadURLs': self.get_feedback_upload_urls(True)
        }

        return [builders[platform](
                        propagation_channel.id,
                        sponsor.id,
                        base64.b64decode(sponsor_banner),
                        self.__get_encoded_server_list(propagation_channel.id, test=test, include_propagation_servers=test, client_platform=platform)[0],
                        remote_server_list_signature_public_key,
                        remote_server_list_url_split,
                        json.dumps(remote_server_list_urls).replace('"', '\\"'),
                        OSL_root_url_split,
                        json.dumps(OSL_root_urls).replace('"', '\\"'),
                        self.__server_entry_signing_key_pair[0],
                        self.__exchange_obfuscation_key,
                        feedback_encryption_public_key,
                        feedback_upload_info.upload_server,
                        feedback_upload_info.upload_path,
                        feedback_upload_info.upload_server_headers,
                        json.dumps(self.get_feedback_upload_urls()).replace('"', '\\"'),
                        info_link_url,
                        upgrade_signature_public_key,
                        upgrade_url_split,
                        json.dumps(upgrade_urls).replace('"', '\\"'),
                        get_new_version_url,
                        get_new_version_email,
                        faq_url,
                        privacy_policy_url,
                        self.__split_tunnel_url_format(),
                        self.__split_tunnel_signature_public_key(),
                        self.__split_tunnel_dns_server(),
                        self.__client_versions[platform][-1].version if self.__client_versions[platform] else 0,
                        propagation_channel.propagator_managed_upgrades,
                        psi_ops_additional_parameters.encode_additional_parameters(json.dumps(additional_parameters).encode()),
                        test,
                        list(self.__android_home_tab_url_exclusions)) for platform in platforms]

    def __make_upgrade_package_from_build(self, build_filename):
        with open(build_filename, 'rb') as f:
            data = f.read()
        authenticated_data_package  = \
            psi_ops_crypto_tools.make_signed_data(
                self.__get_upgrade_package_signing_key_pair().pem_key_pair,
                UPGRADE_PACKAGE_SIGNING_KEY_PAIR_PASSWORD,
                base64.b64encode(data))
        upgrade_filename = build_filename + psi_ops_s3.DOWNLOAD_SITE_UPGRADE_SUFFIX
        f = gzip.open(upgrade_filename, 'wb')
        try:
            f.write(authenticated_data_package.encode())
        finally:
            f.close()
        return upgrade_filename

    def __deploy_implementation_to_hosts(self, hosts):
        hosts_and_servers = [(host, [server for server in self.__servers.values() if server.host_id == host.id]) for host in hosts]
        psi_ops_deploy.deploy_implementation_to_hosts(
            hosts_and_servers,
            self.__get_own_encoded_server_entries_for_host,
            self.__server_entry_signing_key_pair[0],
            self.__discovery_strategy_value_hmac_key,
            self.__dsl_server_ca_cert,
            plugins,
            self.__TCS_psiphond_config_values)

    def deploy(self):
        # Deploy as required:
        #
        # - Implementation to flagged hosts
        # - Builds for required channels and sponsors
        # - Publish, tweet
        # - Email and stats server config
        # - Remove hosts from providers that are marked for removal
        # - Websites
        # - OSLs
        # - Data to all hosts
        #
        # NOTE: Order is important. Hosts get new implementation before
        # new data, in case schema has changed; deploy builds before
        # deploying new data so an upgrade is available when it's needed

        assert(self.is_locked)

        # Host implementation

        hosts = [self.__hosts[host_id] for host_id in self.__deploy_implementation_required_for_hosts]
        self.__deploy_implementation_to_hosts(hosts)

        if len(self.__deploy_implementation_required_for_hosts) > 0:
            self.__deploy_implementation_required_for_hosts.clear()
            self.save()

        # Build

        for platform in self.__deploy_builds_required_for_campaigns:
            deployed_builds_for_platform = False
            for target in self.__deploy_builds_required_for_campaigns[platform].copy():

                propagation_channel_id, sponsor_id = target
                propagation_channel = self.__propagation_channels[propagation_channel_id]
                sponsor = self.__sponsors[sponsor_id]

                for campaign in list(filter(lambda x: x.propagation_channel_id == propagation_channel_id, sponsor.campaigns)):

                    if not campaign.s3_bucket_name:
                        campaign.s3_bucket_name = psi_ops_s3.create_s3_website_bucket_name()
                        campaign.log('created s3 bucket %s' % (campaign.s3_bucket_name,))

                        # We're no longer actually creating buckets, so we
                        # don't need to save here.
                        # self.save()  # don't leak buckets

                        # When creating a new bucket we'll load the website into
                        # it. Rather than setting flags in all of the creation
                        # methods, we'll use the above creation as the chokepoint.
                        # After this we just have to worry about website updates.
                        self.update_static_site_content(sponsor, campaign)

                    # Remote server list: for clients to get new servers via S3,
                    # we embed the bucket URL in the build. The remote server
                    # list is placed in the S3 bucket.

                    remote_server_list_url_split = psi_ops_s3.get_s3_bucket_resource_url_split(
                                                campaign.s3_bucket_name,
                                                psi_ops_s3.DOWNLOAD_SITE_REMOTE_SERVER_LIST_FILENAME_COMPRESSED)

                    OSL_root_url_split = psi_ops_s3.get_s3_bucket_resource_url_split(
                                                campaign.s3_bucket_name,
                                                psi_ops_s3.DOWNLOAD_SITE_OSL_ROOT_PATH)

                    info_link_url = psi_ops_s3.get_s3_bucket_home_page_url(campaign.s3_bucket_name)
                    for plugin in plugins:
                        if hasattr(plugin, 'info_link_url'):
                            info_link_url = plugin.info_link_url(platform)

                    remote_server_list = \
                        psi_ops_crypto_tools.make_signed_data(
                            self.__get_remote_server_list_signing_key_pair().pem_key_pair,
                            REMOTE_SERVER_SIGNING_KEY_PAIR_PASSWORD,
                            '\n'.join(self.__get_encoded_server_list(propagation_channel.id)[0]))

                    # compressed server_list
                    # the entire file is compressed instead of just the payload
                    # because the compressed payload would need to be base64 encoded
                    # in the json contents of the file, losing compression
                    remote_server_list_compressed = zlib.compress(remote_server_list.encode())

                    # Build for each client platform

                    client_build_filenames = {
                        CLIENT_PLATFORM_WINDOWS: psi_ops_s3.DOWNLOAD_SITE_WINDOWS_BUILD_FILENAME,
                        CLIENT_PLATFORM_ANDROID: psi_ops_s3.DOWNLOAD_SITE_ANDROID_BUILD_FILENAME
                    }
                    for plugin in plugins:
                        if hasattr(plugin, 'adjust_client_build_filenames'):
                            plugin.adjust_client_build_filenames(client_build_filenames)

                    s3_upgrade_resource_name = client_build_filenames[platform] + psi_ops_s3.DOWNLOAD_SITE_UPGRADE_SUFFIX

                    upgrade_url_split = psi_ops_s3.get_s3_bucket_resource_url_split(campaign.s3_bucket_name, s3_upgrade_resource_name)
                    get_new_version_url = psi_ops_s3.get_s3_bucket_download_page_url(campaign.s3_bucket_name)

                    assert(self.__default_email_autoresponder_account)
                    get_new_version_email = self.__default_email_autoresponder_account.email_address
                    if type(campaign.account) == EmailPropagationAccount:
                        get_new_version_email = campaign.account.email_address

                    faq_url = psi_ops_s3.get_s3_bucket_faq_url(campaign.s3_bucket_name)
                    privacy_policy_url = psi_ops_s3.get_s3_bucket_privacy_policy_url(campaign.s3_bucket_name)

                    builds = None
                    if platform == CLIENT_PLATFORM_ANDROID:
                        # apks are now published by another process
                        pass
                    elif campaign.platforms != None and not platform in campaign.platforms:
                        # Skip this build
                        pass
                    else:
                        build_filename = self.build(
                                            propagation_channel.name,
                                            sponsor.name,
                                            remote_server_list_url_split,
                                            OSL_root_url_split,
                                            info_link_url,
                                            upgrade_url_split,
                                            get_new_version_url,
                                            get_new_version_email,
                                            faq_url,
                                            privacy_policy_url,
                                            [platform])[0]
    
                        upgrade_filename = self.__make_upgrade_package_from_build(build_filename)
    
                        # Upload client builds
                        # We only upload the builds for Propagation Channel IDs that need to be known for the host.
                        # UPDATE: Now we copy all builds.  We know that this breaks compartmentalization.
                        # However, we do not want to prevent an upgrade in the case where a user has
                        # downloaded from multiple propagation channels, and might therefore be connecting
                        # to a server from one propagation channel using a build from a different one.
                        # UPDATE: Now clients get update packages out-of-band (S3). This server-hosted
                        # upgrade capability may be resurrected in the future if necessary.
                        #psi_ops_deploy.deploy_build_to_hosts(self.__hosts.values(), build_filename)

                        client_version = self.__client_versions[platform][-1].version if self.__client_versions[platform] else 0

                        builds = [(build_filename, client_version, client_build_filenames[platform]),
                                 (upgrade_filename, client_version, s3_upgrade_resource_name)]

                    # Publish to propagation mechanisms

                    psi_ops_s3.update_s3_download_in_buckets(
                        self.__aws_account,
                        builds,
                        remote_server_list,
                        remote_server_list_compressed,
                        [campaign.s3_bucket_name, campaign.alternate_s3_bucket_name])
                    # Don't log this, too much noise
                    #campaign.log('updated s3 bucket %s' % (campaign.s3_bucket_name,))

                    if campaign.propagation_mechanism_type == 'twitter':
                        message = psi_templates.get_tweet_message(campaign.s3_bucket_name)
                        psi_ops_twitter.tweet(campaign.account, message)
                        campaign.log('tweeted')
                    elif campaign.propagation_mechanism_type == 'email-autoresponder':
                        if not self.__deploy_email_config_required:
                            self.__deploy_email_config_required = True
                            # Don't log this, too much noise
                            #campaign.log('email push scheduled')

                # NOTE: before we added remote server lists, it used to be that
                # multiple campaigns with different buckets but the same prop/sponsor IDs
                # could share one build. The "deploy_builds_required_for_campaigns" dirty
                # flag granularity is a hold-over from that. In the current code, this
                # means some builds may be repeated unnecessarily in a failure case.

                self.__deploy_builds_required_for_campaigns[platform].remove(target)
                deployed_builds_for_platform = True

            # NOTE: it is too expensive to save too frequently.
            # Save only after finishing all builds for a platform.
            if deployed_builds_for_platform:
                self.save()

        # Email and stats server configs

        self.deploy_stats_config_if_required()

        if self.__deploy_email_config_required:
            self.push_email_config()
            self.__deploy_email_config_required = False
            self.save()

        #
        # Website
        #
        if len(self.__deploy_website_required_for_sponsors) > 0:
            # Iterate through a copy so that we can remove as we go
            for sponsor_id in self.__deploy_website_required_for_sponsors.copy():
                sponsor = self.__sponsors[sponsor_id]
                for campaign in sponsor.campaigns:
                    if not campaign.s3_bucket_name:
                        campaign.s3_bucket_name = psi_ops_s3.create_s3_website_bucket_name()
                        campaign.log('created s3 bucket %s' % (campaign.s3_bucket_name,))
                        self.save()  # don't leak buckets

                    self.update_static_site_content(sponsor, campaign)

                self.__deploy_website_required_for_sponsors.remove(sponsor_id)

            self.save()

        # Pave OSLs

        if len(self.__deploy_pave_osls_required_for_propagation_channels) > 0:
            self.pave_OSLs(self.__deploy_pave_osls_required_for_propagation_channels)
            self.__deploy_pave_osls_required_for_propagation_channels.clear()
            self.save()

        # Host data (only TCS hosts)

        if self.__deploy_data_required_for_all:
            psi_ops_deploy.deploy_data_to_hosts(
                [host for host in self.get_hosts() if host.is_TCS],
                self.__compartmentalize_data_for_host,
                self.__TCS_traffic_rules_set,
                self.__TCS_OSL_config,
                self.__TCS_tactics_config_template,
                self.__TCS_blocklist_csv)
            self.__deploy_data_required_for_all = False
            self.save()


    def deploy_stats_config_if_required(self):
        if self.__deploy_stats_config_required:
            self.push_stats_config()
            self.push_devops_config()
            self.push_db_config()
            self.__deploy_stats_config_required = False
            self.save()


    def pave_OSLs(self, target_propagation_channel_ids, offset=None, period=None):
        # Note: Only writes to buckets for campaigns in target_propagation_channel_ids

        osl_config_filename = os.path.join('.', 'osl_config.json')
        osl_payload_filename = os.path.join('.', 'osl_payload.json')
        signing_key_filename = os.path.join('.', 'signing_key.pem')
        output_dir = tempfile.mkdtemp(prefix='osl')

        now = datetime.datetime.now()
        osl_servers = [server for server in self.__servers.values()
                       if server.osl_ids and server.osl_discovery_date_range and
                       server.osl_discovery_date_range[0] <= now < server.osl_discovery_date_range[1]]

        osl_payload = []
        for osl_server in osl_servers:
            osl_payload.append({'ServerEntry' : self.__get_encoded_server_entry(osl_server),
                                'OSLIDs' : osl_server.osl_ids})

        try:
            # Pave full OSL file sets for all propagation channels in the OSL config.

            osl_config_file = open(osl_config_filename, 'w')
            osl_config_file.write(self.__TCS_OSL_config)
            osl_config_file.close()

            osl_payload_file = open(osl_payload_filename, 'w')
            osl_payload_file.write(json.dumps(osl_payload))
            osl_payload_file.close()

            signing_key_file = open(signing_key_filename, 'w')
            signing_key_file.write(self.__get_remote_server_list_signing_key_pair().pem_key_pair)
            signing_key_file.close()

            config = json.loads(self.__TCS_OSL_config)

            # Source: https://github.com/Psiphon-Labs/psiphon-tunnel-core/tree/master/psiphon/common/osl/paver
            paver_binary = 'paver.exe'
            if os.name == 'posix':
                paver_binary = 'paver'

            paver_command_line = \
                [os.path.join('.', paver_binary),
                 "-config", osl_config_filename,
                 "-payload", osl_payload_filename,
                 "-key", signing_key_filename,
                 "-omit-md5sums", "0",
                 "-output", output_dir]

            if offset:
                paver_command_line += ["-offset", str(offset)]
            else:
                paver_command_line += ["-offset", "2880h"] # 120 days

            if period:
                paver_command_line += ["-period", str(period)]

            # Note: raises CalledProcessError when paver fails
            output = subprocess.check_output(paver_command_line, stderr=subprocess.STDOUT).decode()
            print(output)

            paved_propagation_channel_ids = set()
            for scheme_index, scheme in enumerate(config['Schemes']):
                for propagation_channel_id in scheme['PropagationChannelIDs']:
                    paved_propagation_channel_ids.add(propagation_channel_id)

            for propagation_channel_id in paved_propagation_channel_ids:

                if not propagation_channel_id in target_propagation_channel_ids:
                    continue

                prop_dir = os.path.join(output_dir, propagation_channel_id)
                upload_filenames = [os.path.join(prop_dir, filename) for filename in os.listdir(prop_dir)]

                for sponsor in self.__sponsors.values():
                    for campaign in sponsor.campaigns:
                        if campaign.propagation_channel_id == str(propagation_channel_id):
                            psi_ops_s3.update_s3_osl_with_files_in_buckets(
                                self.__aws_account,
                                [campaign.s3_bucket_name, campaign.alternate_s3_bucket_name],
                                upload_filenames)

            # Ensure all other buckets have a valid, empty osl-registry. Clients will
            # expect this to exist regardless of whether a propagation channel is part
            # of the OSL config.

            empty_osl_registry = zlib.compress(psi_ops_crypto_tools.make_signed_data(
                    self.__get_remote_server_list_signing_key_pair().pem_key_pair,
                    REMOTE_SERVER_SIGNING_KEY_PAIR_PASSWORD,
                    base64.b64encode('{"FileSpecs" : []}'.encode())).encode())

            for sponsor in self.__sponsors.values():
                for campaign in sponsor.campaigns:
                    if not campaign.propagation_channel_id in paved_propagation_channel_ids:
                        if campaign.propagation_channel_id in target_propagation_channel_ids:
                            psi_ops_s3.update_s3_osl_key_in_buckets(
                                self.__aws_account,
                                [campaign.s3_bucket_name, campaign.alternate_s3_bucket_name],
                                'osl-registry',
                                empty_osl_registry)

        finally:
            try:
                os.remove(osl_config_filename)
                os.remove(osl_payload_filename)
                os.remove(signing_key_filename)
                shutil.rmtree(output_dir, ignore_errors=True)
            except:
                pass

    def get_current_propagation_channel_and_osl_ids_for_scheme(self, scheme_id):
        propagation_channel_ids = set()
        osl_ids = set()

        osl_config_filename = os.path.join('.', 'osl_config.json')

        try:
            # Pave full OSL file sets for all propagation channels in the OSL config.

            osl_config_file = open(osl_config_filename, 'w')
            osl_config_file.write(self.__TCS_OSL_config)
            osl_config_file.close()

            # Source: https://github.com/Psiphon-Labs/psiphon-tunnel-core/tree/master/psiphon/common/osl/paver
            paver_binary = 'paver.exe'
            if os.name == 'posix':
                paver_binary = 'paver'

            paver_command_line = \
                [os.path.join('.', paver_binary),
                 "-config", osl_config_filename,
                 "-list-scheme", str(scheme_id)]

            # Note: raises CalledProcessError when paver fails
            output = subprocess.check_output(paver_command_line, stderr=subprocess.STDOUT).decode()

            for line in output.strip().split('\n'):
                propagation_channel_id, osl_id = line.split()
                propagation_channel_ids.add(propagation_channel_id)
                osl_ids.add(osl_id)

        finally:
            try:
                os.remove(osl_config_filename)
            except:
                pass

        return propagation_channel_ids, osl_ids

    def update_static_site_content(self, sponsor, campaign):
        assert(self.is_locked)
        assert(self.__default_email_autoresponder_account)
        get_new_version_email = self.__default_email_autoresponder_account.email_address
        if type(campaign.account) == EmailPropagationAccount:
            get_new_version_email = campaign.account.email_address

        sponsor_website_banner = sponsor.website_banner
        sponsor_website_banner_link = sponsor.website_banner_link
        if sponsor.use_data_from_sponsor_id:
            sponsor_website_banner = self.__sponsors[sponsor.use_data_from_sponsor_id].website_banner
            sponsor_website_banner_link = self.__sponsors[sponsor.use_data_from_sponsor_id].website_banner_link

        psi_ops_s3.update_website_in_buckets(
                        self.__aws_account,
                        [campaign.s3_bucket_name, campaign.alternate_s3_bucket_name],
                        campaign.custom_download_site,
                        WEBSITE_PREBUILT_DIR,
                        sponsor_website_banner,
                        sponsor_website_banner_link,
                        get_new_version_email)
        campaign.log('updated website in S3 bucket %s' % (campaign.s3_bucket_name,))

    def update_routes(self):
        assert(self.is_locked)  # (host.log is called by deploy)
        psi_routes.make_routes()
        psi_ops_deploy.deploy_routes_to_hosts(self.__hosts.values())

    def update_external_signed_routes(self):
        psi_routes.make_signed_routes(
                self.get_routes_signing_key_pair().pem_key_pair,
                self.get_routes_signing_key_pair().password)
        psi_ops_s3.upload_signed_routes(
                self.__aws_account,
                psi_routes.GEO_ROUTES_ROOT,
                psi_routes.GEO_ROUTES_SIGNED_EXTENSION)

    def push_db_config(self):
        assert(self.is_locked)
        print('push db config...')

        fd, file_path = tempfile.mkstemp(suffix=".pkl.gz")
        os.close(fd)
        try:
            with gzip.open(file_path, 'wb') as f:
                pickle.dump(self.__compartmentalize_data_for_db(), f, protocol=pickle.HIGHEST_PROTOCOL)
            psi_ops_cms.delete_document(for_db=True)
            psi_ops_cms.import_document(file_path, for_db=True)
        finally:
            try:
                os.remove(file_path)
            except FileNotFoundError:
                pass

    def push_devops_config(self):
        assert(self.is_locked)
        print('push devops config...')

        temp_file = tempfile.NamedTemporaryFile(delete=False)
        try:
            temp_file.write(self.__compartmentalize_data_for_devops_server().encode())
            temp_file.close()
            psi_ops_cms.delete_document(for_devops=True)
            psi_ops_cms.import_document(temp_file.name, for_devops=True)
        finally:
            try:
                os.remove(temp_file.name)
            except FileNotFoundError:
                pass

    def push_stats_config(self):
        assert(self.is_locked)
        print('push stats config...')

        temp_file = tempfile.NamedTemporaryFile(delete=False)
        try:
            temp_file.write(self.__compartmentalize_data_for_stats_server().encode())
            temp_file.close()
            psi_ops_cms.delete_document(for_stats=True)
            psi_ops_cms.import_document(temp_file.name, for_stats=True)
        finally:
            try:
                os.remove(temp_file.name)
            except FileNotFoundError:
                pass

    def push_email_config(self):
        # Generate the email server config file, which is a JSON format
        # mapping every request email to a response body containing
        # download links.
        # Currently, we generate the entire config file for any change.

        assert(self.is_locked)
        print('push email config...')

        emails = []
        for sponsor in self.__sponsors.values():
            for campaign in sponsor.campaigns:
                if (campaign.propagation_mechanism_type == 'email-autoresponder' and
                    campaign.s3_bucket_name != None):

                    # Email without attachments
                    emails.append(
                        {
                         'email_addr': campaign.account.email_address,
                         'body':
                            [
                                ['plain', psi_templates.get_plaintext_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)],
                                ['html', psi_templates.get_html_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)]
                            ],
                         'attachments': None,
                         'send_method': 'SES'
                        })

                    # Email with Windows attachment
                    if campaign.platforms == None or CLIENT_PLATFORM_WINDOWS in campaign.platforms:
                        emails.append({
                            'email_addr': campaign.account.email_address,
                            'body': [
                                ['plain', psi_templates.get_plaintext_windows_attachment_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)],
                                ['html', psi_templates.get_html_windows_attachment_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)]
                            ],
                            'attachments': [
                                [campaign.s3_bucket_name,
                                 psi_ops_s3.DOWNLOAD_SITE_WINDOWS_BUILD_FILENAME,
                                 psi_ops_s3.EMAIL_RESPONDER_WINDOWS_ATTACHMENT_FILENAME]
                            ],
                            'send_method': 'SMTP'
                        })

                    # Email with Android attachment
                    if campaign.platforms == None or CLIENT_PLATFORM_ANDROID in campaign.platforms:
                        emails.append({
                            'email_addr': campaign.account.email_address,
                            'body': [
                                ['plain', psi_templates.get_plaintext_android_attachment_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)],
                                ['html', psi_templates.get_html_android_attachment_email_content(
                                                campaign.s3_bucket_name,
                                                campaign.languages)]
                            ],
                            'attachments': [
                                [campaign.s3_bucket_name,
                                 psi_ops_s3.DOWNLOAD_SITE_ANDROID_BUILD_FILENAME,
                                 psi_ops_s3.EMAIL_RESPONDER_ANDROID_ATTACHMENT_FILENAME]
                            ],
                            'send_method': 'SMTP'
                        })

        psi_ops_s3.put_string_to_key_in_bucket(self.__aws_account,
                                               self.__automation_bucket,
                                               EMAIL_RESPONDER_CONFIG_BUCKET_KEY,
                                               json.dumps(emails, indent=2),
                                               False)  # not public

    def upgrade_all_TCS_hosts(self):
        TCS_hosts = [host for host in self.__hosts.values() if host.is_TCS]
        self.__deploy_implementation_to_hosts(TCS_hosts)

    def add_legacy_server_version(self):
        assert(self.is_locked)
        # Marks all hosts for re-deployment of server implementation
        for host in self.__hosts.values():
            if host.is_TCS:
                continue
            self.__deploy_implementation_required_for_hosts.add(host.id)
            host.log('marked for implementation deployment')

    def set_TCS_traffic_rules_set(self, traffic_rules_set):
        assert(self.is_locked)

        # Check that the input is valid JSON
        json.loads(traffic_rules_set)

        self.__TCS_traffic_rules_set = traffic_rules_set

        self.__deploy_data_required_for_all = True

    def set_TCS_OSL_config(self, OSL_config):
        assert(self.is_locked)

        # Check that the input is valid JSON
        json.loads(OSL_config)

        self.__TCS_OSL_config = OSL_config

        self.__deploy_data_required_for_all = True

        for propagation_channel_id in self.__propagation_channels:
            self.__deploy_pave_osls_required_for_propagation_channels.add(propagation_channel_id)

    def set_TCS_tactics_config_template(self, tactics_config_template):
        assert(self.is_locked)

        # Check that the input is valid JSON
        json.loads(tactics_config_template)

        self.__TCS_tactics_config_template = tactics_config_template

        self.__deploy_data_required_for_all = True

    def set_TCS_psiphond_config_values(self, psiphond_config_values):
        assert(self.is_locked)
        assert(isinstance(psiphond_config_values, dict))

        self.__TCS_psiphond_config_values = psiphond_config_values

        for host in self.__hosts.values():
            if host.is_TCS:
                self.__deploy_implementation_required_for_hosts.add(host.id)

    def set_TCS_blocklist_csv(self, blocklist_csv):
        assert(self.is_locked)

        # Check that the CSV is valid
        csvreader = csv.reader(blocklist_csv.split('\n'), delimiter=',')
        for row in csvreader:
            if row:
                assert(len(row) == 3)

        self.__TCS_blocklist_csv = blocklist_csv

        self.__deploy_data_required_for_all = True

    def add_TCS_server_version(self):
        assert(self.is_locked)
        # Marks all hosts for re-deployment of server implementation
        for host in self.__hosts.values():
            if host.is_TCS:
                self.__deploy_implementation_required_for_hosts.add(host.id)
                host.log('marked for implementation deployment')

    def add_client_version(self, platform, description):
        assert(self.is_locked)
        assert(platform in [CLIENT_PLATFORM_WINDOWS, CLIENT_PLATFORM_ANDROID])
        # Records the new version number to trigger upgrades
        next_version = 1
        if len(self.__client_versions[platform]) > 0:
            next_version = int(self.__client_versions[platform][-1].version) + 1
        client_version = ClientVersion(str(next_version), description)
        self.__client_versions[platform].append(client_version)
        # Mark deploy flag to rebuild and upload all clients
        for sponsor in self.__sponsors.values():
            for campaign in sponsor.campaigns:
                self.__deploy_builds_required_for_campaigns[platform].add(
                        (campaign.propagation_channel_id, sponsor.id))
                # Don't log this, too much noise
                #campaign.log('marked for build and publish (upgraded %s client)' % (platform,))
        # Need to deploy data as well for auto-update
        self.__deploy_data_required_for_all = True

    def get_server_entry(self, server_id):
        server = list(filter(lambda x: x.id == server_id, self.__servers.values()))[0]
        return self.__get_encoded_server_entry(server)

    def deploy_implementation_and_data_for_host_with_server(self, server_id):
        server = list(filter(lambda x: x.id == server_id, self.__servers.values()))[0]
        host = list(filter(lambda x: x.id == server.host_id, self.__hosts.values()))[0]
        servers = [server for server in self.__servers.values() if server.host_id == host.id]
        psi_ops_deploy.deploy_implementation(
            host,
            servers,
            self.__get_own_encoded_server_entries_for_host(host.id),
            self.__server_entry_signing_key_pair[0],
            self.__discovery_strategy_value_hmac_key,
            self.__dsl_server_ca_cert,
            plugins,
            self.__TCS_psiphond_config_values)
        psi_ops_deploy.deploy_data(
            host,
            self.__compartmentalize_data_for_host(host.id, host.is_TCS),
            self.__TCS_traffic_rules_set,
            self.__TCS_OSL_config,
            self.__TCS_tactics_config_template,
            self.__TCS_blocklist_csv)

    def deploy_implementation_and_data_for_propagation_channel(self, propagation_channel_name):
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        servers = [server for server in self.__servers.values() if server.propagation_channel_id == propagation_channel.id]
        for server in servers:
            self.deploy_implementation_and_data_for_host_with_server(server.id)

    def set_aws_account(self, access_id, secret_key):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__aws_account,
            access_id=access_id, secret_key=secret_key)

    def upsert_provider_rank(self, provider, rank, propagation_channel_name=None):
        '''
        Inserts or updates a Provider-Rank entry. The "key" for an entry is provider.
        rank: the higher the score, the more the provider will be preferred when
            provideres are being randomly selected among.
        '''
        assert(self.is_locked)
        if provider not in ProviderRank.provider_values:
            raise ValueError('bad provider value: %s' % provider)

        propagation_channel_id = None
        if propagation_channel_name:
            propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
            propagation_channel_id = propagation_channel.id

        pr = ProviderRank()
        found = False
        for existing_pr in self.__provider_ranks:
            if existing_pr.provider == provider and existing_pr.propagation_channel_id == propagation_channel_id:
                pr = existing_pr
                found = True
                break

        if not found:
            self.__provider_ranks.append(pr)

        psi_utils.update_recordtype(
            pr,
            provider=provider, rank=rank, propagation_channel_id=propagation_channel_id)

    def __get_provider_ranks_for_propagation_channel(self, propagation_channel):
        if not propagation_channel:
            return [r for r in self.__provider_ranks if r.propagation_channel_id is None]

        merged = {}
        for rank in self.__provider_ranks:
            if rank.propagation_channel_id is None:
                merged[rank.provider] = ProviderRank(rank.provider, rank.rank, None)

        for rank in self.__provider_ranks:
            if rank.propagation_channel_id == propagation_channel.id:
                merged[rank.provider] = ProviderRank(rank.provider, rank.rank, rank.propagation_channel_id)

        return list(merged.values())

    def set_linode_account(self, api_key, base_id, base_ip_address, base_ssh_port,
                           base_root_password, base_stats_username, base_host_public_key,
                           base_known_hosts_entry, base_rsa_private_key, base_rsa_public_key,
                           base_tarball_path, api_token):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__linode_account,
            api_key=api_key, base_id=base_id, base_ip_address=base_ip_address,
            base_ssh_port=base_ssh_port, base_root_password=base_root_password,
            base_stats_username=base_stats_username, base_host_public_key=base_host_public_key,
            base_known_hosts_entry=base_known_hosts_entry, base_rsa_private_key=base_rsa_private_key,
            base_rsa_public_key=base_rsa_public_key, base_tarball_path=base_tarball_path, api_token=api_token)

    def set_digitalocean_account(self, client_id, api_key, base_id, base_size_id, base_region_id, base_ssh_port,
                                 base_stats_username, base_host_public_key,
                                 base_rsa_private_key, ssh_key_template_id):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__digitalocean_account,
            client_id=client_id, api_key=api_key, base_id=base_id,
            base_size_id=base_size_id, base_region_id=base_region_id, base_ssh_port=base_ssh_port,
            base_stats_username=base_stats_username, base_host_public_key=base_host_public_key,
            base_rsa_private_key=base_rsa_private_key, ssh_key_template_id=ssh_key_template_id)

    def set_vpsnet_account(self, account_id, api_key, api_base_url, base_ssh_port,
                           base_root_password, base_stats_username,
                           base_cloud_id, base_system_template, base_ssd_plan):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__vpsnet_account,
            account_id=account_id, api_key=api_key, api_base_url=api_base_url,
            base_ssh_port=base_ssh_port, base_root_password=base_root_password,
            base_stats_username=base_stats_username, base_cloud_id=base_cloud_id,
            base_system_template=base_system_template, base_ssd_plan=base_ssd_plan)

    def set_vps247_account(self, account_id, api_key, api_base_url, base_ssh_port,
                        base_root_password, base_stats_username,
                        base_rsa_private_key, base_region_id, base_package_id):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__vps247_account,
            account_id=account_id, api_key=api_key, api_base_url=api_base_url, base_ssh_port=base_ssh_port,
            base_root_password=base_root_password, base_stats_username=base_stats_username,
            base_rsa_private_key=base_rsa_private_key,
            base_region_id=base_region_id, base_package_id=base_package_id)

    def upsert_elastichosts_account(self, zone, uuid, api_key, base_drive_id,
                                    cpu, mem, base_host_public_key, root_username,
                                    base_root_password, base_ssh_port, stats_username, rank):
        '''
        Inserts or updates an ElasticHosts account information entry. The "key"
        for an entry is zone+uuid.
        rank: the higher the score, the more the account will be preferred when
            the ElasticHosts accounts are being randomly selected among.
        '''
        assert(self.is_locked)
        if zone not in ElasticHostsAccount.zone_values:
            raise ValueError('bad zone value: %s' % zone)

        acct = ElasticHostsAccount()
        found = False
        for existing_acct in self.__elastichosts_accounts:
            if existing_acct.zone == zone and existing_acct.uuid == uuid:
                acct = existing_acct
                found = True
                break

        if not found:
            self.__elastichosts_accounts.append(acct)

        psi_utils.update_recordtype(
            acct,
            zone=zone, uuid=uuid,
            api_key=acct.api_key if api_key is None else api_key,
            base_drive_id=acct.base_drive_id if base_drive_id is None else base_drive_id,
            cpu=acct.cpu if cpu is None else cpu,
            mem=acct.mem if mem is None else mem,
            base_host_public_key=acct.base_host_public_key if base_host_public_key is None else base_host_public_key,
            root_username=acct.root_username if root_username is None else root_username,
            base_root_password=acct.base_root_password if base_root_password is None else base_root_password,
            base_ssh_port=acct.base_ssh_port if base_ssh_port is None else base_ssh_port,
            stats_username=acct.stats_username if stats_username is None else stats_username,
            rank=acct.rank if rank is None else rank)

    def set_automation_bucket(self, bucket):
        assert(self.is_locked)
        self.__automation_bucket = bucket
        self.__deploy_email_config_required = True
        # TODO: Log the change? Where?

    def set_stats_server_account(self, ip_address, ssh_port,
                                 ssh_username, ssh_password, ssh_host_key):
        assert(self.is_locked)
        psi_utils.update_recordtype(
            self.__stats_server_account,
            ip_address=ip_address, ssh_port=ssh_port, ssh_username=ssh_username,
            ssh_password=ssh_password, ssh_host_key=ssh_host_key)

    def add_speed_test_url(self, server_address, server_port, request_path):
        assert(self.is_locked)
        if (server_address, server_port, request_path) not in [
                (s.server_address, s.server_port, s.request_path) for s in self.__speed_test_urls]:
            self.__speed_test_urls.append(SpeedTestURL(server_address, server_port, request_path))
            self.__deploy_data_required_for_all = True

    def __get_encoded_server_entry(self, server):

        # TCS web server certificate has PEM headers and newlines, so strip those now
        # for legacy format compatibility
        web_server_certificate = server.web_server_certificate
        host = self.get_host_for_server(server)
        if host and host.is_TCS:
            web_server_certificate = ''.join(server.web_server_certificate.split('\n')[1:-2])

        # Double-check that we're not giving our blank server credentials
        # ...this has happened in the past when following manual build steps
        assert(len(server.ip_address) > 1)
        assert(len(server.web_server_port) > 1)
        assert(len(server.web_server_secret) > 1)
        assert(len(web_server_certificate) > 1)

        # Except for legacy VPN servers, we now exclude the fields required
        # for using the legacy "web" API. All tunnel-core clients with the
        # following code support and prefer the "ssh" API, and all but legacy
        # VPN servers support the ssh API:
        #
        # https://github.com/Psiphon-Labs/psiphon-tunnel-core/commit/521681930a08ae6672429fce9445bd4925adf263
        #
        # Omitting the web server certificate value significantly reduces the
        # size of server entries.
        #
        # web_server_secret is still required in the ssh API.

        include_web_api_fields = (server.capabilities['handshake'] and server.capabilities['VPN'])

        # Extended (i.e., new) entry fields are in a JSON string
        extended_config = {}

        # NOTE: also putting original values in extended config for easier parsing for new clients
        extended_config['ipAddress'] = server.ip_address
        extended_config['webServerSecret'] = server.web_server_secret
        if include_web_api_fields:
            extended_config['webServerPort'] = server.web_server_port
            extended_config['webServerCertificate'] = web_server_certificate

        extended_config['sshPort'] = int(server.ssh_port) if server.ssh_port else 0
        extended_config['sshUsername'] = server.ssh_username if server.ssh_username else ''
        extended_config['sshPassword'] = server.ssh_password if server.ssh_password else ''

        extended_config['sshHostKey'] = ''
        if server.ssh_host_key:
            ssh_host_key_type, extended_config['sshHostKey'] = server.ssh_host_key.split(' ')
            assert(ssh_host_key_type == 'ssh-rsa')

        extended_config['sshObfuscatedPort'] = int(server.ssh_obfuscated_port) if server.ssh_obfuscated_port else 0
        # Use the latest alternate port unless tunneling through meek
        if server.alternate_ssh_obfuscated_ports and not (server.capabilities['FRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK-SESSION-TICKET']):
            extended_config['sshObfuscatedPort'] = int(server.alternate_ssh_obfuscated_ports[-1])
        extended_config['sshObfuscatedKey'] = server.ssh_obfuscated_key if server.ssh_obfuscated_key else ''

        # To minimize server entry size, unused fields are now omitted. (The
        # size savings is relatively small for now, until we retire the
        # web_server_certificate field -- the two copies of which dominate the
        # server entry size.)
        #
        # Previously, unused meek fields were populated with blank values.
        # Tunnel-core clients will automatically provide zero values for
        # omitted fields. Legacy clients do not reference these meek fields
        # unless the server entry has a meek capability; and legacy clients
        # predate QUIC, TapDance, and Conjure-bsed protocols.
        #
        # Certain potentially unused fields _are_ referenced by legacy code, for
        # example sshPort, so we still populate these with blank values.
        #
        # Windows legacy: https://github.com/Psiphon-Inc/psiphon-windows/blob/master/src/serverlist.cpp#L639-L676
        #
        # Android legacy: https://github.com/Psiphon-Inc/psiphon-android-historical/blob/1820ddf294c26e0f32b8bbeca6285f38f8449243/PsiphonAndroidLibrary/src/com/psiphon3/psiphonlibrary/ServerInterface.java#L1931-L1968

        if server.ssh_obfuscated_quic_port:
            extended_config['sshObfuscatedQUICPort'] = int(server.ssh_obfuscated_quic_port)

        if server.ssh_obfuscated_tls_port:
            extended_config['TlsOSSHPort'] = int(server.ssh_obfuscated_tls_port)

        if server.ssh_obfuscated_shadowsocks_port:
            extended_config['SshShadowsocksPort'] = int(server.ssh_obfuscated_shadowsocks_port)
            extended_config['SshShadowsocksKey'] = server.shadowsocks_key if server.shadowsocks_key else ''

        if server.ssh_obfuscated_tapdance_port:
            extended_config['sshObfuscatedTapdancePort'] = int(server.ssh_obfuscated_tapdance_port)

        if server.ssh_obfuscated_conjure_port:
            extended_config['sshObfuscatedConjurePort'] = int(server.ssh_obfuscated_conjure_port)

        host = self.__hosts[server.host_id]
        extended_config['region'] = host.region

        server_capabilities = copy_server_capabilities(server.capabilities) if server.capabilities else None
        if server_capabilities and server_capabilities['UNFRONTED-MEEK'] and int(host.meek_server_port) == 443:
            server_capabilities['UNFRONTED-MEEK'] = False
            server_capabilities['UNFRONTED-MEEK-HTTPS'] = True

        if host.meek_server_port:
            extended_config['meekServerPort'] = int(host.meek_server_port)
        if host.meek_server_obfuscated_key:
            extended_config['meekObfuscatedKey'] = host.meek_server_obfuscated_key
        if host.meek_server_fronting_domain:
            extended_config['meekFrontingDomain'] = host.meek_server_fronting_domain
        if host.meek_server_fronting_host:
            extended_config['meekFrontingHost'] = host.meek_server_fronting_host
        if host.meek_cookie_encryption_public_key:
            extended_config['meekCookieEncryptionPublicKey'] = host.meek_cookie_encryption_public_key

        if host.meek_server_fronting_domain:
            # Copy the set to avoid shuffling the original
            alternate_meek_fronting_addresses = list(self.__alternate_meek_fronting_addresses[host.meek_server_fronting_domain])
            if len(alternate_meek_fronting_addresses) > 0:
                random.shuffle(alternate_meek_fronting_addresses)
                extended_config['meekFrontingAddresses'] = alternate_meek_fronting_addresses[:3]

            extended_config['meekFrontingAddressesRegex'] = self.__alternate_meek_fronting_addresses_regex[host.meek_server_fronting_domain]
            extended_config['meekFrontingDisableSNI'] = self.__meek_fronting_disable_SNI[host.meek_server_fronting_domain]

        if host.alternate_meek_server_fronting_hosts:
            # Copy the set to avoid shuffling the original
            alternate_meek_server_fronting_hosts = list(host.alternate_meek_server_fronting_hosts)
            random.shuffle(alternate_meek_server_fronting_hosts)
            extended_config['meekFrontingHosts'] = alternate_meek_server_fronting_hosts[:3]
            if server_capabilities['FRONTED-MEEK']:
                server_capabilities['FRONTED-MEEK-HTTP'] = True

        if host.server_entry_provider_id:
            extended_config['providerID'] = host.server_entry_provider_id

        if host.fronting_provider_id:
            extended_config['frontingProviderID'] = host.fronting_provider_id

        if host.tactics_request_public_key:
            extended_config['tacticsRequestPublicKey'] = host.tactics_request_public_key
        if host.tactics_request_obfuscated_key:
            extended_config['tacticsRequestObfuscatedKey'] = host.tactics_request_obfuscated_key

        if server_capabilities['INPROXY-WEBRTC-SSH'] or server_capabilities['INPROXY-WEBRTC-OSSH'] or server_capabilities['INPROXY-WEBRTC-QUIC-OSSH'] or server_capabilities['INPROXY-WEBRTC-FRONTED-MEEK-OSSH']:
            if host.inproxy_server_public_key and host.inproxy_server_obfuscation_root_secret:
                extended_config['inproxySessionPublicKey'] = host.inproxy_server_public_key
                extended_config['inproxySessionRootObfuscationSecret'] = host.inproxy_server_obfuscation_root_secret
                extended_config['tag'] = self.__get_server_tag(server)
            if server.ssh_inproxy_webrtc_port:
                extended_config['inproxySSHPort'] = int(server.ssh_inproxy_webrtc_port)
            if server.ssh_obfuscated_inproxy_webrtc_port:
                extended_config['inproxyOSSHPort'] = int(server.ssh_obfuscated_inproxy_webrtc_port)
            if server.ssh_obfuscated_quic_inproxy_webrtc_port:
                extended_config['inproxyQUICPort'] = int(server.ssh_obfuscated_quic_inproxy_webrtc_port)

        light_dial_authorization = self.__get_light_dial_authorization(host, server)
        if light_dial_authorization:
            extended_config['lightDialAuthorization'] = base64.b64encode(light_dial_authorization).decode()
            if psi_ops_deploy.server_runs_light_tls(server):
                extended_config['lightTlsSSHPort'] = int(server.light_tls_ssh_port)
            if psi_ops_deploy.server_runs_light_quic(server):
                extended_config['lightQuicSSHPort'] = int(server.light_quic_ssh_port)
        if server_capabilities:
            # Advertise only the Light protocols the dial authorization covers.
            for capability in psi_ops_deploy.LIGHT_TLS_EGRESS_TUNNEL_PROTOCOLS:
                if not light_dial_authorization or 'lightTlsSSHPort' not in extended_config:
                    server_capabilities[capability] = False
            for capability in psi_ops_deploy.LIGHT_QUIC_EGRESS_TUNNEL_PROTOCOLS:
                if not light_dial_authorization or 'lightQuicSSHPort' not in extended_config:
                    server_capabilities[capability] = False

        # Don't include this capability in server entries
        server_capabilities.pop('FRONTED-MEEK-BROKER')

        extended_config['capabilities'] = [capability for capability, enabled in server_capabilities.items() if enabled] if server_capabilities else []

        if host.passthrough_address is not None and len(host.passthrough_address) > 0:
            masked_capabilities = []
            for capability in extended_config['capabilities']:
                if psi_ops_deploy.server_entry_capability_supports_passthrough(capability):
                    capability += '-PASSTHROUGH-v2' if host.passthrough_version == 2 else '-PASSTHROUGH'
                masked_capabilities.append(capability)
            extended_config['capabilities'] = masked_capabilities

        if host.limit_quic_versions:
            extended_config['limitQUICVersions'] = host.limit_quic_versions

        if not host.enable_gquic:
            extended_config['capabilities'] = ['QUICv1' if capability == 'QUIC' else capability for capability in extended_config['capabilities']]

        extended_config['configurationVersion'] = server.configuration_version

        # To minimize server entry size, we now stub in minimal placeholders
        # for the legacy prefix of space-delimited field values. Only legacy
        # VPN Windows clients use these values. All tunnel-core clients still
        # expect a prefix of 5 space delimited fields when parsing server
        # entries. It is sufficient to use single character placeholders as
        # values, which will be ignored.

        prefix_ip_address = '0'
        prefix_web_server_port = '0'
        prefix_web_server_secret = '0'
        prefix_web_server_certificate = '0'

        if include_web_api_fields:
            prefix_ip_address = server.ip_address
            prefix_web_server_port = server.web_server_port
            prefix_web_server_secret = server.web_server_secret
            prefix_web_server_certificate = web_server_certificate

        # If an explicit tag is included in the server entry, the webServerSecret is not needed.
        if 'tag' in extended_config and 'webServerSecret' in extended_config:
            extended_config.pop('webServerSecret')

        encoded_server_entry = binascii.hexlify('{} {} {} {} {}'.format(
                                    prefix_ip_address,
                                    prefix_web_server_port,
                                    prefix_web_server_secret,
                                    prefix_web_server_certificate,
                                    json.dumps(extended_config)).encode()).decode()

        # The following server entries will be signed, once server_entry_signing_key_pair is initialized:
        # entries embedded in client builds; entries paved into remote and obfuscated server lists; entries
        # used in test_server; discovery entries paved into psinet for psiphond.
        #
        # The following will _not_ be signed: discovery entries issued by legacy, psi_web-based servers.

        if self.__server_entry_signing_key_pair != None:
            encoded_server_entry = self.sign_encoded_server_entry(encoded_server_entry)

        return encoded_server_entry

    def __get_light_dial_authorization(self, host, server):
        # Covers the host's Light certificate, obfuscation secret and ports.
        if (self.__light_dial_authorization_signing_key_pair is None or
                not psi_ops_deploy.server_runs_light(server) or
                not host.light_certificate or
                not host.light_root_obfuscation_secret):
            return None
        certificate = x509.load_pem_x509_certificate(host.light_certificate.encode())
        verify_pin = hashlib.sha256(certificate.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest()
        return sign_light_dial_authorization(
            self.__light_dial_authorization_signing_key_pair[1],
            ipaddress.ip_address(server.ip_address).packed,
            verify_pin,
            binascii.unhexlify(host.light_root_obfuscation_secret),
            int(server.light_tls_ssh_port) if psi_ops_deploy.server_runs_light_tls(server) else 0,
            int(server.light_quic_ssh_port) if psi_ops_deploy.server_runs_light_quic(server) else 0)

    def sign_encoded_server_entry(self, encoded_server_entry):
        server_entry_signer_binary = 'server-entry-signer.exe'
        if os.name == 'posix':
            server_entry_signer_binary = 'server-entry-signer'
        args = [os.path.join('.', server_entry_signer_binary), 'sign']
        env = {'SIGNER_PUBLIC_KEY': str(self.__server_entry_signing_key_pair[0]),
               'SIGNER_PRIVATE_KEY': str(self.__server_entry_signing_key_pair[1]),
               'SIGNER_SERVER_ENTRY': encoded_server_entry}
        return subprocess.Popen(args, env=env, stdout=subprocess.PIPE).communicate()[0].decode().strip()

    def __get_encoded_server_list(self, propagation_channel_id,
                                  client_ip_address_strategy_value=None, event_logger=None, discovery_date=None, test=False, include_propagation_servers=True, client_platform=None):
        if not client_ip_address_strategy_value:
            # embedded (propagation) server list
            # output all servers for propagation channel ID with no discovery date
            # NEW: include a random selection of permanent servers for greater load balancing
            permanent_server_ids = [server.id for server in self.__servers.values()
                                    if server.propagation_channel_id != propagation_channel_id
                                    and server.is_permanent]
            random.shuffle(permanent_server_ids)
            if client_platform == CLIENT_PLATFORM_WINDOWS:
                permanent_server_ids = permanent_server_ids[0:100]
            else:
                permanent_server_ids = permanent_server_ids[0:400]

            servers = [server for server in self.__servers.values()
                       if (server.propagation_channel_id == propagation_channel_id and
                           (server.is_permanent or (server.is_embedded and include_propagation_servers)))
                       or (not test and (server.id in permanent_server_ids))]
        else:
            # discovery case
            if not discovery_date:
                discovery_date = datetime.datetime.now()


            # All discovery servers that are discoverable on this day are eligable for discovery.
            # Note: use used to compartmentalize this list by propagation channel, but now we
            # do not, making more discovery servers more broadly available and feeding into
            # the following discovery strategies.

            candidate_servers = [server for server in self.__servers.values()
                                 if server.discovery_date_range is not None and
                                 server.discovery_date_range[0] <= discovery_date < server.discovery_date_range[1]]

            servers = psi_ops_discovery.select_servers(candidate_servers, client_ip_address_strategy_value)

        # optional logger (used by server to log each server IP address disclosed)
        if event_logger:
            for server in servers:
                event_logger(server.ip_address)
        return ([self.__get_encoded_server_entry(server) for server in servers],
                [server.egress_ip_address for server in servers])

    def __get_sponsor_home_pages(self, sponsor_id, region, client_platform):
        # Web server support function: fails gracefully
        if sponsor_id not in self.__sponsors:
            return []
        sponsor = self.__sponsors[sponsor_id]
        sponsor_home_pages = []
        home_pages = sponsor.home_pages
        if client_platform in (CLIENT_PLATFORM_ANDROID, CLIENT_PLATFORM_IOS):
            if sponsor.mobile_home_pages:
                home_pages = sponsor.mobile_home_pages
        # case: lookup succeeded and corresponding region home page found
        if region in home_pages:
            sponsor_home_pages = [home_page.url for home_page in home_pages[region]]
        # case: lookup failed or no corresponding region home page found --> use default
        if not sponsor_home_pages and 'None' in home_pages:
            sponsor_home_pages = [home_page.url for home_page in home_pages['None']]
        # client_region query parameter substitution
        sponsor_home_pages = [sponsor_home_page.replace('client_region=XX', 'client_region=' + region)
                                for sponsor_home_page in sponsor_home_pages]
        return sponsor_home_pages

    def __check_upgrade(self, platform, client_version):
        # check last version number against client version number
        # assumes versions list is in ascending version order
        if not self.__client_versions.get(platform):
            return None
        last_version = self.__client_versions[platform][-1].version
        if int(last_version) > int(client_version):
            return last_version
        return None

    def handshake(self, server_ip_address, client_ip_address_strategy_value,
                  client_region, propagation_channel_id, sponsor_id,
                  client_platform_string, client_version, event_logger=None):
        # Legacy handshake output is a series of Name:Value lines returned to
        # the client. That format will continue to be supported (old client
        # versions expect it), but the new format of a JSON-ified object will
        # also be output.

        config = {}

        # Match a client platform to client_platform_string
        platform = CLIENT_PLATFORM_WINDOWS
        if CLIENT_PLATFORM_ANDROID.lower() in client_platform_string.lower():
            platform = CLIENT_PLATFORM_ANDROID
        elif client_platform_string.startswith(CLIENT_PLATFORM_IOS):
            platform = CLIENT_PLATFORM_IOS

        if sponsor_id not in self.__sponsors and self.__default_sponsor_id and self.__default_sponsor_id in self.__sponsors:
            sponsor_id = self.__default_sponsor_id

        # Randomly choose one landing page from a set of landing pages
        # to give the client to open when connection established
        homepages = self.__get_sponsor_home_pages(sponsor_id, client_region, platform)
        random.shuffle(homepages)
        config['homepages'] = homepages

        # Tell client if an upgrade is available
        config['upgrade_client_version'] = self.__check_upgrade(platform, client_version)

        # Discovery
        # NOTE: Clients are expecting at least an empty list
        config['encoded_server_list'] = []
        if client_ip_address_strategy_value:
            config['encoded_server_list'], _ = \
                        self.__get_encoded_server_list(
                                                    propagation_channel_id,
                                                    client_ip_address_strategy_value,
                                                    event_logger=event_logger)

        # VPN relay protocol info
        # Note: The VPN PSK will be added in higher up the call stack

        # SSH relay protocol info
        #
        # SSH Session ID is a randomly generated unique ID used for
        # client-side session duration reporting
        #
        server = next(server for server in self.__servers.values()
                      if server.internal_ip_address == server_ip_address)

        config['ssh_username'] = server.ssh_username
        config['ssh_password'] = server.ssh_password
        ssh_host_key_type, config['ssh_host_key'] = server.ssh_host_key.split(' ')
        assert(ssh_host_key_type == 'ssh-rsa')
        config['ssh_session_id'] = binascii.hexlify(os.urandom(8)).decode()
        if server.ssh_port:
            config['ssh_port'] = int(server.ssh_port)
        if server.ssh_obfuscated_port:
            config['ssh_obfuscated_port'] = int(server.ssh_obfuscated_port)
            config['ssh_obfuscated_key'] = server.ssh_obfuscated_key
        if server.alternate_ssh_obfuscated_ports and not (server.capabilities['FRONTED-MEEK'] or server.capabilities['UNFRONTED-MEEK']):
            config['ssh_obfuscated_port'] = int(server.alternate_ssh_obfuscated_ports[-1])
            config['ssh_obfuscated_key'] = server.ssh_obfuscated_key

        # If there are speed test URLs, select one at random and return it
        if self.__speed_test_urls:
            speed_test_url = random.choice(self.__speed_test_urls)
            config['speed_test_url'] = {
                'server_address': speed_test_url.server_address,
                # For backwards-compatibility reasons, this can't be cast to int
                'server_port': speed_test_url.server_port,
                'request_path': speed_test_url.request_path
            }

        return config

    def get_host_by_provider_id(self, provider_id):
        for host in self.__hosts.values():
            if host.provider_id and host.provider_id == provider_id:
                return host

    def get_host_for_server(self, server):
        return self.__hosts[server.host_id]

    def get_hosts(self):
        return list(self.__hosts.values())

    def get_servers(self):
        return list(self.__servers.values())

    def get_servers_newer_than(self, newer_than_datetime=datetime.datetime.now()-datetime.timedelta(days=1)):
        # This only take datetime object for the time or default to 1 day ago
        # Use datetime.datetime(2024, 03, 17, 0, 30, 0, 0) to generate datetime object
        return [server for server in self.__servers.values() if [log for log in server.logs if 'created' in log][0][0] > newer_than_datetime]

    def get_propagation_channels(self):
        return list(self.__propagation_channels.values())

    def get_sponsors(self):
        return list(self.__sponsors.values())

    def __compartmentalize_data_for_host(self, host_id, is_TCS, discovery_date=datetime.datetime.now()):
        # Create a compartmentalized database with only the information needed by a particular host
        # - all propagation channels because any client may connect to servers on this host
        # - host data
        #   only region info is required for discovery
        # - servers data
        #   omit discovery servers not on this host whose discovery time period has elapsed
        #   also, omit propagation servers not on this host
        #   (not on this host --> because servers on this host still need to run, even if not discoverable)
        # - send home pages for all sponsors, but omit names, banners, campaigns
        # - send versions info for upgrades

        if is_TCS:
            return self.__compartmentalize_data_for_tcs(discovery_date)

        copy = PsiphonNetwork(initialize_plugins=False)

        for propagation_channel in self.__propagation_channels.values():
            copy.__propagation_channels[propagation_channel.id] = PropagationChannel(
                                                                    propagation_channel.id,
                                                                    '',  # Omit name
                                                                    '',  # Omit mechanism type
                                                                    '',  # Omit propagator_managed_upgrades
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit server ages
                                                                    '',  # Omit server ages
                                                                    '')  # Omit server ages

        for host in self.__hosts.values():
            copy.__hosts[host.id] = Host(
                                        host.id,
                                        host.is_TCS,
                                        '',  # Omit: TCS_type isn't needed
                                        '',  # Omit: provider isn't needed
                                        '',  # Omit: provider_id isn't needed
                                        '',  # Omit: ip_address isn't needed
                                        '',  # Omit: ssh_port isn't needed
                                        '',  # Omit: root ssh_username isn't needed
                                        '',  # Omit: root ssh_password isn't needed
                                        '',  # Omit: ssh_host_key isn't needed
                                        '',  # Omit: stats_ssh_username isn't needed
                                        '',  # Omit: stats_ssh_password isn't needed
                                        '',  # Omit: datacenter_name isn't needed
                                        host.region,
                                        '',  # Omit: host.ipmi_ip_address,
                                        '',  # Omit: host.ipmi_username,
                                        '',  # Omit: host.ipmi_password,
                                        '',  # Omit: host.ipmi_vpn_profile_location,
                                        host.server_entry_provider_id,
                                        host.fronting_provider_id,
                                        None, # Omit: passthrough_address isn't needed
                                        None, # Omit: passthrough_version isn't needed
                                        None, # Omit: enable_gquic isn't needed
                                        host.limit_quic_versions,
                                        host.meek_server_port,
                                        host.meek_server_obfuscated_key,
                                        host.meek_server_fronting_domain,
                                        host.meek_server_fronting_host,
                                        host.alternate_meek_server_fronting_hosts,
                                        host.meek_cookie_encryption_public_key,
                                        '',  # Omit: meek_cookie_encryption_private_key isn't needed
                                        host.tactics_request_public_key,
                                        '', # Omit: tactics_request_private_key isn't needed
                                        host.tactics_request_obfuscated_key,
                                        None, # Omit: host.inproxy_broker_session_private_key
                                        None, # Omit: host.inproxy_broker_public_key
                                        None, # Omit: host.inproxy_broker_obfuscation_root_secret
                                        None, # Omit: host.inproxy_server_session_private_key
                                        None, # Omit: host.inproxy_server_public_key
                                        None, # Omit: host.inproxy_server_obfuscation_root_secret
                                        None, # Omit: host.is_inproxy
                                        None, # Omit: host.inproxy_proxy_session_private_key
                                        None, # Omit: host.inproxy_proxy_public_key
                                        None, # Omit: run_packet_manipulator isn't needed
                                        None, # Omit: mtls_client_key isn't needed
                                        None  # Omit: mtls_client_cert isn't needed
                                        )

        for server in self.__servers.values():
            if ((server.discovery_date_range and server.host_id != host_id and server.discovery_date_range[1] <= discovery_date) or
                (not server.discovery_date_range and server.host_id != host_id)):
                continue

            copy.__servers[server.id] = Server(
                                                server.id,
                                                server.host_id,
                                                server.ip_address,
                                                server.egress_ip_address,
                                                server.internal_ip_address,
                                                server.propagation_channel_id,
                                                server.is_embedded,
                                                server.is_permanent,
                                                server.discovery_date_range,
                                                server.capabilities,
                                                server.web_server_port,
                                                server.web_server_secret,
                                                server.web_server_certificate,
                                                server.web_server_private_key,
                                                server.ssh_port,
                                                server.ssh_username,
                                                server.ssh_password,
                                                server.ssh_host_key,
                                                None,
                                                server.ssh_obfuscated_port,
                                                server.ssh_obfuscated_quic_port,
                                                server.ssh_obfuscated_tls_port,
                                                server.ssh_obfuscated_shadowsocks_port,
                                                server.ssh_obfuscated_tapdance_port,
                                                server.ssh_obfuscated_conjure_port,
                                                server.ssh_inproxy_webrtc_port,
                                                server.ssh_obfuscated_inproxy_webrtc_port,
                                                server.ssh_obfuscated_quic_inproxy_webrtc_port,
                                                server.ssh_obfuscated_key,
                                                server.shadowsocks_key,
                                                server.alternate_ssh_obfuscated_ports,
                                                None,
                                                None,
                                                server.configuration_version)

        for sponsor in self.__sponsors.values():
            sponsor_data = sponsor
            if sponsor.use_data_from_sponsor_id:
                sponsor_data = self.__sponsors[sponsor.use_data_from_sponsor_id]
            copy_sponsor = Sponsor(
                                sponsor.id,
                                '',  # Omit name
                                '',  # Omit banner
                                None,  # Omit website_banner
                                None,  # Omit website_banner_link
                                {},
                                {},
                                {},
                                [],  # Omit campaigns
                                [],
                                [])
            for region, home_pages in sponsor_data.home_pages.items():
                copy_sponsor.home_pages[region] = []
                for home_page in home_pages:
                    copy_sponsor.home_pages[region].append(SponsorHomePage(
                                                             home_page.region,
                                                             home_page.url))
            for region, mobile_home_pages in sponsor_data.mobile_home_pages.items():
                copy_sponsor.mobile_home_pages[region] = []
                for mobile_home_page in mobile_home_pages:
                    copy_sponsor.mobile_home_pages[region].append(SponsorHomePage(
                                                             mobile_home_page.region,
                                                             mobile_home_page.url))
            copy.__sponsors[copy_sponsor.id] = copy_sponsor

        for platform in self.__client_versions:
            for client_version in self.__client_versions[platform]:
                copy.__client_versions[platform].append(ClientVersion(
                                                client_version.version,
                                                ''))  # Omit description

        for speed_test_url in self.__speed_test_urls:
            copy.__speed_test_urls.append(
                SpeedTestURL(
                    speed_test_url.server_address,
                    speed_test_url.server_port,
                    speed_test_url.request_path))

        copy.__default_sponsor_id = self.__default_sponsor_id

        return jsonpickle.encode(copy)

    def __get_server_tag(self, server):
        return base64.b64encode(hmac.new(
            str(server.web_server_secret).encode(),
            msg=str(server.ip_address).encode(),
            digestmod=hashlib.sha256).digest()).decode()

    def __json_serializer(self, obj):
        # JSON serializer for datetime objects
        # to be consumed by psiphond
        if isinstance(obj, datetime.datetime):
            # psiphond json deserialization expects RFC 3339 format
            timestamp = obj.isoformat()
            if obj.tzinfo == None:
                timestamp += 'Z'
            return timestamp
        if isinstance(obj, set):
            return list(obj)
        else:
            # Handle psi_utils.recordtype() object
            # Host, Server, SponsorHomePage, ...
            return obj.todict()

    def __compartmentalize_data_for_db(self):
        psinet_copy = copy.deepcopy(self)
        psinet_copy.__deleted_hosts.clear()
        psinet_copy.__deleted_servers.clear()
        psinet_copy.__paused_hosts.clear()
        psinet_copy.__paused_servers.clear()
        psinet_copy.__hosts_to_remove_from_providers.clear()
        return psinet_copy

    def __compartmentalize_data_for_tcs(self, discovery_date=datetime.datetime.now()):
        # Create a compartmentalized database for tunnel-core-server with only the information needed by a particular host
        # - all propagation channels because any client may connect to servers on this host
        # - host data
        #   only region info is required for discovery
        # - servers data
        #   only include discovery servers whose discovery time period has not elapsed
        #   NOTE that TCS only uses psinet for discovery. Unlike legacy servers,
        #   TCS does not require its own server records in psinet.
        # - send home pages for all sponsors, but omit names, banners, campaigns
        # - send versions info for upgrades

        copy = PsiphonNetwork(initialize_plugins=False)

        for propagation_channel in self.__propagation_channels.values():
            copy.__propagation_channels[propagation_channel.id] = PropagationChannel(
                                                                    propagation_channel.id,
                                                                    '',  # Omit name
                                                                    '',  # Omit mechanism type
                                                                    '',  # Omit propagator_managed_upgrades
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit new server counts
                                                                    '',  # Omit server ages
                                                                    '',  # Omit server ages
                                                                    '')  # Omit server ages

        for sponsor in self.__sponsors.values():
            sponsor_data = sponsor
            if sponsor.use_data_from_sponsor_id:
                sponsor_data = self.__sponsors[sponsor.use_data_from_sponsor_id]
            copy_sponsor = Sponsor(
                                sponsor.id,
                                '',  # Omit name
                                '',  # Omit banner
                                None,  # Omit website_banner
                                None,  # Omit website_banner_link
                                {},
                                {},
                                {},
                                [],  # Omit campaigns
                                [],
                                [])
            for region, home_pages in sponsor_data.home_pages.items():
                copy_sponsor.home_pages[region] = []
                for home_page in home_pages:
                    copy_sponsor.home_pages[region].append(SponsorHomePage(
                                                             home_page.region,
                                                             home_page.url))
            for region, mobile_home_pages in sponsor_data.mobile_home_pages.items():
                copy_sponsor.mobile_home_pages[region] = []
                for mobile_home_page in mobile_home_pages:
                    copy_sponsor.mobile_home_pages[region].append(SponsorHomePage(
                                                             mobile_home_page.region,
                                                             mobile_home_page.url))
            for alert_reason, alert_action_urls in sponsor_data.alert_action_urls.items():
                copy_sponsor.alert_action_urls[alert_reason] = []
                for alert_action_url in alert_action_urls:
                    copy_sponsor.alert_action_urls[alert_reason].append(alert_action_url)
            copy.__sponsors[copy_sponsor.id] = copy_sponsor.todict()

        for platform in self.__client_versions:
            for client_version in self.__client_versions[platform]:
                copy.__client_versions[platform].append(ClientVersion(
                                                client_version.version,
                                                ''))  # Omit description

        valid_server_entry_tags = {}
        for server in self.__servers.values():
            tag = self.__get_server_tag(server)
            valid_server_entry_tags[tag] = True

        discovery_servers = []
        for server in self.__servers.values():
            if server.discovery_date_range and server.discovery_date_range[1] > discovery_date:
                discovery_server = {
                    "discovery_date_range": [server.discovery_date_range[0], server.discovery_date_range[1]],
                    "encoded_server_entry": self.__get_encoded_server_entry(server)
                }
                discovery_servers.append(discovery_server)

        return json.dumps({
            "client_versions": copy.__client_versions,
            "valid_server_entry_tags": valid_server_entry_tags,
            "discovery_servers": discovery_servers,
            "sponsors": copy.__sponsors,
            "default_sponsor_id": self.__default_sponsor_id,
            "default_alert_action_urls": self.__default_alert_action_urls
        }, default=self.__json_serializer)

    def __get_own_encoded_server_entries_for_host(self, host_id):
        own_encoded_server_entries = {}
        for server in self.__servers.values():
            if server.host_id == host_id:
                own_encoded_server_entries[self.__get_server_tag(server)] = self.__get_encoded_server_entry(server)
        return own_encoded_server_entries

    def __compartmentalize_data_for_devops_server(self):
        # The database is for DevOps and used by Nagios for testing and monitoring
        # DevOps people who needs to be able to connect to all hosts through SSH

        copy = PsiphonNetwork(initialize_plugins=False)

        for host in self.__hosts.values():
            copy.__hosts[host.id] = Host(
                                            host.id,
                                            host.is_TCS,
                                            host.TCS_type,
                                            host.provider,
                                            host.provider_id,
                                            host.ip_address,
                                            host.ssh_port,
                                            host.ssh_username,
                                            host.ssh_password,
                                            host.ssh_host_key,
                                            host.stats_ssh_username,
                                            host.stats_ssh_password,
                                            host.datacenter_name,
                                            host.region,
                                            host.ipmi_ip_address,
                                            host.ipmi_username,
                                            host.ipmi_password,
                                            host.ipmi_vpn_profile_location,
                                            host.server_entry_provider_id,
                                            host.fronting_provider_id,
                                            host.passthrough_address,
                                            host.passthrough_version,
                                            host.enable_gquic,
                                            host.limit_quic_versions,
                                            host.meek_server_port,
                                            host.meek_server_obfuscated_key,
                                            host.meek_server_fronting_domain,
                                            host.meek_server_fronting_host,
                                            host.alternate_meek_server_fronting_hosts,
                                            host.meek_cookie_encryption_public_key,
                                            '',  # Omit: meek_cookie_encryption_private_key
                                            '', '', '', # Omit: tactics fields
                                            None, # Omit: host.inproxy_broker_session_private_key
                                            None, # Omit: host.inproxy_broker_public_key
                                            None, # Omit: host.inproxy_broker_obfuscation_root_secret
                                            None, # Omit: host.inproxy_server_session_private_key isn't needed
                                            host.inproxy_server_public_key,
                                            host.inproxy_server_obfuscation_root_secret,
                                            host.is_inproxy,
                                            None, # Omit: host.inproxy_proxy_session_private_key
                                            None, # Omit: host.inproxy_proxy_public_key
                                            host.run_packet_manipulator,
                                            None, # Omit: host.mtls_client_key
                                            None  # Omit: host.mtls_client_cert
                                            )
            copy.__hosts[host.id].logs = host.logs

        for server in self.__servers.values():
            copy.__servers[server.id] = Server(
                                            server.id,
                                            server.host_id,
                                            server.ip_address,
                                            server.egress_ip_address,
                                            '',   # Omit: server.internal_ip_address,
                                            '',   # Omit: propagation_channel_id
                                            '',   # Omit: server.is_embedded,
                                            '',   # Omit: server.is_permanent,
                                            '',   # Omit: server.discovery_date_range,
                                            server.capabilities,
                                            server.web_server_port,
                                            server.web_server_secret,
                                            server.web_server_certificate,
                                            None, # Omit: server.web_server_private_key
                                            server.ssh_port,
                                            server.ssh_username,
                                            server.ssh_password,
                                            server.ssh_host_key,
                                            None, # Omit: server.TCS_ssh_private_key
                                            server.ssh_obfuscated_port,
                                            server.ssh_obfuscated_quic_port,
                                            server.ssh_obfuscated_tls_port,
                                            server.ssh_obfuscated_shadowsocks_port,
                                            server.ssh_obfuscated_tapdance_port,
                                            server.ssh_obfuscated_conjure_port,
                                            server.ssh_inproxy_webrtc_port,
                                            server.ssh_obfuscated_inproxy_webrtc_port,
                                            server.ssh_obfuscated_quic_inproxy_webrtc_port,
                                            server.ssh_obfuscated_key,
                                            server.shadowsocks_key,
                                            server.alternate_ssh_obfuscated_ports)
                                            # Omit: propagation, web server, ssh info, version
            copy.__servers[server.id].logs = server.logs

        for deleted_server in self.__deleted_servers.values():
            copy.__deleted_servers[deleted_server.id] = Server(
                                            deleted_server.id,
                                            deleted_server.host_id,
                                            deleted_server.ip_address,
                                            None,
                                            '', # Omit: deleted_server.internal_ip_address,
                                            None,
                                            '', # Omit: deleted_server.is_embedded,
                                            '', # Omit: deleted_server.is_permanent,
                                            '', # Omit: deleted_server.discovery_date_range,
                                            deleted_server.capabilities)
                                            # Omit: propagation, web server, ssh info, version
            copy.__deleted_servers[deleted_server.id].logs = deleted_server.logs

        for propagation_channel in self.__propagation_channels.values():
            copy.__propagation_channels[propagation_channel.id] = PropagationChannel(
                                        propagation_channel.id,
                                        propagation_channel.name,
                                        [],  # Omit mechanism info
                                        '',  # Omit propagator_managed_upgrades
                                        '',  # Omit new server counts
                                        '',  # Omit new server counts
                                        '',  # Omit new server counts
                                        '',  # Omit server ages
                                        '',  # Omit server ages
                                        '')  # Omit server ages

        for k,addresses in self.__alternate_meek_fronting_addresses.items():
            copy.__alternate_meek_fronting_addresses[k] = set()
            for address in addresses:
                copy.__alternate_meek_fronting_addresses[k].add(address)

        for k,regex in self.__alternate_meek_fronting_addresses_regex.items():
            copy.__alternate_meek_fronting_addresses_regex[k] = regex

        for k,v in self.__meek_fronting_disable_SNI.items():
            copy.__meek_fronting_disable_SNI[k] = v

        copy.__routes_signing_public_key = self.__split_tunnel_signature_public_key()

        for alias,id in self.__server_entry_provider_id_aliases.items():
            copy.__server_entry_provider_id_aliases[alias] = id

        for alias,id in self.__fronting_provider_id_aliases.items():
            copy.__fronting_provider_id_aliases[alias] = id

        for provider in providers:
            vars(copy)["_PsiphonNetwork__{}_account".format(provider.lower())] = vars(self)["_PsiphonNetwork__{}_account".format(provider.lower())]

        return jsonpickle.encode(copy)

    def __compartmentalize_data_for_stats_server(self):
        # The stats server needs to be able to connect to all hosts and needs
        # the information to replace server IPs with server IDs, sponsor IDs
        # with names and propagation IDs with names

        copy = PsiphonNetwork(initialize_plugins=False)

        for host in self.__hosts.values():
            copy.__hosts[host.id] = Host(
                                            host.id,
                                            host.is_TCS,
                                            '',  # Omit: host.TCS_type,
                                            host.provider,
                                            '',  # Omit: provider id isn't needed
                                            host.ip_address,
                                            host.ssh_port,
                                            '',  # Omit: root ssh username
                                            '',  # Omit: root ssh password
                                            host.ssh_host_key,
                                            host.stats_ssh_username,
                                            host.stats_ssh_password,
                                            host.datacenter_name,
                                            host.region,
                                            '',  # Omit: host.ipmi_ip_address,
                                            '',  # Omit: host.ipmi_username,
                                            '',  # Omit: host.ipmi_password,
                                            '',  # Omit: host.ipmi_vpn_profile_location,
                                            host.server_entry_provider_id,
                                            host.fronting_provider_id,
                                            None, # Omit: passthrough_address
                                            None, # Omit: passthrough_version
                                            None, # Omit: enable_gquic
                                            None, # Omit: limit_quic_versions
                                            host.meek_server_port,
                                            '',  # Omit: host.meek_server_obfuscated_key,
                                            '',  # Omit: host.meek_server_fronting_domain,
                                            '',  # Omit: host.meek_server_fronting_host,
                                            [],  # Omit: alternate_meek_server_fronting_hosts
                                            '',  # Omit: meek_cookie_encryption_public_key
                                            '',  # Omit: meek_cookie_encryption_private_key
                                            '', '', '', # Omit: tactics fields
                                            None, # Omit: host.inproxy_broker_session_private_key
                                            None, # Omit: host.inproxy_broker_public_key
                                            None, # Omit: host.inproxy_broker_obfuscation_root_secret
                                            None, # Omit: host.inproxy_server_session_private_key
                                            None, # Omit: host.inproxy_server_public_key
                                            None, # Omit: host.inproxy_server_obfuscation_root_secret
                                            host.is_inproxy,
                                            None, # Omit: host.inproxy_proxy_session_private_key
                                            None, # Omit: host.inproxy_proxy_public_key
                                            host.run_packet_manipulator,
                                            None, # Omit: host.mtls_client_key
                                            None  # Omit: host.mtls_client_cert
                                            )
            copy.__hosts[host.id].logs = host.logs

        for server in self.__servers.values():
            copy.__servers[server.id] = Server(
                                            server.id,
                                            server.host_id,
                                            server.ip_address,
                                            None, # Omit: egress_ip_address
                                            '',   # Omit: server.internal_ip_address,
                                            server.propagation_channel_id,
                                            server.is_embedded,
                                            server.is_permanent,
                                            server.discovery_date_range,
                                            server.capabilities)
                                            # Omit: propagation, web server, ssh info, version
            copy.__servers[server.id].osl_discovery_date_range = server.osl_discovery_date_range
            copy.__servers[server.id].logs = server.logs

        for deleted_server in self.__deleted_servers.values():
            copy.__deleted_servers[deleted_server.id] = Server(
                                            deleted_server.id,
                                            deleted_server.host_id,
                                            deleted_server.ip_address,
                                            None,
                                            '', # Omit: deleted_server.internal_ip_address,
                                            None,
                                            '', # Omit: deleted_server.is_embedded,
                                            '', # Omit: deleted_server.is_permanent,
                                            '', # Omit: deleted_server.discovery_date_range,
                                            deleted_server.capabilities)
                                            # Omit: propagation, web server, ssh info, version
            copy.__deleted_servers[deleted_server.id].logs = deleted_server.logs

        for propagation_channel in self.__propagation_channels.values():
            copy.__propagation_channels[propagation_channel.id] = PropagationChannel(
                                        propagation_channel.id,
                                        propagation_channel.name,
                                        [],  # Omit mechanism info
                                        '',  # Omit propagator_managed_upgrades
                                        '',  # Omit new server counts
                                        '',  # Omit new server counts
                                        '',  # Omit new server counts
                                        '',  # Omit server ages
                                        '',  # Omit server ages
                                        '')  # Omit server ages

        for sponsor in self.__sponsors.values():
            copy.__sponsors[sponsor.id] = Sponsor(
                                        sponsor.id,
                                        sponsor.name,
                                        '',     # omit banner
                                        None,   # omit website_banner
                                        None,   # omit website_banner_link
                                        {},     # omit home_pages
                                        {},     # omit mobile_home_pages
                                        {},     # omit alert_action_urls
                                        sponsor.campaigns,
                                        [],     # omit page_view_regexes
                                        [])     # omit https_request_regexes

        for alias,id in self.__server_entry_provider_id_aliases.items():
            copy.__server_entry_provider_id_aliases[alias] = id

        for alias,id in self.__fronting_provider_id_aliases.items():
            copy.__fronting_provider_id_aliases[alias] = id

        return jsonpickle.encode(copy)

    def run_command_on_host(self, host, command, muted=False):
        if type(host) == str:
            host = self.__hosts[host]
        ssh = None
        try:
            ssh = psi_ssh.SSH(
                    host.ip_address, host.ssh_port,
                    host.ssh_username, host.ssh_password,
                    host.ssh_host_key)
            return ssh.exec_command(command, muted)
        finally:
            if ssh is not None:
                try:
                    ssh.close()
                except Exception:
                    pass

    def run_command_on_hosts(self, command):

        @psi_ops_deploy.retry_decorator_returning_exception
        def do_run_command_on_host(host):
            self.run_command_on_host(host, command)

        psi_ops_deploy.run_in_parallel(20, do_run_command_on_host, self.__hosts.values())

    def copy_file_from_host(self, host, remote_source_filename, local_destination_filename):
        ssh = psi_ssh.SSH(
                host.ip_address, host.ssh_port,
                host.ssh_username, host.ssh_password,
                host.ssh_host_key)

        ssh.get_file(remote_source_filename, local_destination_filename)

    def copy_file_to_host(self, host, source_filename, dest_filename):
        ssh = psi_ssh.SSH(
                host.ip_address, host.ssh_port,
                host.ssh_username, host.ssh_password,
                host.ssh_host_key)

        ssh.put_file(source_filename, dest_filename)

    def copy_file_to_hosts(self, source_filename, dest_filename):

        @psi_ops_deploy.retry_decorator_returning_exception
        def do_copy_file_to_host(host):
            self.copy_file_to_host(host, source_filename, dest_filename)

        psi_ops_deploy.run_in_parallel(50, do_copy_file_to_host, self.__hosts.values())

    def swap_host_ip_address(self, host, new_ip_address):
        assert(self.is_locked)
        if type(host) == str:
            host = self.__hosts[host]
        server = [s for s in self.get_servers() if s.host_id == host.id][0]
        try:
            host.ip_address = new_ip_address
            server.ip_address = new_ip_address
            server.egress_ip_address = new_ip_address
            server.internal_ip_address = new_ip_address
            self.reinstall_host(host.id)
        except:
            pass

    def restore_deleted_host(self, host_id):
        assert(self.is_locked)
        try:
            deleted_host = [host for host in self.__deleted_hosts if host.id == host_id][0]
            deleted_server = [server for server in self.__deleted_servers.values() if server.host_id == host_id][0]

            # Add Restored log
            deleted_host.log('restored')
            deleted_server.log('restored')

            # Clean up old Deleted log
            for log in copy.copy(deleted_host.logs):
                if 'deleted' in log[1]:
                    deleted_host.logs.remove(log)
            for log in copy.copy(deleted_server.logs):
                if 'deleted' in log[1]:
                    deleted_server.logs.remove(log)

            self.__hosts[deleted_host.id] = deleted_host
            self.__deleted_hosts.remove(deleted_host)
            self.__servers[deleted_server.id] = self.__deleted_servers.pop(deleted_server.id)
        except:
            pass


    def __test_server(self, server, test_cases, version, test_propagation_channel_id, executable_path):

        host = self.__hosts[server.host_id]
        egress_ip_addresses = list(set([server.egress_ip_address] +
                                        [s.ip_address for s in self.get_servers() if s.host_id == host.id] +
                                        [host.ip_address]))

        if sys.platform in ['win32', 'cygwin']:
            return psi_ops_test_windows.test_server(
                                    server,
                                    self.__hosts[server.host_id],
                                    self.__get_encoded_server_entry(server),
                                    self.__server_entry_signing_key_pair[0],
                                    self.__split_tunnel_url_format(),
                                    self.__split_tunnel_signature_public_key(),
                                    self.__split_tunnel_dns_server(),
                                    version,
                                    egress_ip_addresses,
                                    test_propagation_channel_id,
                                    test_cases,
                                    executable_path)
        else:
            return psi_ops_test_tunnel_core.test_server(
                                    server,
                                    self.__hosts[server.host_id],
                                    self.__get_encoded_server_entry(server),
                                    self.__split_tunnel_url_format(),
                                    self.__split_tunnel_signature_public_key(),
                                    self.__split_tunnel_dns_server(),
                                    egress_ip_addresses,
                                    test_propagation_channel_id,
                                    test_sponsor_id='0000000000000000',
                                    client_platform='',
                                    client_version='',
                                    use_indistinguishable_tls=True,
                                    test_cases=test_cases,
                                    executable_path=os.path.join(os.path.abspath('.'), 'secrets', 'tunnel-core', 'psiphon-tunnel-core'),
                                    config_file=os.path.join(os.path.abspath('.'), 'secrets', 'tunnel-core', 'psiphon-tunnel-core.config'))

    def __test_servers(self, servers, test_cases, build_with_embedded_servers=False):
        results = {}
        passes = 0
        failures = 0
        servers_with_errors = set()

        test_propagation_channel = None
        try:
            test_propagation_channel = self.get_propagation_channel_by_name('Testing')
        except:
            pass
        test_propagation_channel_id = test_propagation_channel.id if test_propagation_channel else '00'

        version = self.__client_versions[CLIENT_PLATFORM_WINDOWS][-1].version if self.__client_versions[CLIENT_PLATFORM_WINDOWS] else 0  # This uses the Windows client

        executable_path = None
        # We will need a build if no test_cases are specified (run all tests) or if at least one of the following are requested
        if ((not build_with_embedded_servers) and
            ((True in [server.capabilities['VPN'] for server in servers])
            and (not test_cases or set(test_cases).intersection(set(['VPN']))))):
            executable_path = psi_ops_build_windows.build_client(
                                    test_propagation_channel_id,
                                    '0000000000000000', # sponsor_id
                                    None,       # banner
                                    [],         # encoded_server_list
                                    '',         # remote_server_list_signature_public_key
                                    ('','','','',''), # remote_server_list_url_split
                                    ('[{}]'), # remote_server_list_urls_json
                                    '', # OSL_root_url_split
                                    ('[{}]'), # OSL_root_urls_json
                                    None,       # server_entry_signature_public_key
                                    None,       # server_entry_exchange_obfuscation_key
                                    '',         # feedback_encryption_public_key
                                    '',         # feedback_upload_server
                                    '',         # feedback_upload_path
                                    '',         # feedback_upload_server_headers
                                    '',         # feedback_upload_urls_json
                                    '',         # info_link_url
                                    '',         # upgrade_signature_public_key
                                    ('','','','',''), # upgrade_url_split
                                    ('[{}]'), #upgrade_urls_json
                                    '',         # get_new_version_url
                                    '',         # get_new_version_email
                                    '',         # faq_url
                                    '',         # privacy_policy_url
                                    self.__split_tunnel_url_format(),
                                    self.__split_tunnel_signature_public_key(),
                                    self.__split_tunnel_dns_server(),
                                    version,
                                    False,      # propagator_managed_upgrades
                                    '',         # additional_parameters
                                    False)      # test

        for server in servers:
            result = self.__test_server(server, test_cases, version, test_propagation_channel_id, executable_path)
            results[server.id] = result
            for test_result in result.values():
                if 'FAIL' in test_result:
                    servers_with_errors.add(server.id)
                    break
        # One final pass to re-test servers that failed
        for server_id in servers_with_errors:
            server = self.__servers[server_id]
            result = self.__test_server(server, test_cases, version, test_propagation_channel_id, executable_path)
            results[server.id] = result
        # Process results
        servers_with_errors.clear()
        for server_id, result in results.items():
            for test_result in result.values():
                if 'FAIL' in test_result:
                    failures += 1
                    servers_with_errors.add(server_id)
                else:
                    passes += 1
            if server_id in servers_with_errors:
                pprint.pprint((server_id, result), stream=sys.stderr)
            else:
                pprint.pprint((server_id, result))
        sys.stderr.write('servers tested:      %d\n' % (len(servers),))
        sys.stderr.write('servers with errors: %d\n' % (len(servers_with_errors),))
        sys.stderr.write('tests passed:        %d\n' % (passes,))
        sys.stderr.write('tests failed:        %d\n' % (failures,))
        sys.stderr.write('SUCCESS\n' if failures == 0 else 'FAIL\n')
        assert(failures == 0)

    def test_server(self, server_id, test_cases=None, build_with_embedded_servers=False):
        if not server_id in self.__servers:
            print('Server "%s" not found' % (server_id,))
        elif self.__servers[server_id].propagation_channel_id == None:
            print('Server "%s" does not have a propagation channel id' % (server_id,))
        else:
            servers = [self.__servers[server_id]]
            self.__test_servers(servers, test_cases, build_with_embedded_servers)

    def test_host(self, host_id, test_cases=None):
        if not host_id in self.__hosts:
            print('Host "%s" not found' % (host_id,))
        else:
            servers = [server for server in self.__servers.values() if server.host_id == host_id and server.propagation_channel_id != None]
            self.__test_servers(servers, test_cases)

    def test_propagation_channel(self, propagation_channel_name, test_cases=None):
        propagation_channel = self.get_propagation_channel_by_name(propagation_channel_name)
        servers = [server for server in self.__servers.values() if server.propagation_channel_id == propagation_channel.id]
        self.__test_servers(servers, test_cases)

    def test_sponsor(self, sponsor_name, test_cases=None):
        sponsor = self.get_sponsor_by_name(sponsor_name)
        propagation_channel_ids = set()
        for campaign in sponsor.campaigns:
            propagation_channel_ids.add(campaign.propagation_channel_id)
        servers = [server for server in self.__servers.values()
                   if server.propagation_channel_id in propagation_channel_ids]
        self.__test_servers(servers, test_cases)

    def test_servers(self, test_cases=None):
        servers = [server for server in self.__servers.values() if server.propagation_channel_id != None]
        self.__test_servers(servers, test_cases)

    def server_distribution(self):
        users_on_host = {}
        total_users = 0
        for host in self.get_hosts():
            user_count = self.__count_users_on_host(host.id)
            total_users += user_count
            users_on_host[host.id] = user_count
        sorted_users_on_host = sorted(users_on_host.items(), key=operator.itemgetter(1))
        print('Total users: %d\n' % (total_users,))
        for host_user_count in sorted_users_on_host:
            print(host_user_count[1])

    def save(self):
        assert(self.is_locked)
        print('saving...')
        super(PsiphonNetwork, self).save()

    def reload(self):
        print('reloading...')
        self = super(PsiphonNetwork, self).load(self.is_locked)
        self.show_status()


def unit_test():
    psinet = PsiphonNetwork()
    psinet.add_propagation_channel('email-channel', ['email-autoresponder'])
    psinet.add_sponsor('sponsor1')
    psinet.set_sponsor_home_page('sponsor1', 'CA', 'http://psiphon.ca')
    psinet.add_sponsor_email_campaign('sponsor1', 'email-channel', 'get@psiphon.ca')
    psinet.show_status(verbose=True)


def create():
    # Create a new network object and persist it
    psinet = PsiphonNetwork()
    psinet.is_locked = True
    psinet.save()
    psinet.release()


def interact(lock):
    # Load an existing network object, interact with it, then save changes
    print('loading...')
    psinet = PsiphonNetwork.load(lock)
    psinet.show_status()
    import code
    try:
        code.interact(
                'Psiphon 3 Console ' +
                '(Python Version: {}.{}.{})\n'.format(sys.version_info.major, sys.version_info.minor, sys.version_info.micro) +
                '-----------------\n' +
                ('%s mode\n' % ('EDIT' if lock else 'READ-ONLY',)) +
                'Interact with the \'psinet\' object...\n',
                local=locals())
    except SystemExit as e:
        if lock:
            psinet.release()
        raise


def edit():
    interact(lock=True)


def view():
    interact(lock=False)


def test(tests):
    psinet = PsiphonNetwork.load(lock=False)
    psinet.show_status()
    psinet.test_servers(tests)


def update_external_signed_routes():
    psinet = PsiphonNetwork.load(lock=False)
    psinet.update_external_signed_routes()


def prune_all_propagation_channels():
    psinet = PsiphonNetwork.load(lock=True)
    psinet.show_status()
    try:
        # First remove hosts from providers that were marked for removal in previous prune
        psinet.remove_hosts_from_providers()

        propagation_channels = psinet._PsiphonNetwork__propagation_channels.values()
        for propagation_channel in propagation_channels:
            number_removed, number_disabled = psinet.prune_propagation_channel_servers(propagation_channel.name)
            sys.stderr.write('Pruned %d servers from %s\n' % (number_removed, propagation_channel.name))
            sys.stderr.write('Disabled %d servers from %s\n' % (number_disabled, propagation_channel.name))
        # NEW: deploy() is called by another process
        #psinet.deploy()
    finally:
        # Attempt to update the stats db immediately if required
        try:
            psinet.deploy_stats_config_if_required()
        except:
            pass
        psinet.show_status()
        psinet.release()


def replace_propagation_channel_servers(propagation_channel_name):
    psinet = PsiphonNetwork.load(lock=True)
    psinet.show_status()
    try:
        psinet.replace_propagation_channel_servers(propagation_channel_name)
    finally:
        # Attempt to update the stats db immediately
        try:
            psinet.push_stats_config()
            psinet.push_devops_config()
            psinet.push_db_config()
        except:
            pass
        psinet.show_status()
        psinet.release()


def run_deploy():
    psinet = PsiphonNetwork.load(lock=True)
    psinet.show_status()
    try:
        psinet.deploy()
    finally:
        psinet.show_status()
        psinet.release()


def find_orphans():
    psinet = PsiphonNetwork.load(lock=False)
    psinet.find_orphans()


if __name__ == "__main__":
    parser = optparse.OptionParser('usage: %prog [options]')
    parser.add_option("-r", "--read-only", dest="readonly", action="store_true",
                      help="don't lock the network object")
    parser.add_option("-t", "--test", dest="test", action="append",
                      choices=('handshake', 'VPN', 'SSH', 'OSSH', 'QUIC-OSSH', 'TLS-OSSH', 'FRONTED-MEEK-OSSH', 'FRONTED-MEEK-HTTP-OSSH', 'FRONTED-MEEK-QUIC-OSSH', 'UNFRONTED-MEEK-OSSH', 'UNFRONTED-MEEK-HTTPS-OSSH', 'UNFRONTED-MEEK-SESSION-TICKET-OSSH', 'SHADOWSOCKS-OSSH', 'TAPDANCE-OSSH', 'CONJURE-OSSH', 'INPROXY-WEBRTC-SSH', 'INPROXY-WEBRTC-OSSH', 'INPROXY-WEBRTC-QUIC-OSSH', 'INPROXY-WEBRTC-FRONTED-MEEK-OSSH'),
                      help="specify once for each of: handshake, VPN, SSH, OSSH, QUIC-OSSH, TLS-OSSH, FRONTED-MEEK-OSSH, FRONTED-MEEK-HTTP-OSSH, FRONTED-MEEK-QUIC-OSSH, UNFRONTED-MEEK-OSSH, UNFRONTED-MEEK-HTTPS-OSSH, UNFRONTED-MEEK-SESSION-TICKET-OSSH, SHADOWSOCKS-OSSH, TAPDANCE-OSSH, CONJURE-OSSH, INPROXY-WEBRTC-SSH, INPROXY-WEBRTC-OSSH, INPROXY-WEBRTC-QUIC-OSSH, INPROXY-WEBRTC-FRONTED-MEEK-OSSH")
    parser.add_option("-u", "--update-routes", dest="updateroutes", action="store_true",
                      help="update external signed routes files")
    parser.add_option("-d", "--deploy", dest="deploy", action="store_true",
                      help="run deploy")
    parser.add_option("-p", "--prune", dest="prune", action="store_true",
                      help="prune all propagation channels")
    parser.add_option("-n", "--new-servers", dest="channel", action="store", type="string",
                      help="create new servers for this propagation channel")
    parser.add_option("-o", "--orphans", dest="orphans", action="store_true",
                      help="find VPSes that are not in psinet")
    (options, _) = parser.parse_args()
    if options.orphans:
        find_orphans()
    elif options.channel:
        replace_propagation_channel_servers(options.channel)
    elif options.prune:
        prune_all_propagation_channels()
    elif options.deploy:
        run_deploy()
    elif options.updateroutes:
        update_external_signed_routes()
    elif options.test:
        test(options.test)
    elif options.readonly:
        view()
    else:
        edit()
