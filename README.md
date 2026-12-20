# vmpr.ispconfig

Ansible modules that manage [ISPConfig](https://www.ispconfig.org/) objects through the ISPConfig remote JSON API
(`remote/json.php`). The modules need nothing but Ansible itself.

| Module | What it does |
|---|---|
| `vmpr.ispconfig.dns_zone` | Creates, changes or deletes a primary DNS zone |
| `vmpr.ispconfig.dns_record` | Makes the `A` or `NS` records of one name match a list of values |

Both modules support check mode and diff mode. Written against ISPConfig 3.3. Needs ansible-core 2.15 or newer and
no extra Python libraries.

## ISPConfig side

1. Allow the remote API: `remote_api_allowed=yes` in `/usr/local/ispconfig/security/security_settings.ini`.
2. Add a remote user under System > Remote Users with the DNS zone functions and the functions of the record types
   you manage. Limit it to the addresses your Ansible runs come from.

## Example

```yaml
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/vmpr.ispconfig.ispconfig:
      api_url: https://panel.example.com:8080/remote/json.php
      api_username: ansible
      api_password: "{{ ispconfig_remote_password }}"
  tasks:
    - name: Zone for one host name
      vmpr.ispconfig.dns_zone:
        name: app.example.com
        ns: ns1.example.com
        mbox: hostmaster.example.com

    - name: Name server of the zone
      vmpr.ispconfig.dns_record:
        zone: app.example.com
        name: app.example.com
        type: NS
        values: [ns1.example.com]

    - name: Address of the zone apex
      vmpr.ispconfig.dns_record:
        zone: app.example.com
        name: app.example.com
        type: A
        values: [192.0.2.10]
```

## Good to know

- ISPConfig stores a change at once and writes it to the name server a little later (usually within a minute).
- ISPConfig signs new zones by default (DNSSEC). `dns_zone` only does that with `dnssec: true`.
- `dns_record` owns all records of the given name and type: values that are not listed are deleted.
- Give internationalised domain names in their ASCII form (punycode, `xn--...`).

## Licence

GPL-3.0-or-later, see [LICENSE](LICENSE).
