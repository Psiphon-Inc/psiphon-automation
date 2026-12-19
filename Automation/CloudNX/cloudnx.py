import requests
import json

###
# NOTE: Default sizing
#
# This client defaults new servers to Cloud (not Baremetal). When creating a
# Cloud Server, we default the plan (fixed instance size) to "L" (2 vCore,
# 4 GB RAM). "XL" (4 vCore, 8 GB RAM) is also supported by passing
# plan='XL' to create_server_from_appliance(). Any other value accepted by
# the CloudNX API is allowed too - it will just be forwarded as the name to
# look up via list_fixed_instance_sizes().
#
# When creating a Bare Metal Server (server_type='baremetal'), we default
# the baremetal model to "XE2356-32". Override with baremetal_model='...'.
#
# Overall default server_type is 'cloud'.
###
DEFAULT_SERVER_TYPE = 'cloud'
DEFAULT_CLOUD_PLAN = 'L'              # 2 vCore, 4 GB RAM (alt: 'XL' = 4 vCore / 8 GB)
DEFAULT_BAREMETAL_MODEL = 'XE2356-32'


class CLOUDNX:
    def __init__(self, api_key):
        self.__key = api_key
        self.__url = 'https://cloud-api.admin.fasthosts.co.uk/v1'
        self.api_key = api_key


    def _get_request(self, endpoint): #done;
        try:
            response = requests.get(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Accept': 'application/json'})

            if response.ok:
                # Success - 200 OK
                return json.loads(response.content)
            else:
                # Failure
                return response.raise_for_status()
        except Exception as e:
            raise e


    def _post_request(self, endpoint, payload=None):
        try:
            if payload != None:
                # Create resource (e.g. create server)
                response = requests.post(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Content-Type': 'application/json', 'Accept': 'application/json'}, data=payload)
            else:
                # Trigger action with no body
                response = requests.post(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Accept': 'application/json'})

            if response.ok:
                # Success - 201 Created or 202 Accepted
                return json.loads(response.content)
            else:
                return response.raise_for_status()
        except Exception as e:
            raise e


    def _put_request(self, endpoint, payload=None):
        try:
            if payload != None:
                response = requests.put(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Content-Type': 'application/json', 'Accept': 'application/json'}, data=payload)
            else:
                response = requests.put(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Accept': 'application/json'})

            if response.ok:
                # Success - 200 OK or 202 Accepted
                return json.loads(response.content)
            else:
                return response.raise_for_status()
        except Exception as e:
            raise e


    def _delete_request(self, endpoint):
        try:
            response = requests.delete(self.__url + endpoint, headers={'X-TOKEN': self.__key, 'Accept': 'application/json'})

            if response.ok:
                return True
            else:
                return response.raise_for_status()
        except Exception as e:
            raise e


    ###
    # Servers
    ###

    # listServers
    #   q: optional substring to search server fields (name, description, ip, ...)
    def list_servers(self, q=None):
        endpoint = '/servers'
        if q is not None:
            endpoint += '?q=' + requests.utils.quote(str(q))
        response = self._get_request(endpoint)
        return response


    # getServer
    def get_server(self, server_id):
        response = self._get_request('/servers/' + str(server_id))
        return response


    # getServerStatus
    def get_server_status(self, server_id):
        response = self._get_request('/servers/' + str(server_id) + '/status')
        return response


    # createServer
    #   data['name']                 - required; server name (<=128 chars)
    #   data['hardware']             - required; dict with fixed_instance_size_id OR custom vcore/cores_per_processor/ram/hdds
    #   data['appliance_id']         - required; server image/appliance ID (from list_server_appliances)
    #   data['datacenter_id']        - optional; datacenter ID (from list_datacenters)
    #   data['description']          - optional; <=256 chars
    #   data['password']             - optional; 8-64 chars, must contain uppercase, numbers, special chars
    #   data['power_on']             - optional; bool, default true
    #   data['firewall_policy_id']   - optional; firewall policy ID; "0" = all ports blocked
    #   data['monitoring_policy_id'] - optional; monitoring policy ID
    #   data['ssh_password']         - optional; bool, default true
    #   data['public_key']           - optional; array of SSH key IDs
    #   data['rsa_key']              - optional; inline public SSH key material
    #   data['user_data']            - optional; cloud-init / bootstrap script
    #   data['user_data_content_type'] - required if user_data set; sh|yaml|txt|cmd|ps1
    def create_server(self, data):
        # Accept either a dict or a pre-serialized JSON string
        if isinstance(data, dict):
            payload = json.dumps(data)
        else:
            payload = data
        response = self._post_request('/servers', payload)
        return response


    # createServer - convenience wrapper using a server image / appliance
    #
    # Sizing defaults (see note at top of file):
    #   server_type     - 'cloud' (default) or 'baremetal'
    #   plan            - Cloud plan name; defaults to DEFAULT_CLOUD_PLAN ('L').
    #                     Common values: 'L' (2 vCore / 4 GB), 'XL' (4 vCore / 8 GB).
    #                     Ignored when server_type='baremetal' or when `hardware` is
    #                     supplied explicitly.
    #   baremetal_model - Baremetal model name; defaults to DEFAULT_BAREMETAL_MODEL
    #                     ('XE2356-32'). Ignored when server_type='cloud' or when
    #                     `hardware` is supplied explicitly.
    #   hardware        - Optional explicit hardware dict, e.g.
    #                     {'fixed_instance_size_id': '...'} or
    #                     {'vcore': 2, 'cores_per_processor': 1, 'ram': 4,
    #                      'hdds': [{'size': 40, 'is_main': True}]}.
    #                     If provided, overrides plan / baremetal_model.
    def create_server_from_appliance(self, name, appliance_id,
                                     hardware=None, server_type=None, plan=None,
                                     baremetal_model=None,
                                     datacenter_id=None, description=None,
                                     password=None, power_on=True,
                                     firewall_policy_id=None, monitoring_policy_id=None,
                                     ssh_password=True, public_key=None, rsa_key=None,
                                     user_data=None, user_data_content_type=None):
        server_type = (server_type or DEFAULT_SERVER_TYPE).lower()
        if server_type not in ('cloud', 'baremetal'):
            raise ValueError("server_type must be 'cloud' or 'baremetal'")

        # Resolve hardware from the configured defaults if the caller didn't
        # provide an explicit hardware dict.
        if hardware is None:
            if server_type == 'cloud':
                plan_name = plan or DEFAULT_CLOUD_PLAN
                size_id = self.get_fixed_instance_size_id_by_name(plan_name)
                if not size_id:
                    raise ValueError("Unknown cloud plan name: '%s'" % plan_name)
                hardware = {'fixed_instance_size_id': size_id}
            else:  # baremetal
                model_name = baremetal_model or DEFAULT_BAREMETAL_MODEL
                model_id = self.get_baremetal_model_id_by_name(model_name)
                if not model_id:
                    raise ValueError("Unknown baremetal model name: '%s'" % model_name)
                hardware = {'baremetal_model_id': model_id}

        data = {
            'name': name,
            'appliance_id': appliance_id,
            'server_type': server_type,
            'hardware': hardware,
            'power_on': power_on,
            'ssh_password': ssh_password,
        }
        if datacenter_id is not None:
            data['datacenter_id'] = datacenter_id
        if description is not None:
            data['description'] = description
        if password is not None:
            data['password'] = password
        if firewall_policy_id is not None:
            data['firewall_policy_id'] = firewall_policy_id
        if monitoring_policy_id is not None:
            data['monitoring_policy_id'] = monitoring_policy_id
        if public_key is not None:
            data['public_key'] = public_key
        if rsa_key is not None:
            data['rsa_key'] = rsa_key
        if user_data is not None:
            data['user_data'] = user_data
            if user_data_content_type is None:
                raise ValueError('user_data_content_type is required when user_data is set')
            data['user_data_content_type'] = user_data_content_type

        return self.create_server(data)


    # deleteServer
    def delete_server(self, server_id, keep_ip=False):
        endpoint = '/servers/' + str(server_id)
        if keep_ip:
            endpoint += '?keep_ip=true'
        return self._delete_request(endpoint)


    ###
    # Server Actions
    ###

    # performServerAction
    #   action: POWER_ON | POWER_OFF | REBOOT
    #   method: SOFTWARE | HARDWARE (required for cloud servers on POWER_OFF/REBOOT)
    def perform_server_action(self, server_id, action, method='SOFTWARE',
                              recovery_mode=None, recovery_image_id=None):
        action = action.upper()
        if action not in ('POWER_ON', 'POWER_OFF', 'REBOOT'):
            raise ValueError("Invalid action '%s'. Must be POWER_ON, POWER_OFF or REBOOT." % action)

        data = {'action': action}

        if action in ('POWER_OFF', 'REBOOT'):
            method = (method or 'SOFTWARE').upper()
            if method not in ('SOFTWARE', 'HARDWARE'):
                raise ValueError("Invalid method '%s'. Must be SOFTWARE or HARDWARE." % method)
            data['method'] = method

        if recovery_mode is not None:
            data['recovery_mode'] = recovery_mode
        if recovery_image_id is not None:
            data['recovery_image_id'] = recovery_image_id

        return self._put_request('/servers/' + str(server_id) + '/status/action', json.dumps(data))


    # Convenience wrappers around perform_server_action
    def power_on_server(self, server_id):
        return self.perform_server_action(server_id, 'POWER_ON')

    def power_off_server(self, server_id, hardware=False):
        return self.perform_server_action(server_id, 'POWER_OFF',
                                          method='HARDWARE' if hardware else 'SOFTWARE')

    def reboot_server(self, server_id, hardware=False):
        return self.perform_server_action(server_id, 'REBOOT',
                                          method='HARDWARE' if hardware else 'SOFTWARE')


    ###
    # Server IPs
    ###

    # listServerIps
    def list_server_ips(self, server_id):
        response = self._get_request('/servers/' + str(server_id) + '/ips')
        return response


    # getServerIp
    def get_server_ip(self, server_id, ip_id):
        response = self._get_request('/servers/' + str(server_id) + '/ips/' + str(ip_id))
        return response


    ###
    # Server Image
    ###

    # getServerImage
    def get_server_image(self, server_id):
        response = self._get_request('/servers/' + str(server_id) + '/image')
        return response


    ###
    # Server Appliances (OS templates used by create_server via appliance_id)
    ###

    # listServerAppliances
    def list_server_appliances(self):
        response = self._get_request('/server_appliances')
        return response


    # getServerAppliance
    def get_server_appliance(self, appliance_id):
        response = self._get_request('/server_appliances/' + str(appliance_id))
        return response


    ###
    # Fixed Instance Sizes (plans - equivalent of VPSNET get_ssd_vps_plans)
    ###

    # listFixedInstanceSizes
    def list_fixed_instance_sizes(self):
        response = self._get_request('/servers/fixed_instance_sizes')
        return response


    # getFixedInstanceSize
    def get_fixed_instance_size(self, fixed_instance_size_id):
        response = self._get_request('/servers/fixed_instance_sizes/' + str(fixed_instance_size_id))
        return response


    ###
    # Baremetal Models (plans for server_type='baremetal')
    ###

    # listBaremetalModels
    def list_baremetal_models(self):
        response = self._get_request('/servers/baremetal_models')
        return response


    # getBaremetalModel
    def get_baremetal_model(self, baremetal_model_id):
        response = self._get_request('/servers/baremetal_models/' + str(baremetal_model_id))
        return response


    ###
    # SSH Keys
    ###

    # listSshKeys
    def list_ssh_keys(self):
        response = self._get_request('/ssh_keys')
        return response


    # getSshKey
    def get_ssh_key(self, ssh_key_id):
        response = self._get_request('/ssh_keys/' + str(ssh_key_id))
        return response


    ###
    # Datacenters
    ###

    # listDatacenters
    def list_datacenters(self):
        response = self._get_request('/datacenters')
        return response


    ###
    # Helpers
    ###

    # Look up a server id by its name (first exact match wins)
    def get_server_id_by_name(self, name):
        servers = self.list_servers()
        if not servers:
            return None
        for s in servers:
            if s.get('name') == name:
                return s.get('id')
        return None


    # Look up a server appliance id by its name (used to supply appliance_id for create_server)
    def get_appliance_id_by_name(self, name, datacenter_id=None):
        appliances = self.list_server_appliances()
        if not appliances:
            return None
        for a in appliances:
            if a.get('name') != name:
                continue
            if datacenter_id is None:
                return a.get('id')
            available = a.get('available_datacenters') or []
            if datacenter_id in available:
                return a.get('id')
        return None


    # Look up a datacenter id by its location (e.g. "USA", "UK") or country_code (e.g. "US", "GB")
    def get_datacenter_id_by_location(self, location=None, country_code=None):
        datacenters = self.list_datacenters()
        if not datacenters:
            return None
        for d in datacenters:
            if location is not None and d.get('location') == location:
                return d.get('id')
            if country_code is not None and d.get('country_code') == country_code:
                return d.get('id')
        return None


    # Look up a fixed instance size id by its name (e.g. 'M', 'L', 'XL')
    def get_fixed_instance_size_id_by_name(self, name):
        sizes = self.list_fixed_instance_sizes()
        if not sizes:
            return None
        for s in sizes:
            if s.get('name') == name:
                return s.get('id')
        return None


    # Look up a baremetal model id by its name (e.g. 'XE2356-32')
    def get_baremetal_model_id_by_name(self, name):
        models = self.list_baremetal_models()
        if not models:
            return None
        for m in models:
            if m.get('name') == name:
                return m.get('id')
        return None


    # Look up an SSH key id by its name
    def get_ssh_key_id_by_name(self, name):
        keys = self.list_ssh_keys()
        if not keys:
            return None
        for k in keys:
            if k.get('name') == name:
                return k.get('id')
        return None


    # Return the main IP address of a server (first ip flagged main=True, otherwise first IP)
    def get_server_main_ip(self, server_id):
        ips = self.list_server_ips(server_id)
        if not ips:
            return None
        for ip in ips:
            if ip.get('main'):
                return ip.get('ip')
        return ips[0].get('ip')
